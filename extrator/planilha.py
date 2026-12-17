"""Etapa 4: planilha com os preços e a fila de conferência humana."""
import io
from pathlib import Path

import pypdfium2 as pdfium
from openpyxl import Workbook
from openpyxl.drawing.image import Image as Figura
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation
from PIL import Image, ImageDraw

VERDE, CINZA = "1F4E4A", "666666"
FUNDO = {"Bloqueado": "F8D0CB", "Conferir": "FFE9B0", "Sob consulta": "E4E7EB", "Não disponível": "E4E7EB"}
REAIS, DATA = '#,##0.00', "dd/mm/yyyy"
BORDA = Border(bottom=Side(style="thin", color="D5DAD9"))


def _cabecalho(ws, linha, titulos, larguras):
    for i, (t, l) in enumerate(zip(titulos, larguras), 1):
        c = ws.cell(linha, i, t)
        c.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=VERDE)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[c.column_letter].width = l
    ws.row_dimensions[linha].height = 30


def _celula(ws, linha, col, valor, formato=None, **fonte):
    c = ws.cell(linha, col, valor)
    c.font = Font(name="Arial", size=10, **fonte)
    c.alignment = Alignment(vertical="center", wrap_text=True)
    c.border = BORDA
    if formato:
        c.number_format = formato
    return c


def _recorte(doc, r):
    """Trecho do PDF com o preço marcado, para conferir sem abrir o arquivo.
    Em tabela larga, junta o código da linha, o título da coluna e o preço."""
    v, e = r["posicao"], 3
    pagina = doc[r["pagina"] - 1].render(scale=e).to_pil().convert("RGB")
    ImageDraw.Draw(pagina).rectangle([(v["x0"] - 3) * e, (v["y0"] - 3) * e, (v["x1"] + 3) * e, (v["y1"] + 3) * e],
                                     outline="#C0392B", width=4)

    def corte(x0, y0, x1, y1):
        return pagina.crop([int(t * e) for t in (x0, y0, x1, y1)])

    y0, y1 = v["y0"] - 7, v["y1"] + 7
    if r["coluna"]:
        c0, c1 = v["cabecalho"]
        x0, x1 = v["x1"] - 165, min(v["x1"] + 45, pagina.width / e)
        partes = [(corte(30, c0 - 5, 190, c1 + 5), 0, 0), (corte(x0, c0 - 5, x1, c1 + 5), 160, 0),
                  (corte(30, y0, 190, y1), 0, c1 - c0 + 10), (corte(x0, y0, x1, y1), 160, c1 - c0 + 10)]
        img = Image.new("RGB", (int((160 + x1 - x0) * e), int((c1 - c0 + 10 + y1 - y0) * e)), "white")
        for parte, x, y in partes:
            img.paste(parte, (int(x * e), int(y * e)))
    else:
        img = corte(max(0, v["x1"] - 260), y0, v["x1"] + 15, y1)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    fig = Figura(buf)
    fator = min(430 / img.width, 66 / img.height)
    fig.width, fig.height = int(img.width * fator), int(img.height * fator)
    return fig


def variacao(r):
    return " · ".join(t for t in (r["configuracao"], r["opcao"]) if t)


def gerar(leitura, registros, pdf: Path, destino: Path):
    wb = Workbook()
    wp, wc = wb.active, wb.create_sheet("Conferência")
    wp.title = "Preços"
    wt, wr = wb.create_sheet("Condições"), wb.create_sheet("Resumo")
    fila = sorted((r for r in registros if r["nivel"]), key=lambda r: r["nivel"] != "Bloqueado")
    for i, r in enumerate(fila, 1):
        r["n"] = i

    # --- Preços
    _cabecalho(wp, 1, ["Código", "Produto", "Variação", "Medidas (cm)", "Preço (R$)", "Situação", "Válido de",
                       "Válido até", "Preço impresso no PDF", "Página", "Nº na conferência", "Observação"],
               [11, 25, 36, 18, 13, 15, 12, 12, 15, 8, 13, 52])
    for i, r in enumerate(registros, 2):
        preco, situacao = r["preco"], "Liberado" if r["situacao"] == "Com preço" else r["situacao"]
        if r["nivel"]:
            q = r["n"] + 3
            preco = (f'=IF(Conferência!I{q}="Corrigir",IF(Conferência!J{q}="","",Conferência!J{q}),'
                     f'IF(Conferência!I{q}="Rejeitar","",IF(Conferência!I{q}="Aprovar",Conferência!F{q},'
                     + ('""' if r["nivel"] == "Bloqueado" else f"Conferência!F{q}") + ")))")
            situacao = (f'=IF(Conferência!I{q}="","{r["nivel"]}",IF(Conferência!I{q}="Corrigir","Corrigido",'
                        f'IF(Conferência!I{q}="Rejeitar","Rejeitado","Aprovado")))')
        for col, (valor, fmt) in enumerate([
                (r["codigo"], None), (r["produto"], None), (variacao(r), None), (r["medidas"], None),
                (preco, REAIS), (situacao, None), (r["inicio"], DATA), (r["fim"], DATA),
                (r["impresso"] if r["impresso"] is not None else r["impresso_texto"], REAIS),
                (r["pagina"], None), (r.get("n"), None), (r["observacao"], None)], 1):
            _celula(wp, i, col, valor, fmt)
        wp.cell(i, 9).alignment = Alignment(horizontal="right", vertical="center")
        for col in (6, 7, 8, 10, 11):
            wp.cell(i, col).alignment = Alignment(horizontal="center", vertical="center")
    fim = len(registros) + 1
    wp.freeze_panes, wp.auto_filter.ref = "D2", f"A1:L{fim}"
    for nome, cor in FUNDO.items():
        wp.conditional_formatting.add(f"E2:F{fim}", FormulaRule(
            formula=[f'$F2="{nome}"'], fill=PatternFill("solid", bgColor=cor)))

    # --- Conferência
    wc["A1"] = "Preencha só as colunas amarelas. A aba Preços se atualiza, e a tabela só é publicada com a fila zerada."
    wc["A1"].font = Font(name="Arial", size=11, bold=True, color=VERDE)
    wc["A2"] = "Aprovar = vale o preço da coluna F. Corrigir = vale o que você digitar na coluna J. Rejeitar = o item não é publicado."
    wc["A2"].font = Font(name="Arial", size=10, color=CINZA)
    _cabecalho(wc, 3, ["Nº", "Gravidade", "Código", "Produto", "Variação", "Preço proposto (R$)", "Por que conferir",
                       "Trecho do PDF", "Decisão", "Preço correto (R$)", "Conferido por"],
               [5, 12, 10, 22, 26, 13, 58, 63, 13, 14, 16])
    doc = pdfium.PdfDocument(str(pdf))
    amarelo = PatternFill("solid", fgColor="FFFF99")
    for q, r in enumerate(fila, 4):
        motivo = " ".join(r["motivos"] + ([r["sugestao"]] if r["sugestao"] else []))
        for col, valor in enumerate([r["n"], r["nivel"], r["codigo"], r["produto"], variacao(r), r["preco"], motivo], 1):
            _celula(wc, q, col, valor, REAIS if col == 6 else None)
        wc.cell(q, 2).fill = PatternFill("solid", fgColor=FUNDO[r["nivel"]])
        for col in (9, 10, 11):
            _celula(wc, q, col, None, REAIS if col == 10 else None, color="0000FF").fill = amarelo
        wc.row_dimensions[q].height = 54
        if r["posicao"]:
            wc.add_image(_recorte(doc, r), f"H{q}")
    ultima = max(4, len(fila) + 3)
    dv = DataValidation(type="list", formula1='"Aprovar,Corrigir,Rejeitar"', allow_blank=True)
    wc.add_data_validation(dv)
    dv.add(f"I4:I{ultima}")
    wc.freeze_panes = "D4"

    # --- Condições
    _cabecalho(wt, 1, ["Tipo", "Assunto", "Texto", "Página"], [14, 28, 100, 8])
    linhas = [("Condição", c["tema"], c["texto"], c["pagina"]) for c in leitura["condicoes"]]
    linhas += [("Correção", c["codigo"], c["texto"], c["pagina"]) for c in leitura["correcoes"]]
    for i, linha in enumerate(linhas, 2):
        for j, valor in enumerate(linha, 1):
            _celula(wt, i, j, valor)

    # --- Resumo
    wr.column_dimensions["A"].width, wr.column_dimensions["B"].width = 44, 70
    o = leitura["_origem"]
    q = f"Conferência!I4:I{ultima}"
    for i, (a, b, fmt) in enumerate([
            ("Fornecedor", leitura["fornecedor"], None),
            ("Tabela", f"nº {leitura['numero_tabela']}", None),
            ("Vigência a partir de", registros[0]["inicio"], DATA),
            ("Linhas na aba Preços", f"=COUNTA('Preços'!A2:A{fim})", "0"),
            ("Liberadas sem conferência", f"=COUNTIF('Preços'!F2:F{fim},\"Liberado\")", "0"),
            ("Na fila de conferência", len(fila), "0"),
            ("Ainda sem decisão", f"=B6-COUNTA({q})" if fila else 0, "0"),
            ("Sob consulta (pedir preço ao fornecedor)", f"=COUNTIF('Preços'!F2:F{fim},\"Sob consulta\")", "0"),
            ("Combinação não oferecida (— no PDF)", f"=COUNTIF('Preços'!F2:F{fim},\"Não disponível\")", "0"),
            ("Modelo de IA", o["modelo"], None),
            ("Como a leitura foi feita", o["modo"], None),
            ("Custo da leitura (US$)", o.get("custo_usd", "não medido: leitura gravada, sem chamada de API"), "0.0000")], 1):
        _celula(wr, i, 1, a, bold=True)
        _celula(wr, i, 2, b, fmt).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    for ws in wb:
        ws.sheet_view.showGridLines = False
        ws.page_setup.orientation, ws.page_setup.fitToHeight = "landscape", 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return fila

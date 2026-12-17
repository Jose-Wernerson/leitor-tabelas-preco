"""Simulador de ERP, só para demonstrar o destino do CSV. Não é para produção: sem login.

Rodar: uvicorn erp.app:app --port 8001
"""
import csv
import io
import os
import sqlite3
from contextlib import closing
from datetime import date, datetime
from html import escape
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import HTMLResponse

COLUNAS = ["codigo", "produto", "variacao", "preco", "valido_de", "valido_ate", "conferido_por"]
ESQUEMA = """
create table if not exists item (            -- o de-para: código do fornecedor -> código interno
    id integer primary key, codigo_fornecedor text not null, variacao text not null, produto text not null,
    unique (codigo_fornecedor, variacao));
create table if not exists preco (           -- só recebe linhas novas: o histórico nunca é apagado
    id integer primary key, item_id integer not null references item, preco real not null,
    valido_de text not null, valido_ate text not null, conferido_por text not null, importado_em text not null);
"""

app = FastAPI(title="Simulador de ERP")


def banco():
    con = sqlite3.connect(os.getenv("ERP_DB", str(Path(__file__).parent / "erp.db")))
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    return con


def interno(item_id):
    return f"NA-{item_id:05d}"


def brl(v):
    return f"R$ {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def br(iso):
    return date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else "sem prazo"


def ler_csv(dados: bytes):
    leitor = csv.DictReader(io.StringIO(dados.decode("utf-8-sig")), delimiter=";")
    if leitor.fieldnames != COLUNAS:
        raise ValueError("O arquivo não tem as colunas do CSV publicado pelo leitor.")
    linhas = []
    for n, linha in enumerate(leitor, 2):
        try:
            linha["preco"] = float(linha["preco"].replace(",", "."))
            date.fromisoformat(linha["valido_de"])
            if linha["valido_ate"]:
                date.fromisoformat(linha["valido_ate"])
            if not (0 < linha["preco"] < 1e9 and linha["codigo"]):
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            raise ValueError(f"Linha {n} inválida. Nada foi importado.") from None
        linhas.append(linha)
    return linhas


def importar(con, linhas, gravar):
    """Compara o arquivo com o que já existe e, se `gravar`, registra o que é novo ou mudou."""
    resultado = []
    agora = datetime.now().isoformat(timespec="seconds")
    existentes = {r[0] for r in con.execute("select id from item")}
    for l in linhas:
        con.execute("insert or ignore into item (codigo_fornecedor, variacao, produto) values (?, ?, ?)",
                    (l["codigo"], l["variacao"], l["produto"]))
        item = con.execute("select id from item where codigo_fornecedor = ? and variacao = ?",
                           (l["codigo"], l["variacao"])).fetchone()[0]
        mesmo = con.execute("select * from preco where item_id = ? and valido_de = ? order by id desc",
                            (item, l["valido_de"])).fetchone()
        ultimo = mesmo or con.execute("select * from preco where item_id = ? order by valido_de desc, id desc",
                                      (item,)).fetchone()
        if mesmo and (mesmo["preco"], mesmo["valido_ate"]) == (l["preco"], l["valido_ate"]):
            situacao = "igual"
        else:
            situacao = "alterado" if item in existentes else "novo"
            con.execute("insert into preco (item_id, preco, valido_de, valido_ate, conferido_por, importado_em) "
                        "values (?, ?, ?, ?, ?, ?)",
                        (item, l["preco"], l["valido_de"], l["valido_ate"], l["conferido_por"], agora))
        resultado.append({**l, "item": item, "situacao": situacao, "anterior": ultimo["preco"] if ultimo else None})
    con.commit() if gravar else con.rollback()
    return resultado


def precos_em(con, dia, busca=""):
    """Preço que vale no dia: a vigência mais recente que cobre a data; na mesma, a última importação."""
    linhas = con.execute(
        "select item.*, preco, valido_de, valido_ate, conferido_por from item join preco on preco.item_id = item.id "
        "where valido_de <= :dia order by item.id, valido_de desc, preco.id desc", {"dia": dia}).fetchall()
    vistos, saida = set(), []
    for r in linhas:
        chave = (r["id"], r["valido_de"])
        if r["id"] in vistos or chave in vistos:
            continue
        vistos.add(chave)  # uma importação mais nova substitui as anteriores da mesma vigência
        if r["valido_ate"] and r["valido_ate"] < dia:
            continue
        vistos.add(r["id"])
        texto = f"{interno(r['id'])} {r['codigo_fornecedor']} {r['produto']} {r['variacao']}".lower()
        if busca.lower() in texto:
            saida.append(r)
    return saida


def tabela(titulos, linhas):
    cab = "".join(f"<th>{t}</th>" for t in titulos)
    corpo = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in l) + "</tr>" for l in linhas)
    return f"<table><tr>{cab}</tr>{corpo}</table>"


def pagina(corpo):
    return HTMLResponse(f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Simulador de ERP</title>
<style>body{{font:14px Arial,sans-serif;margin:0;color:#1a1a1a}}header{{background:#1f4e4a;color:#fff;padding:14px 28px}}
header a{{color:#fff;margin-right:18px}}main{{padding:20px 28px}}table{{border-collapse:collapse;width:100%}}
th{{background:#1f4e4a;color:#fff;text-align:left}}th,td{{padding:6px 10px;border-bottom:1px solid #d5dad9}}
form{{background:#eaf1f0;padding:14px;margin-bottom:18px}}input,button{{padding:6px;margin-right:10px}}</style>
<header><b>Simulador de ERP</b> · demonstração, não é o sistema da empresa<br>
<a href="/">Preços vigentes</a><a href="/importar">Importar CSV</a></header><main>{corpo}</main></html>""")


@app.get("/")
def inicio(dia: str = "", busca: str = ""):
    with closing(banco()) as con:
        primeiro = con.execute("select min(valido_de) from preco").fetchone()[0]
        try:
            dia = date.fromisoformat(dia).isoformat()
        except ValueError:  # sem data: hoje, ou o primeiro dia com preço se a tabela ainda não começou
            dia = max(date.today().isoformat(), primeiro or "")
        linhas = precos_em(con, dia, busca)
    return pagina(
        f'<form><label>Preço em <input type="date" name="dia" value="{dia}"></label>'
        f'<input name="busca" placeholder="código ou produto" value="{escape(busca)}"><button>Consultar</button></form>'
        f"<p>{len(linhas)} preços válidos em {br(dia)}.</p>" +
        tabela(["Código interno", "Código do fornecedor", "Produto", "Variação", "Preço", "Válido até",
                "Conferido por"],
               [[interno(r["id"]), r["codigo_fornecedor"], r["produto"], r["variacao"],
                                       brl(r["preco"]), br(r["valido_ate"]), r["conferido_por"] or "automático"]
                                      for r in linhas]))


@app.get("/importar")
def formulario(aviso: str = ""):
    return pagina('<form method="post" enctype="multipart/form-data"><input type="file" name="arquivo" accept=".csv" required>'
                  '<label><input type="checkbox" name="gravar" value="sim">gravar (sem marcar, só mostra o que mudaria)</label>'
                  f"<button>Enviar</button></form><p>{escape(aviso)}</p>")


@app.post("/importar")
def receber(arquivo: UploadFile = File(...), gravar: str = Form("")):
    with closing(banco()) as con:
        try:
            resultado = importar(con, ler_csv(arquivo.file.read(5_000_000)), gravar == "sim")
        except (ValueError, UnicodeDecodeError) as erro:
            resposta = formulario(str(erro))
            resposta.status_code = 422
            return resposta
    total = {s: sum(r["situacao"] == s for r in resultado) for s in ("novo", "alterado", "igual")}
    resumo = ("Gravado" if gravar == "sim" else "Simulação, nada foi gravado") + \
        f": {total['novo']} novos, {total['alterado']} alterados, {total['igual']} iguais."
    return pagina(f"<p><b>{resumo}</b></p>" + tabela(
        ["Situação", "Código do fornecedor", "Produto", "Variação", "Preço anterior", "Preço novo", "Válido de"],
        [[r["situacao"], r["codigo"], r["produto"], r["variacao"],
          brl(r["anterior"]) if r["anterior"] is not None else "-", brl(r["preco"]), br(r["valido_de"])]
         for r in resultado]))

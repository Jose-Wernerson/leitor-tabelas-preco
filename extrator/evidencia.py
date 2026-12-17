"""Etapa 2: prova no PDF. Cada preço que a IA leu precisa existir no documento,
na linha do código e na coluna certas. A busca usa o texto do PDF ou, em página
escaneada, o OCR do Tesseract: uma leitura independente da IA."""
import re
from functools import lru_cache
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
import pytesseract

PRECO = re.compile(r"^\d{1,3}(\.\d{3})+(,\d{2})?$|^\d+,\d{2}$")
CODIGO = re.compile(r"^[A-Z]{2,5}-\d{1,4}$")


def _limpo(texto):
    return texto.strip("•*:;()").rstrip(".")


def _valor(texto):
    return bool(PRECO.match(texto)) or texto in ("—", "sob consulta")


class Pagina:
    def __init__(self, numero, linhas, escaneada):
        self.numero, self.escaneada = numero, escaneada
        self.linhas = linhas
        self.palavras = [p for linha in linhas for p in linha]
        self.valores = [p for p in self.palavras if _valor(p["t"])]
        self.codigos = [p for p in self.palavras if CODIGO.match(p["t"])]
        self.texto = " ".join(p["t"] for p in self.palavras)


def _monta(linhas):
    """Limpa as palavras e junta 'sob' + 'consulta' em um valor só."""
    prontas = []
    for i, linha in enumerate(linhas):
        nova = []
        for p in sorted(linha, key=lambda p: p["x0"]):
            p = {**p, "t": _limpo(p["t"]), "linha": i}
            if not p["t"]:
                continue
            if p["t"] == "consulta" and nova and nova[-1]["t"] == "sob":
                nova[-1].update(t="sob consulta", x1=p["x1"])
            else:
                nova.append(p)
        prontas.append(nova)
    return prontas


def ler_paginas(pdf: Path) -> dict:
    paginas = {}
    render = pdfium.PdfDocument(str(pdf))
    with pdfplumber.open(pdf) as doc:
        for n, pag in enumerate(doc.pages, 1):
            palavras = [{"t": w["text"], "x0": w["x0"], "x1": w["x1"], "y0": w["top"], "y1": w["bottom"]}
                        for w in pag.extract_words()]
            escaneada = len(palavras) < 10
            linhas = []
            if escaneada:
                escala = 300 / 72
                img = render[n - 1].render(scale=escala).to_pil()
                d = pytesseract.image_to_data(img, lang="por", config="--psm 6", output_type="dict")
                grupos = {}
                for i, t in enumerate(d["text"]):
                    if t.strip():
                        x, y = d["left"][i] / escala, d["top"][i] / escala
                        grupos.setdefault((d["block_num"][i], d["line_num"][i]), []).append(
                            {"t": t, "x0": x, "x1": x + d["width"][i] / escala,
                             "y0": y, "y1": y + d["height"][i] / escala})
                linhas = list(grupos.values())
            else:
                for p in sorted(palavras, key=lambda p: p["y1"]):
                    if linhas and abs(linhas[-1][0]["y1"] - p["y1"]) < 2.5:
                        linhas[-1].append(p)
                    else:
                        linhas.append([p])
            paginas[n] = Pagina(n, _monta(linhas), escaneada)
    return paginas


def _rotulo(pag, valor):
    """Palavras entre o valor e o valor anterior da mesma linha (ou início da linha)."""
    antes = []
    for p in reversed([p for p in pag.linhas[valor["linha"]] if p["x1"] <= valor["x0"]]):
        if _valor(p["t"]):
            # preço riscado logo antes do preço válido não encerra o rótulo
            if not antes or all(a["t"] == "R$" for a in antes):
                continue
            break
        antes.insert(0, p)
    return antes


def _codigo_de(pag, valor, rotulo):
    """Código que manda no preço: o da própria linha ou o mais próximo acima, no mesmo bloco."""
    x = rotulo[0]["x0"] if rotulo else valor["x0"]
    acima = [c for c in pag.codigos if c["linha"] <= valor["linha"] and c["x0"] < valor["x0"]]
    mesmo_bloco = [c for c in acima if abs(c["x0"] - x) < 40]
    return max(mesmo_bloco or acima, key=lambda c: c["linha"], default=None)


def _coluna_bate(pag, valor, coluna):
    alvo = coluna.split()
    for linha in reversed(pag.linhas[:valor["linha"]]):
        textos = [p["t"] for p in linha]
        achados = [linha[i + len(alvo) - 1] for i in range(len(textos))
                   if textos[i:i + len(alvo)] == alvo]
        if achados and any(p["t"] == "Código" for p in linha):
            valor["cabecalho"] = (achados[0]["y0"], achados[0]["y1"])  # usado no recorte da planilha
            return any(abs(p["x1"] - valor["x1"]) < 12 for p in achados)
    return False


def localizar(pag, item, usados):
    """Devolve (valor no PDF, motivo da falha)."""
    iguais = [v for v in pag.valores if v["t"] == item["preco"] and id(v) not in usados]
    if not iguais:
        return None, "o valor lido pela IA não existe nesta página do PDF"
    for v in iguais:
        rotulo = _rotulo(pag, v)
        codigo = _codigo_de(pag, v, rotulo)
        if not codigo or codigo["t"] != item["codigo"]:
            continue
        if item["coluna"]:
            if _coluna_bate(pag, v, item["coluna"]):
                return v, None
        elif " ".join(p["t"] for p in rotulo if p["t"] != "R$").replace(",", "").endswith(
                item["opcao"].replace(",", "")):
            return v, None
    return None, "o valor existe no PDF, mas em outra linha ou coluna"


@lru_cache(maxsize=None)
def _norma(texto):
    return re.sub(r"[^0-9a-zà-ÿø]+", " ", texto.lower().replace("×", " ").replace(" x ", " ")).strip()


def _nome_de(paginas, n, codigo, nomes):
    """Nome de produto que manda no código: na linha dele, acima, ou no fim da página anterior."""
    pag, achados = paginas[n], []
    for linha in pag.linhas[:codigo["linha"] + 1]:
        for i, p in enumerate(linha):
            for nome in nomes:
                k = len(nome.split())
                if _norma(" ".join(q["t"] for q in linha[i:i + k])) == _norma(nome):
                    achados.append((p["linha"], p["x0"], nome))
    bloco = [a for a in achados if abs(a[1] - codigo["x0"]) < 40]
    if achados:
        return max(bloco or achados)[2]
    anterior = paginas.get(n - 1)
    if anterior and anterior.codigos:
        return _nome_de(paginas, n - 1, anterior.codigos[-1], nomes)
    return None


def _identidade(paginas, item, nomes):
    """Nome, configuração e medida precisam ser os da linha do código."""
    pag = paginas[item["pagina"]]
    codigo = next(c for c in pag.codigos if c["t"] == item["codigo"])
    linha = _norma(" ".join(p["t"] for p in pag.linhas[codigo["linha"]]))
    if _nome_de(paginas, item["pagina"], codigo, nomes) != item["produto"]:
        return "o nome do produto não é o que está junto deste código"
    if item["coluna"] and item["opcao"] != item["coluna"]:
        return "a opção não é a da coluna deste preço"
    for campo, rotulo in (("configuracao", "a configuração"), ("medidas", "a medida")):
        if item[campo] and f" {_norma(item[campo])} " not in f" {linha} ":
            return f"{rotulo} não está na linha deste código"
    return None


def provar(leitura, paginas):
    """Confere nos dois sentidos: todo preço da IA está no PDF e todo preço do PDF está na IA."""
    usados = set()
    nomes = {i["produto"] for i in leitura["itens"]}
    for item in leitura["itens"]:
        pag = paginas.get(item["pagina"])
        achado, falha = localizar(pag, item, usados) if pag else (None, "página inexistente")
        item["_posicao"], item["_falha"] = achado, falha
        item["_escaneada"] = bool(pag and pag.escaneada)
        if achado:
            usados.add(id(achado))
            item["_falha"] = _identidade(paginas, item, nomes)
            if item["preco_riscado"]:
                for v in pag.valores:
                    if v["linha"] == achado["linha"] and v["t"] == item["preco_riscado"]:
                        usados.add(id(v))
                        break
                else:
                    item["_falha"] = "o preço riscado lido pela IA não está nesta linha do PDF"
    for c in leitura["correcoes"]:
        pag = paginas.get(c["pagina"])
        data = "/".join(reversed(c["data"].split("-"))) if c["data"] else ""
        c["_provada"] = bool(pag) and all(t in pag.texto for t in (c["codigo"], c["valor"], data) if t)
        if pag:
            linhas = [i for i, l in enumerate(pag.linhas) if any(c["codigo"] in p["t"] for p in l)]
            usados |= {id(v) for v in pag.valores if v["linha"] in linhas and v["t"] == c["valor"]}

    com_itens = {i["pagina"] for i in leitura["itens"]} | {n for n, p in paginas.items()
                                                         if sum(v["t"] != "—" for v in p.valores) > 0}
    return [{"pagina": n, "valor": v["t"], "posicao": v,
             "linha": " ".join(p["t"] for p in paginas[n].linhas[v["linha"]])}
            for n in sorted(com_itens) if n in paginas for v in paginas[n].valores if id(v) not in usados]

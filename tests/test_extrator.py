"""Testes do validador. O principal é a sabotagem: estraga a leitura da IA, um erro
por vez, e mede quantos erros o validador pega. Rode com: pytest -s"""
import copy
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from extrator import evidencia, planilha, regras
from extrator.publicar import FilaAberta, publicar

RAIZ = Path(__file__).parent.parent
PDF = RAIZ / "dados/tabela_27.pdf"
LEITURA = json.loads((RAIZ / "leituras/tabela_27.json").read_text(encoding="utf-8"))
PAGINAS = evidencia.ler_paginas(PDF)


def processar(leitura):
    leitura = copy.deepcopy(leitura)
    return regras.aplicar(leitura, evidencia.provar(leitura, PAGINAS))


def acha(registros, codigo, opcao):
    return [r for r in registros if r["codigo"] == codigo and r["opcao"] == opcao]


def test_armadilhas_do_pdf():
    R = processar(LEITURA)
    assert len(LEITURA["itens"]) == 104 and len(R) == 105
    [jat] = acha(R, "JAT-02", "Grade 2")
    assert jat["nivel"] == "Bloqueado" and "13.890,00" in jat["sugestao"]
    assert acha(R, "CAM-01", "Couro")[0]["preco"] == 7940
    assert acha(R, "CAM-01", "Grade 4")[0]["situacao"] == "Não disponível"
    assert acha(R, "IPE-01", "Couro")[0]["situacao"] == "Sob consulta"
    assert acha(R, "QUA-45", "Travertino")[0]["preco"] == 2350
    assert acha(R, "QUA-45", "Travertino")[0]["fim"] == date(2027, 3, 31)
    promo, normal = acha(R, "ALE-65", "Freijó")
    assert (promo["preco"], promo["fim"]) == (1390, date(2027, 1, 31))
    assert (normal["preco"], normal["inicio"]) == (1650, date(2027, 2, 1))
    assert acha(R, "IPE-03", "Couro")[0]["produto"] == "Sofá Ipê"
    assert all(r["nivel"] for r in R if r["pagina"] == 5 and r["preco"])
    assert Counter(r["nivel"] for r in R) == {"": 94, "Conferir": 10, "Bloqueado": 1}


def sabotagens():
    itens = LEITURA["itens"]
    for i, item in enumerate(itens):
        def com(**campos):
            nova = copy.deepcopy(LEITURA)
            nova["itens"][i].update(campos)
            return nova
        p = item["preco"]
        if p[0].isdigit():
            k = next(j for j in range(len(p)) if p[j].isdigit() and p[j] != "0" and j > 0)
            yield "dígito trocado", com(preco=p[:k] + str((int(p[k]) + 1) % 10) + p[k + 1:])
        nova = copy.deepcopy(LEITURA)
        del nova["itens"][i]
        yield "item esquecido", nova
        if i + 1 < len(itens) and itens[i + 1]["codigo"] == item["codigo"] and itens[i + 1]["preco"] != p:
            nova = copy.deepcopy(LEITURA)
            a, b = nova["itens"][i], nova["itens"][i + 1]
            a["preco"], b["preco"] = b["preco"], a["preco"]
            yield "preços trocados entre variações", nova
        outro = next(o for o in itens if o["produto"] != item["produto"])
        if item["coluna"]:
            yield "opção de outra coluna", com(opcao="Couro" if item["coluna"] != "Couro" else "Grade 1")
            yield "opção inventada", com(opcao="Inventada")
        yield "nome de outro produto", com(produto=outro["produto"])
        yield "código de outro produto", com(codigo=outro["codigo"])
        if item["medidas"]:
            yield "medida errada", com(medidas="999 × 99 × 99")
        nova = copy.deepcopy(LEITURA)
        nova["itens"].append({**item, "opcao": "Inventada", "coluna": ""})
        yield "item inventado", nova


def test_sabotagem():
    total, pegos, escapes = Counter(), Counter(), []
    def bloqueios(leitura):
        return {(r["codigo"], r["opcao"], m) for r in processar(leitura) if r["nivel"] == "Bloqueado"
                for m in r["motivos"]}

    base = bloqueios(LEITURA)
    for tipo, leitura in sabotagens():
        total[tipo] += 1
        if bloqueios(leitura) - base:  # surgiu um bloqueio novo
            pegos[tipo] += 1
        else:
            escapes.append((tipo, leitura))
    print()
    for tipo in total:
        print(f"{tipo:<34}{pegos[tipo]:>4} de {total[tipo]}")
    print(f"{'TOTAL':<34}{sum(pegos.values()):>4} de {sum(total.values())}")
    assert not [t for t, _ in escapes]


def test_correcao_sem_prova_bloqueia():
    nova = copy.deepcopy(LEITURA)
    nova["correcoes"][0]["valor"] = "9.740,00"
    [cam] = acha(processar(nova), "CAM-01", "Couro")
    assert cam["nivel"] == "Bloqueado" and cam["preco"] == 7490


def test_publicar_so_com_fila_zerada(tmp_path):
    destino = tmp_path / "t.xlsx"
    planilha.gerar(LEITURA, processar(LEITURA), PDF, destino)
    with pytest.raises(FilaAberta):
        publicar(destino, tmp_path / "t.csv")
    wb = load_workbook(destino)
    ws = wb["Conferência"]
    for q in range(4, 15):
        ws.cell(q, 9, "Aprovar")
        ws.cell(q, 11, "Teste")
    ws["I4"], ws["J4"] = "Corrigir", 13890
    wb.save(destino)
    assert publicar(destino, tmp_path / "t.csv") == 101
    texto = (tmp_path / "t.csv").read_text(encoding="utf-8-sig")
    assert "JAT-02;Sofá Jatobá;3 lugares · Grade 2;13890,00" in texto and "1389,00" not in texto.replace("13890,00", "")


def test_leitura_via_api_simulada(monkeypatch):
    """Sem rede: confere o formato do pedido e o tratamento da resposta."""
    import anthropic
    from types import SimpleNamespace as S
    from extrator import ia

    class Falso:
        motivo = "end_turn"

        def __init__(self):
            self.messages = self

        def stream(self, **pedido):
            assert pedido["output_config"]["format"]["type"] == "json_schema"
            assert pedido["messages"][0]["content"][0]["type"] == "document"
            return self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def get_final_message(self):
            return S(stop_reason=Falso.motivo, usage=S(input_tokens=1000, output_tokens=1000),
                     content=[S(type="text", text='{"itens": []}')])

    monkeypatch.setattr(anthropic, "Anthropic", Falso)
    assert ia.ler_com_ia(PDF)["_origem"]["tokens_saida"] == 1000
    Falso.motivo = "max_tokens"
    with pytest.raises(RuntimeError):
        ia.ler_com_ia(PDF)

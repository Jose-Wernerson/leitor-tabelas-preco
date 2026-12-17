"""Etapa 5: gera o arquivo para o ERP. Recusa enquanto houver item sem decisão humana."""
import csv
from pathlib import Path

from openpyxl import load_workbook


class FilaAberta(Exception):
    pass


def publicar(planilha: Path, destino: Path) -> int:
    wb = load_workbook(planilha)
    decisoes, pendencias = {}, []
    for linha in wb["Conferência"].iter_rows(min_row=4, values_only=True):
        n, _, codigo, _, variacao, proposto, _, _, decisao, correto, quem = linha[:11]
        if n is None:
            continue
        if decisao not in ("Aprovar", "Corrigir", "Rejeitar"):
            pendencias.append(f"nº {n} ({codigo} {variacao}): sem decisão")
        elif not quem:
            pendencias.append(f"nº {n} ({codigo} {variacao}): falta quem conferiu")
        elif decisao == "Corrigir" and not (isinstance(correto, (int, float)) and correto > 0):
            pendencias.append(f"nº {n} ({codigo} {variacao}): falta o preço correto")
        elif decisao == "Aprovar" and not isinstance(proposto, (int, float)):
            pendencias.append(f"nº {n} ({codigo} {variacao}): não há preço para aprovar")
        preco = {"Aprovar": proposto, "Corrigir": correto}.get(decisao)
        decisoes[n] = (preco, quem)
    if pendencias:
        raise FilaAberta("\n".join(pendencias))

    data = lambda d: d.strftime("%Y-%m-%d") if d else ""
    total = 0
    with open(destino, "w", newline="", encoding="utf-8-sig") as arq:
        saida = csv.writer(arq, delimiter=";")
        saida.writerow(["codigo", "produto", "variacao", "preco", "valido_de", "valido_ate", "conferido_por"])
        for linha in wb["Preços"].iter_rows(min_row=2, values_only=True):
            codigo, produto, variacao, _, preco, situacao, inicio, fim, _, _, n = linha[:11]
            preco, quem = decisoes[n] if n else (preco if situacao == "Liberado" else None, "")
            if preco is not None:
                saida.writerow([codigo, produto, variacao, f"{preco:.2f}".replace(".", ","), data(inicio), data(fim), quem])
                total += 1
    return total

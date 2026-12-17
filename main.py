"""Uso:
  python main.py extrair dados/tabela_27.pdf                                    lê com a API do Claude
  python main.py extrair dados/tabela_27.pdf --leitura leituras/tabela_27.json  usa leitura gravada, sem chave
  python main.py publicar saida/tabela_27.xlsx                                  gera o CSV depois da conferência
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from extrator import evidencia, ia, planilha, regras
from extrator.publicar import FilaAberta, publicar


def extrair(pdf: Path, gravada: Path | None, saida: Path):
    assinatura = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if gravada:
        leitura = json.loads(gravada.read_text(encoding="utf-8"))
        if leitura["_origem"].get("pdf_sha256") != assinatura:
            sys.exit("A leitura gravada é de outro PDF.")
    else:
        leitura = ia.ler_com_ia(pdf)
        leitura["_origem"]["pdf_sha256"] = assinatura
        destino = Path("leituras") / f"{pdf.stem}_api.json"
        destino.parent.mkdir(exist_ok=True)
        destino.write_text(json.dumps(leitura, ensure_ascii=False, indent=1), encoding="utf-8")
        print("Leitura salva em", destino, "|", leitura["_origem"])
    if not leitura["itens"]:
        sys.exit("A IA não encontrou nenhum preço. Nada foi gerado.")

    faltantes = evidencia.provar(leitura, evidencia.ler_paginas(pdf))
    registros = regras.aplicar(leitura, faltantes)
    destino = saida / f"{pdf.stem}.xlsx"
    fila = planilha.gerar(leitura, registros, pdf, destino)
    print(f"{len(registros)} linhas, {len(fila)} na conferência, "
          f"{sum(r['nivel'] == 'Bloqueado' for r in fila)} bloqueada(s)")
    for r in fila:
        print(f"  {r['nivel']:<10}{r['codigo']:<9}{planilha.variacao(r)}: {' '.join(r['motivos'])} {r['sugestao']}")
    print("Planilha:", destino)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="acao", required=True)
    e = sub.add_parser("extrair")
    e.add_argument("arquivo", type=Path)
    e.add_argument("--leitura", type=Path)
    e.add_argument("--saida", type=Path, default=Path("saida"))
    sub.add_parser("publicar").add_argument("arquivo", type=Path)
    a = p.parse_args()
    if a.acao == "extrair":
        extrair(a.arquivo, a.leitura, a.saida)
    else:
        try:
            destino = a.arquivo.with_suffix(".csv")
            print(publicar(a.arquivo, destino), "preços publicados em", destino)
        except FilaAberta as erro:
            sys.exit(f"Publicação recusada. Itens pendentes:\n{erro}")

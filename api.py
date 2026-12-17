"""API em volta do leitor, para o n8n (ou uma tela) chamar.

Rodar: API_TOKEN=um-segredo uvicorn api:app --port 8000
"""
import os
import secrets
import sys
import tempfile
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import Response

from extrator.publicar import FilaAberta, publicar
from main import extrair

LIMITE = 20 * 1024 * 1024  # 20 MB por arquivo
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
trava = threading.Lock()  # a biblioteca de PDF (pdfium) não é segura com várias threads

app = FastAPI(title="Leitor de tabelas de preço")


def autorizar(x_api_token: str = Header("")):
    esperado = os.getenv("API_TOKEN", "")
    # sem token configurado, ninguém entra
    if not esperado or not secrets.compare_digest(x_api_token.encode(), esperado.encode()):
        raise HTTPException(401, "Token ausente ou inválido.")


def _salvar(envio: UploadFile, destino: Path) -> Path:
    dados = envio.file.read(LIMITE + 1)
    if len(dados) > LIMITE:
        raise HTTPException(413, "Arquivo grande demais.")
    destino.write_bytes(dados)
    return destino


def _anexo(conteudo: bytes, tipo: str, nome: str) -> Response:
    return Response(conteudo, media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@app.get("/saude")
def saude():
    return {"ok": True}


@app.post("/extrair", dependencies=[Depends(autorizar)])
def rota_extrair(pdf: UploadFile = File(...), leitura: UploadFile | None = File(None)):
    """Recebe o PDF e devolve a planilha. Sem `leitura`, chama a API do modelo."""
    nome = "".join(c for c in Path(pdf.filename or "").stem if c.isascii() and (c.isalnum() or c in "-_")) or "tabela"
    with tempfile.TemporaryDirectory() as pasta:
        pasta = Path(pasta)
        arquivo = _salvar(pdf, pasta / f"{nome}.pdf")
        if not arquivo.read_bytes().startswith(b"%PDF"):
            raise HTTPException(422, "O arquivo não é um PDF.")
        gravada = _salvar(leitura, pasta / "leitura.json") if leitura else None
        try:
            with trava:
                extrair(arquivo, gravada, pasta)
        except SystemExit as erro:  # main.py encerra com mensagem quando não dá para seguir
            raise HTTPException(422, str(erro)) from None
        except Exception as erro:
            print("Falha na extração:", repr(erro), file=sys.stderr)
            raise HTTPException(500, "Falha na extração. Veja o log do servidor.") from None
        return _anexo((pasta / f"{nome}.xlsx").read_bytes(), XLSX, f"{nome}.xlsx")


@app.post("/publicar", dependencies=[Depends(autorizar)])
def rota_publicar(planilha: UploadFile = File(...)):
    """Recebe a planilha conferida e devolve o CSV. Recusa se houver item sem decisão."""
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = _salvar(planilha, Path(pasta) / "conferida.xlsx")
        destino = Path(pasta) / "precos.csv"
        try:
            publicar(arquivo, destino)
        except FilaAberta as erro:
            raise HTTPException(409, {"pendencias": str(erro).split("\n")}) from None
        except Exception as erro:
            print("Falha na publicação:", repr(erro), file=sys.stderr)
            raise HTTPException(422, "Planilha inválida.") from None
        return _anexo(destino.read_bytes(), "text/csv; charset=utf-8", "precos.csv")

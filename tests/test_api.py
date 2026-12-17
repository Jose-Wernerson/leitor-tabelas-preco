"""Testes da API, com a leitura gravada: sem rede e sem chave."""
from pathlib import Path

from fastapi.testclient import TestClient

from api import app

RAIZ = Path(__file__).parent.parent
TOKEN = {"X-API-Token": "segredo"}


def arquivos():
    return {"pdf": ("tabela_27.pdf", (RAIZ / "dados/tabela_27.pdf").read_bytes()),
            "leitura": ("l.json", (RAIZ / "leituras/tabela_27.json").read_bytes())}


def test_exige_token(monkeypatch):
    cliente = TestClient(app)
    monkeypatch.delenv("API_TOKEN", raising=False)
    assert cliente.post("/extrair", files=arquivos(), headers=TOKEN).status_code == 401
    monkeypatch.setenv("API_TOKEN", "segredo")
    assert cliente.post("/extrair", files=arquivos()).status_code == 401


def test_extrai_e_recusa_publicar_com_fila_aberta(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "segredo")
    cliente = TestClient(app)
    planilha = cliente.post("/extrair", files=arquivos(), headers=TOKEN)
    assert planilha.status_code == 200 and planilha.content[:2] == b"PK"
    resposta = cliente.post("/publicar", files={"planilha": ("p.xlsx", planilha.content)}, headers=TOKEN)
    assert resposta.status_code == 409 and len(resposta.json()["detail"]["pendencias"]) == 11


def test_arquivo_errado(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "segredo")
    cliente = TestClient(app)
    assert cliente.post("/extrair", files={"pdf": ("x.pdf", b"oi")}, headers=TOKEN).status_code == 422
    assert cliente.post("/publicar", files={"planilha": ("x.xlsx", b"oi")}, headers=TOKEN).status_code == 422

"""Simulador de ERP: importação, histórico e preço por data."""
from fastapi.testclient import TestClient

from erp import app as erp

CAB = "codigo;produto;variacao;preco;valido_de;valido_ate;conferido_por\n"
CSV = (CAB + "ALE-65;Banqueta Alecrim;Freijó;1390,00;2027-01-04;2027-01-31;Teste\n"
             "ALE-65;Banqueta Alecrim;Freijó;1650,00;2027-02-01;;Teste\n"
             "QUA-45;Mesa Quartzo;Travertino;2350,00;2027-01-04;2027-03-31;Teste\n")


def enviar(cliente, texto, gravar="sim"):
    return cliente.post("/importar", files={"arquivo": ("p.csv", texto.encode("utf-8-sig"))}, data={"gravar": gravar})


def em(dia):
    with erp.banco() as con:
        return {r["codigo_fornecedor"]: r["preco"] for r in erp.precos_em(con, dia)}


def test_vigencia_e_historico(tmp_path, monkeypatch):
    monkeypatch.setenv("ERP_DB", str(tmp_path / "erp.db"))
    cliente = TestClient(erp.app)
    assert "nada foi gravado" in enviar(cliente, CSV, "").text and em("2027-01-10") == {}
    assert enviar(cliente, CSV).status_code == 200
    assert em("2027-01-10") == {"ALE-65": 1390, "QUA-45": 2350}
    assert em("2027-02-15") == {"ALE-65": 1650, "QUA-45": 2350}
    assert em("2027-04-01") == {"ALE-65": 1650}
    assert "0 novos, 0 alterados, 3 iguais" in enviar(cliente, CSV).text
    assert "1 alterados, 2 iguais" in enviar(cliente, CSV.replace("2350,00", "2400,00")).text
    assert em("2027-01-10")["QUA-45"] == 2400
    with erp.banco() as con:  # o preço antigo continua guardado
        assert con.execute("select count(*) from preco").fetchone()[0] == 4
    assert cliente.get("/?dia=2027-02-15&busca=banqueta").text.count("Banqueta") == 1


def test_arquivo_invalido_nao_grava_nada(tmp_path, monkeypatch):
    monkeypatch.setenv("ERP_DB", str(tmp_path / "erp.db"))
    cliente = TestClient(erp.app)
    assert enviar(cliente, CSV + "X;Y;Z;abc;2027-01-04;;\n").status_code == 422
    assert enviar(cliente, "a;b\n1;2\n").status_code == 422
    assert em("2027-01-10") == {}

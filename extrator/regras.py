"""Etapa 3: regras em código. Converte números, aplica a errata, separa vigências
e decide o que vai para a conferência humana."""
from collections import defaultdict
from datetime import date, timedelta
from statistics import median

DESVIO_ATENCAO = 0.10   # distância da proporção típica entre colunas
DESVIO_BLOQUEIO = 0.40


def numero(texto):
    """'1.389,00' -> 1389.0; '2.350' -> 2350.0; '—' -> None"""
    t = texto.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _data(iso):
    return date.fromisoformat(iso) if iso else None


def _brl(v):
    if v is None:
        return "sem preço"
    return f"R$ {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


class Registro(dict):
    def marcar(self, nivel, motivo, sugestao=""):
        if nivel == "Bloqueado" or self["nivel"] != "Bloqueado":
            self["nivel"] = nivel
        self["motivos"].append(motivo)
        if sugestao:
            self["sugestao"] = sugestao


def _registro(item, inicio):
    valor = numero(item["preco"])
    situacao = ("Com preço" if valor is not None else
                "Sob consulta" if "consulta" in item["preco"].lower() else "Não disponível")
    return Registro(
        pagina=item["pagina"], codigo=item["codigo"], produto=item["produto"],
        configuracao=item["configuracao"], opcao=item["opcao"], coluna=item["coluna"],
        medidas=item["medidas"], impresso_texto=item["preco"], impresso=valor, preco=valor,
        situacao=situacao, inicio=inicio, fim=_data(item["valido_ate"]),
        observacao="", nivel="", motivos=[], sugestao="", posicao=item["_posicao"], item=item)


def _proporcoes(registros):
    """Compara cada preço com o da primeira coluna da mesma linha. Essa proporção
    quase não muda entre produtos, então um dígito trocado salta aos olhos."""
    linhas = defaultdict(dict)
    for r in registros:
        if r["coluna"] and r["preco"] is not None:
            linhas[(r["pagina"], r["codigo"], r["configuracao"])][r["coluna"]] = r
    tipicas = defaultdict(list)
    base = next((r["coluna"] for r in registros if r["coluna"]), None)
    for cols in linhas.values():
        if base in cols:
            for nome, r in cols.items():
                tipicas[nome].append(r["preco"] / cols[base]["preco"])
    for cols in linhas.values():
        if base not in cols:
            continue
        suspeitos = []
        for nome, r in cols.items():
            if nome == base or len(tipicas[nome]) < 5:
                continue
            esperado = cols[base]["preco"] * median(tipicas[nome])
            suspeitos.append((r, nome, esperado, r["preco"] / esperado - 1))
        # se quase todas as colunas destoam, o erro está na coluna-base
        if len(suspeitos) >= 3 and sum(abs(s[3]) > DESVIO_ATENCAO for s in suspeitos) >= len(suspeitos) - 1:
            cols[base].marcar("Bloqueado", f"Preço da coluna {base} destoa de todas as outras colunas da linha.")
            continue
        for r, nome, esperado, desvio in suspeitos:
            if abs(desvio) <= DESVIO_ATENCAO:
                continue
            motivo = (f"{_brl(r['preco'])} está {abs(desvio):.0%} {'abaixo' if desvio < 0 else 'acima'} do esperado para "
                      f"{nome} nesta linha (perto de {_brl(round(esperado, -1))}, pela proporção das outras linhas).")
            if abs(desvio) < DESVIO_BLOQUEIO:
                r.marcar("Conferir", motivo)
                continue
            dica = ""
            for d in range(10):
                tentativa = r["preco"] * 10 + d * 10
                if abs(tentativa / esperado - 1) < 0.01:
                    dica = f"Parece faltar um dígito: {_brl(tentativa)}? Confirmar com o fornecedor."
                    break
            r.marcar("Bloqueado", motivo, dica or "Confirmar com o fornecedor.")


def aplicar(leitura, faltantes):
    inicio = _data(leitura["vigencia_inicio"])
    registros = []
    for item in leitura["itens"]:
        r = _registro(item, inicio)
        if item["_falha"]:
            r.marcar("Bloqueado", f"Sem prova no PDF: {item['_falha']}.")
        elif r["preco"] is not None:
            if item["_escaneada"]:
                r.marcar("Conferir", "Página escaneada: a IA e o OCR leram o mesmo valor, mas a imagem tem ruído.")
            if "," not in r["impresso_texto"]:
                r.marcar("Conferir", f"Impresso sem centavos (\"{r['impresso_texto']}\"); lido como {_brl(r['preco'])}.")
        registros.append(r)

    for c in leitura["correcoes"]:
        alvos = [r for r in registros if r["codigo"] == c["codigo"] and r["opcao"] == c["opcao"]]
        valor, data = numero(c["valor"]) if c["valor"] else None, _data(c["data"])
        completa = data if c["tipo"] != "preco_errado" else valor
        if len(alvos) != 1 or not c["_provada"] or not completa or (c["tipo"] == "preco_futuro" and not valor):
            for r in alvos or [r for r in registros if r["codigo"] == c["codigo"]]:
                r.marcar("Bloqueado", f"Correção não aplicada com segurança: \"{c['texto']}\"")
            continue
        r = alvos[0]
        if c["tipo"] == "preco_errado":
            r["preco"] = valor
            r["observacao"] = f"Errata da página {c['pagina']}: substitui {_brl(r['impresso'])}."
            r.marcar("Conferir", f"Errata aplicada: {_brl(r['impresso'])} na tabela, {_brl(valor)} na correção.")
        elif c["tipo"] == "fim_de_linha":
            r["fim"] = data
            r["observacao"] = f"Sai de linha em {data:%d/%m/%Y}. Pedidos até essa data."
            r.marcar("Conferir", r["observacao"])
        else:
            r["fim"] = data
            r["observacao"] = f"Preço promocional até {data:%d/%m/%Y}."
            r.marcar("Conferir", f"Promoção: {_brl(r['preco'])} até {data:%d/%m/%Y}; depois, {_brl(valor)}.")
            depois = Registro({**r, "motivos": [], "nivel": "", "preco": valor, "impresso": valor,
                               "impresso_texto": c["valor"], "inicio": data + timedelta(days=1), "fim": None,
                               "observacao": "Preço normal, depois da promoção."})
            depois.marcar("Conferir", f"Preço que volta a valer em {depois['inicio']:%d/%m/%Y}.")
            riscado = numero(r["item"]["preco_riscado"])
            if riscado is not None and riscado != valor:
                depois.marcar("Bloqueado", "O preço riscado é diferente do preço informado na correção.")
            registros.insert(registros.index(r) + 1, depois)

    _proporcoes(registros)  # depois da errata: o preço corrigido também é testado

    # promoção ou prazo sem correção correspondente ainda precisa de um olhar
    for r in registros:
        if r["item"]["valido_ate"] and not r["motivos"]:
            r.marcar("Conferir", "Preço com prazo, sem informação do que vale depois.")

    chaves = defaultdict(list)
    for r in registros:
        chaves[(r["codigo"], r["configuracao"], r["opcao"], r["inicio"])].append(r)
    for iguais in chaves.values():
        if len(iguais) > 1:
            for r in iguais:
                r.marcar("Bloqueado", "Item repetido na tabela.")

    for f in faltantes:
        r = Registro(pagina=f["pagina"], codigo="?", produto="Preço não lido pela IA", configuracao="", opcao="",
                     coluna="", medidas="", impresso_texto=f["valor"], impresso=numero(f["valor"]), preco=None,
                     situacao="Com preço", inicio=inicio, fim=None, observacao="", nivel="", motivos=[],
                     sugestao="", posicao=f["posicao"], item=None)
        r.marcar("Bloqueado", f"O PDF tem um valor que a IA não leu. Linha: \"{f['linha'][:90]}\"")
        registros.append(r)
    return registros

# Leitor de tabelas de preço de fornecedores

Protótipo do case prático da Novo Ambiente. Lê a tabela de preços em PDF e gera uma planilha com produto, variação e preço, mais uma fila curta do que uma pessoa precisa conferir.

Documentos do case:

- [Discovery](docs/01-discovery.md)
- [Desenho da solução](docs/02-desenho-da-solucao.md)
- [Planilha gerada](saida/tabela_27.xlsx)

## Como funciona

| Etapa | Quem faz | O que faz | Arquivo |
|---|---|---|---|
| 1. Transcrever | IA (Claude) | Lê o PDF e devolve os itens em formato fixo. Não corrige nem calcula. | `extrator/ia.py` |
| 2. Provar | Código | Acha cada preço no texto do PDF (ou no OCR, se a página for escaneada), na linha do código e na coluna certas. Também procura preços que a IA esqueceu. | `extrator/evidencia.py` |
| 3. Aplicar regras | Código | Converte números, aplica a errata, separa vigências e compara proporções entre colunas. | `extrator/regras.py` |
| 4. Conferir | Pessoa | Decide os itens da fila, com o trecho do PDF ao lado. | `extrator/planilha.py` |
| 5. Publicar | Código | Gera o CSV para o ERP. Recusa se houver item sem decisão. | `extrator/publicar.py` |

## Rodar

Precisa de Python 3.10 ou mais novo e do Tesseract com português (`sudo apt install tesseract-ocr tesseract-ocr-por`).

```bash
pip install -r requirements.txt

# com a API do Claude
export ANTHROPIC_API_KEY=...
python main.py extrair dados/tabela_27.pdf

# sem chave, com a leitura gravada
python main.py extrair dados/tabela_27.pdf --leitura leituras/tabela_27.json

# depois de preencher a aba Conferência
python main.py publicar saida/tabela_27.xlsx

# testes
python -m pytest -s
```

Para trocar o modelo: `export MODELO_IA=claude-sonnet-5-5`.

## API (para o n8n chamar)

```bash
API_TOKEN=um-segredo uvicorn api:app --port 8000

# ou com Docker
docker build -t leitor-precos .
docker run -p 8000:8000 -e API_TOKEN=um-segredo -e ANTHROPIC_API_KEY leitor-precos
```

| Rota | Recebe | Devolve |
|---|---|---|
| `POST /extrair` | `pdf` (e `leitura`, opcional) | planilha |
| `POST /publicar` | `planilha` conferida | CSV, ou 409 com as pendências |

As duas exigem o cabeçalho `X-API-Token`. Documentação interativa em `/docs`.

## Simulador de ERP

Mostra o destino do CSV: código interno (de-para), histórico de preços e consulta por data. Só para demonstração, sem login.

```bash
uvicorn erp.app:app --port 8001
```

## Resultado no PDF de exemplo

- 104 valores lidos: 100 preços, 2 "sob consulta" e 2 traços (combinação não oferecida).
- 105 linhas na planilha, porque a banqueta em promoção tem um preço até 31/01/2027 e outro depois.
- 90 linhas liberadas, 11 na conferência (1 bloqueada) e 4 sem preço no PDF.
- Bloqueado: Sofá Jatobá 3 lugares, Grade 2, impresso como R$ 1.389,00. Parece faltar um dígito, mas o código não corrige: o fornecedor confirma.

## Teste de sabotagem

`tests/test_extrator.py` estraga a leitura da IA, um erro por vez (dígito trocado, item esquecido, preços invertidos, nome, código, medida ou opção errados, item inventado), e verifica se o validador bloqueia. Resultado: 856 erros injetados, 856 bloqueados.

## Limites

- Testado em um único PDF. Um formato muito diferente pode exigir ajuste na etapa 2. Quando a prova falha, o item fica bloqueado.
- A leitura gravada em `leituras/` foi feita pelo Claude no aplicativo, sem chamada de API. O campo `_origem` registra isso.
- Se o fornecedor imprimir um preço errado, mas plausível, só a comparação com a tabela anterior pega. Essa comparação fica para o piloto, porque a tabela nº 26 não veio no case.
- Depois de gerar a planilha pelo código, abra no Excel ou no LibreOffice para as fórmulas da fila calcularem.

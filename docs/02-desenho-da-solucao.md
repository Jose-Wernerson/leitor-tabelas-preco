# Desenho da solução

## Princípio

**A IA transcreve, o código prova, a pessoa decide.**

Um modelo de linguagem lê bem qualquer layout, mas pode errar sem avisar. Por isso nenhum preço vem só da palavra do modelo: o código procura cada valor no próprio PDF, e o que gera dúvida vai para uma pessoa.

## Fluxo

```mermaid
flowchart TD
    A[PDF chega por e-mail] --> B[Registro do arquivo]
    B --> C[IA transcreve em formato fixo]
    C --> D[Código prova cada preço no PDF ou no OCR]
    D --> E[Código aplica errata, vigências e checagens]
    E --> F{Há dúvida?}
    F -- não --> G[Linha liberada]
    F -- sim --> H[Fila de conferência humana]
    H -- aprovar ou corrigir --> G
    H -- rejeitar --> I[Não publica]
    H -- dúvida do preço --> J[Perguntar ao fornecedor]
    J --> H
    G --> K[CSV ou API para o ERP]
```

A publicação só acontece com a fila inteira decidida.

## Quem faz o quê

| Tarefa | IA | Código | Pessoa |
|---|:---:|:---:|:---:|
| Ler layouts diferentes e transcrever | ✔ | | |
| Confirmar que o preço existe na linha e coluna certas | | ✔ | |
| Achar preço que a IA esqueceu | | ✔ | |
| Converter números, aplicar errata e datas | | ✔ | |
| Apontar preço fora da proporção | | ✔ | |
| Decidir item duvidoso | | | ✔ |
| Falar com o fornecedor | | | ✔ |

A IA não calcula nem corrige. Um preço suspeito recebe uma sugestão, mas quem confirma é o fornecedor.

## O que vai para a conferência

| Nível | Exemplos no PDF de teste |
|---|---|
| Bloqueado | Preço sem prova no PDF; valor muito fora do padrão (Sofá Jatobá Grade 2, R$ 1.389,00) |
| Conferir | Errata aplicada, promoção com prazo, fim de linha, preço sem centavos, página escaneada |

No PDF de exemplo: 105 linhas, 94 sem pendência (90 com preço liberado e 4 sem preço no PDF) e 11 na fila, sendo 1 bloqueada.

A pessoa vê, para cada item, o motivo e o recorte do PDF, e registra decisão e nome.

## Por que essa combinação

| Alternativa | Problema |
|---|---|
| Só OCR e regras por layout | Cada fornecedor novo exige programação |
| Só IA | Erro silencioso vira preço de venda |
| Conferir tudo à mão depois da IA | Quase não reduz o trabalho |
| **IA, prova por código e fila curta** | A pessoa olha só o que tem risco |

## Protótipo e produção

| Parte | No protótipo | Em produção |
|---|---|---|
| Entrada | Arquivo local, linha de comando | Fluxo no n8n que monitora o e-mail |
| Leitura | API do Claude ou leitura gravada | API do Claude |
| Conferência | Planilha com recortes | Planilha no início; tela web se o volume pedir |
| Saída | CSV | Importação ou API do ERP |
| Histórico | Não há | Banco de dados com todas as tabelas e decisões |
| Comparação com a tabela anterior | Não há | Alerta de variação por item, item novo e item que sumiu |
| Aviso | Terminal | Mensagem para quem confere |

A comparação com a tabela anterior é a principal defesa que falta: é ela que pega um preço errado, mas plausível.

## Qualidade, falhas e segurança

- **Testes:** um teste estraga a leitura da IA, um erro por vez, e verifica se o validador bloqueia. Cada fornecedor novo entra no conjunto de teste.
- **Falhas:** leitura incompleta ou vazia não gera planilha. Item sem prova fica bloqueado.
- **Monitoramento:** por tabela, registrar tempo, custo, itens na fila, correções feitas pela pessoa e erros achados depois.
- **Auditoria:** no piloto, conferir por amostra também os itens liberados.
- **Instruções escondidas no PDF:** o modelo é orientado a tratar o PDF apenas como dado, e o preço precisa passar pela prova no código.
- **Confidencialidade:** validar com a empresa e os fornecedores o envio das tabelas à API.

## Custo

Ainda não medido: a leitura usada no protótipo foi feita no aplicativo do Claude, sem chamada de API. Como estimativa, supondo 15 mil tokens de entrada e 12 mil de saída para um PDF como este, o custo fica em torno de US$ 0,30 com o Claude Opus 5.5 e US$ 0,15 com o Sonnet 5.5. O programa registra o custo real a cada leitura pela API.

## Implantação

1. **Piloto:** dois ou três fornecedores, em paralelo com a digitação atual, comparando os resultados.
2. **Produção assistida:** a solução alimenta o ERP e uma amostra dos liberados é auditada.
3. **Expansão:** novos fornecedores, um de cada vez, medindo acerto antes de incluir.

## Limites atuais

- Testado em um único PDF. Um formato muito diferente pode exigir ajuste na prova.
- Preço errado, mas plausível, só é pego pela comparação com a tabela anterior.
- A pessoa pode aprovar um item bloqueado. A decisão fica registrada com o nome de quem aprovou.

# Discovery: entrada de tabelas de preço de fornecedores

## Objetivo

Entender como um preço sai do PDF do fornecedor e chega à venda, quanto isso custa hoje e onde o erro acontece. Só depois decidir o que automatizar.

**O que já se sabe** (enunciado do case): todo mês chegam tabelas em PDF, cada uma num formato, e alguém confere e digita os preços. Todo o resto abaixo é hipótese a validar.

## 1. Quem entrevistar

| Quem | Por que | Perguntas principais |
|---|---|---|
| Quem digita e confere | Conhece o trabalho real e as exceções | Qual fornecedor dá mais trabalho? O que você confere duas vezes? O que faz quando o preço parece errado? |
| Compras | Recebe as tabelas e fala com os fornecedores | Por onde a tabela chega? Vem errata depois? Quanto o fornecedor demora para responder uma dúvida? |
| Vendas e atendimento a arquitetos | Usa o preço na ponta | Já orçou com preço errado ou vencido? O que acontece quando o preço ainda não está no sistema? |
| Cadastro de produtos | Liga o item do fornecedor ao código interno | Como casa o código do fornecedor com o seu? O que faz com item novo ou descontinuado? |
| Financeiro | Mede o prejuízo | Quanto já se perdeu por preço errado? Como IPI, frete e desconto entram no preço final? |
| TI ou responsável pelo ERP | Define a saída da solução | O ERP importa arquivo ou tem API? Quais campos são obrigatórios? Guarda histórico e vigência? |
| Gestor da área | Decide prioridade e sucesso | O que dói mais: tempo, atraso ou erro? O que faria você considerar o projeto bem-sucedido? |

Além das entrevistas, **acompanhar** quem digita processando pelo menos três tabelas diferentes, cronometrando. O que a pessoa faz costuma ser diferente do que ela descreve.

## 2. Mapa do processo a levantar

Fluxo presumido, a corrigir em campo:

```
Fornecedor envia PDF → alguém salva → digita no ERP ou planilha → alguém confere → preço vale para venda → vendedor orça
```

Em cada passagem, registrar: quem faz, quanto demora, quanto fica parado na fila e o que dá errado.

## 3. O que medir

A linha de base vem antes de qualquer automação. Sem ela não há como mostrar ganho.

| Medida | Como coletar |
|---|---|
| Tabelas por mês, por fornecedor | Caixa de e-mail e pasta de arquivos dos últimos 6 meses |
| Páginas e preços por tabela | Contagem nos mesmos arquivos |
| Minutos de digitação e de conferência por tabela | Cronometragem no acompanhamento |
| Dias entre o recebimento e o preço disponível | Data do e-mail contra data da alteração no ERP |
| Taxa de erro por preço digitado | Auditar uma amostra de 300 preços já cadastrados contra os PDFs |
| Custo dos erros | Pedidos com margem perdida, renegociação ou cancelamento nos últimos 12 meses |
| Retrabalho | Quantas vezes a tabela volta por dúvida ou errata |

**Custo mensal atual** = tabelas × (minutos de digitação + conferência) ÷ 60 × custo da hora, mais o custo médio mensal dos erros.

## 4. Amostra de documentos

Pedir os PDFs dos últimos meses, priorizando os fornecedores de maior volume, e classificar por:

- Formato: texto, escaneado, foto ou Excel convertido.
- Layout: grade de tecidos, lista, blocos em colunas.
- Armadilhas: errata, promoção com prazo, item sem preço, sem centavos, fim de linha.
- A tabela anterior de cada um, para comparar variações de preço.

Um protótipo que funciona em um PDF não prova que funciona nos outros. Essa amostra vira o conjunto de teste.

## 5. Riscos a esclarecer

- **Confidencialidade:** tabelas trazem condições comerciais. Confirmar se o contrato com o fornecedor permite processá-las em um serviço de IA externo.
- **LGPD:** verificar se os PDFs ou e-mails trazem dados pessoais de contatos.
- **Dependência de pessoa:** há regras que só quem digita conhece? Documentar antes de automatizar.
- **Adoção:** quem confere hoje precisa confiar na fila e ter tempo reservado para ela.

## 6. Como decidir o que automatizar primeiro

Ordenar fornecedores por **volume de preços × tempo por preço × impacto do erro**, descontando a dificuldade do layout. Começar pelos dois ou três do topo.

## 7. Plano

| Período | Atividade | Saída |
|---|---|---|
| Dias 1 a 3 | Entrevistas e acompanhamento | Mapa do processo e lista de exceções |
| Dias 4 e 5 | Coleta de PDFs e auditoria da amostra | Linha de base medida |
| Semana 2 | Rodar o protótipo na amostra | Acerto por fornecedor e decisão de seguir ou não |

## 8. Critérios de sucesso propostos

A validar com o gestor depois da linha de base:

- Nenhum preço errado publicado no ERP durante o piloto, medido por auditoria.
- Redução de pelo menos 70% no tempo humano por tabela.
- Preço disponível para venda em até 1 dia útil após o recebimento.

Se a maior parte das tabelas puder vir do fornecedor em Excel ou por integração, essa é a solução mais barata, e vale pedir antes de automatizar a leitura de PDF.

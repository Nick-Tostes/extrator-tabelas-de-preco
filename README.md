# Extrator de tabelas de preço

Lê a tabela de preço que o fornecedor manda em PDF e devolve uma planilha com produto, variação,
medidas e preço. Cada linha sai como **OK** ou **CONFERIR**, com o motivo. Nada entra na base de preços
sem a aprovação de uma pessoa.

A apresentação do case está em [`apresentacao/`](apresentacao/Extrator%20de%20tabelas%20de%20pre%C3%A7o.pdf).

A métrica que importa é o **erro silencioso**: preço errado marcado como OK. É o erro que chega
ao sistema sem ninguém perceber. Preço que o sistema não consegue confirmar vai para conferir.

## Resultado medido

| Conjunto | Preços esperados | Certos | Erro silencioso | Linhas para conferir | Custo |
|---|---|---|---|---|---|
| Desenvolvimento (31 casos com gabarito) | 569 | 568 | 0 | 41,4% (3,3% em prioridade alta) | US$ 0,57 no total |
| PDF de exemplo do case (5 páginas) | 99 | 99 | 0 | 12 de 105 linhas | US$ 0,14 |

As 18 linhas do gabarito com promoção, saída de linha ou fora de linha saem certas: a promoção em
vigor vira duas linhas (o preço da promoção até o fim e o normal a partir do dia seguinte), o
item que sai de linha ganha a data na Vigência fim, e o fora de linha sem data vai para conferir.
Essa medição repetiu as respostas gravadas da IA com a instrução anterior. A instrução atual
acrescenta as condições gerais do fornecedor, as medidas, a legenda das variações e os preços com data
própria, medidos no lote final abaixo.

O PDF de exemplo faz parte do desenvolvimento e serviu para ajustar regras, então **não é prova
cega**. A prova cega foram 6 rodadas, com 91 envios. A última repetiu arquivos das anteriores,
para pegar regressão. Cada rodada rodou uma vez, sem ajuste no meio. O que ela achou virou regra geral e teste, e depois a rodada passou
a fazer parte do desenvolvimento. Dois exemplos:
- a coluna em dólar de uma tabela em reais;
- a vírgula decimal lida como milhar.

A taxa de conferência é alta de propósito. A maior parte é de prioridade baixa: o preço foi
achado no texto, mas a posição na tabela não se confirmou, ou a página é uma imagem.

## Como rodar

Precisa de Python 3.12 e de uma chave da API da Anthropic. Os comandos abaixo são do Windows; no
Linux e no macOS, troque `.venv/Scripts/python` por `.venv/bin/python` e `copy` por `cp`.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
copy .env.example .env      # e preencha ANTHROPIC_API_KEY
```

```bash
# lê os PDFs e gera a planilha
.venv/Scripts/python -m extrator processar tabela.pdf --saida saida/planilha.xlsx

# grava na base o que a pessoa conferiu (com a planilha revisada, vale o que ela corrigiu)
.venv/Scripts/python -m extrator aprovar tabela.pdf --planilha saida/planilha.xlsx

# preços vigentes da base
.venv/Scripts/python -m extrator exportar-base --saida saida/base.xlsx
```

O modelo padrão é o Claude Sonnet 5.6 (`EXTRATOR_MODELO` troca). A base e os mapas ficam em
`base/` e `mapas/` (`EXTRATOR_BASE` e `EXTRATOR_MAPAS` trocam).

## Como funciona

```mermaid
flowchart TD
    A[PDF do fornecedor] --> B{Portão: vazio, mais de 20 MB, não é PDF?}
    B -- sim --> R[Recusa com o motivo para a pessoa]
    B -- não --> C{Mesmo arquivo já processado?}
    C -- sim --> D[Resultado anterior, sem custo]
    C -- não --> E[Leitura em processo isolado, com tempo e memória limitados]
    E -- senha, mais de 300 páginas, danificado --> R
    E --> E2[Texto de cada página; imagem da página escaneada, com tabela em figura ou com números sobrepostos]
    E2 --> F{Mesmo conteúdo de outro arquivo?}
    F -- sim --> D
    F -- não --> G{Layout com mapa promovido?}
    G -- sim --> H[Mapa: só código, custo zero]
    G -- não --> I[IA lê em lotes de 5 páginas, sem ferramentas, resposta em formato fixo]
    H -- mapa deixou de servir --> I
    I -- não é tabela, frete ou serviço, ilegível --> R
    I --> J[Conferência por código: preço no texto e na linha ou coluna do item, moeda, vigência, riscado, duplicata]
    H --> J
    J --> K{Mesmos itens e preços de outro arquivo?}
    K -- sim --> D
    K -- não --> L[Comparação com a base por fornecedor, código e variação: novo, igual, alterado, conflito, sumiu]
    L --> M[Planilha: Preços com OK ou CONFERIR, prioridade e vigência início e fim, medidas e material, Condições, Resumo, Legenda; Mudanças se a base já tem preço do fornecedor]
    M --> N{Pessoa confere, corrige preço e moeda e aprova}
    N --> O[(Base de preços: só linhas OK)]
    N --> P[Mapa do layout, aprendido da IA: promovido depois de 3 aprovações em que concordou com ela]
```

Cada parte faz uma coisa:
- **IA:** lê a tabela e devolve o preço como está escrito. Não converte nem decide nada.
- **Código:** converte o número, procura o preço no texto da página, na linha ou na coluna do
  item, e decide OK ou CONFERIR. Também compara com a base.
- **Pessoa:** confere o que ficou em CONFERIR, começando pela prioridade alta, e aprova.

## Segurança

O PDF é tratado como dado hostil. Nenhuma proteção depende de a IA obedecer.

| Ameaça | Controle |
|---|---|
| Arquivo malicioso | O tipo é conferido pelos bytes, não pela extensão. Limites de 20 MB e 300 páginas. PDF com senha é recusado. Só se extrai texto e imagem, nada de JavaScript, anexo ou formulário. A leitura roda num processo separado, com tempo limite e, no Linux, limite de memória |
| Instrução escondida no PDF | A IA não tem ferramentas e só responde no formato fixo. Um preço alterado por ela não aparece no texto, e a conferência pega. A página com texto que parece instrução gera alerta e vai para conferir |
| Mapa envenenado | O mapa é JSON validado, sem código nem expressão regular. Só é promovido depois de 3 concordâncias aprovadas por uma pessoa |
| Fórmula na planilha | Todo texto entra na planilha como texto: um produto chamado `=HYPERLINK(...)` nunca vira fórmula |
| Custo | `max_tokens` fixo por chamada, chave exclusiva do projeto, com teto de gasto no console |

Os ataques testados ficam em `tests/ataques/`.

### Lote final, medido com o gabarito do avaliador

22 PDFs (28 páginas), em dois lotes, cada um com segundas edições enviadas depois. A nota que vale é
a da rodada única, na versão 0.4.1. A 0.5.0 corrigiu o que essa rodada mostrou, já vendo o
gabarito, e por isso aparece separada:

| | 0.4.1, rodada única | 0.5.0, depois da prova |
|---|---|---|
| Arquivos que passaram, com as linhas para conferir aprovadas | 15 de 22 (12 sem a aprovação) | 20 de 22 |
| Preços certos | 158 de 160 | 160 de 160 |
| Preço errado gravado como OK | 0 | 0 |
| Medidas certas | 50 de 69, nenhuma errada | 69 de 69 |
| Material no lugar do código | 38 de 38 | 38 de 38 |
| Custo da rodada | US$ 0,49 | US$ 0,51 |

A 0.4.1 errou em três pontos: preço com data própria (coluna "a partir de 1/4", reajuste anunciado
em nota, promoção que começa depois do início da tabela), tamanho que só aparecia nas medidas (virava
conflito) e medidas em polegada com fração, em colunas sem "×" ou com o cabeçalho quebrado. Na rodada
única, só as linhas OK entraram na base; as segundas edições contaram como novos os itens que tinham
ficado para conferir. Com as linhas para conferir aprovadas, como faria quem revisa, as contagens de
mudança saem certas.

## Limites conhecidos

- **O mapa aprendido quase não fechou nos layouts reais:** isso aconteceu 1 vez em 68 arquivos da
  prova. Nas tabelas em que o texto da página divide uma coluna em duas, o mapa não reproduz a
  leitura da IA e não é promovido. A queda de custo com o uso só está demonstrada com PDFs
  sintéticos (`apresentacao/demo_mapa.py`).
- **Tabela sem espaço entre as colunas vai quase toda para conferir** (por exemplo, Tapetes
  Zanzará), em prioridade baixa.
- **Página escaneada vai sempre para conferir:** não há texto para confirmar o preço.
- **Em reais, a vírgula é decimal:** "R$ 1,250" sai 1,25. Se o fornecedor usar o costume
  americano sem centavos, o preço sai errado.
- **A planilha não converte moeda:** cada linha traz a sua, e o Resumo avisa.
- **As condições gerais não mudam o preço:** imposto, frete, desconto e tecido do cliente ficam na
  aba Condições, para a pessoa. Arquivo lido pelo mapa aprendido, sem IA, não traz condições.
- **Medidas sem ordem declarada ficam só como texto:** o código não chuta qual número é a largura.
- **Medida como variação vai para conferir quando a linha do PDF não tem o "×":** "170 × 85 × 75" não
  se acha em colunas "170 85 75", e a linha fica em prioridade baixa.
- **Legenda em página escaneada não troca o código:** não há texto para confirmar o material. A
  variação fica com o código, e o Resumo avisa.
- **A IA varia entre execuções:** o código não depende de um campo só dela. O item riscado, por
  exemplo, é pego pelo campo e também pela observação.

## Estrutura e testes

```
extrator/      leitura, IA, conferência, base, mapa, planilha e linha de comando
tests/         testes de unidade, ataques/ e fabrica/ (gera os PDFs de teste)
avaliar.py     medição contra gabarito
gravacao.py    grava e repete as respostas da IA, para medir de novo sem custo
apresentacao/  deck, fluxos, resumo das ferramentas e demonstração do mapa
_docs/         especificação e planos
```

```bash
.venv/Scripts/python -m pytest          # 370 testes, sem IA
.venv/Scripts/python -m pytest -m ia    # testes com a API real
.venv/Scripts/python avaliar.py dados/desenvolvimento --respostas <pasta>   # mede de novo, sem custo
```

Os PDFs de teste e os gabaritos (`dados/`) ficam fora do repositório.

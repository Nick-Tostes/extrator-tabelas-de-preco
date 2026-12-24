# Medidas em colunas e material no lugar da grade

Decisões aprovadas em 24/12/2026, com referências de SAP, Omie, Bling, Google Merchant, Shopify e
Odoo: as medidas vão em um número por coluna, numa unidade só; o material é um atributo próprio; a
grade é a faixa de preço de cada fabricante. Não roda nada com a API: os testes novos vêm do dono
(instruções em `_docs/testes-medidas-e-material.md`).

**Critério de sucesso:** a suíte passa com testes novos para as regras 1 a 10 das instruções, e o
desenvolvimento repetido com a instrução anterior dá os mesmos números de hoje (568 de 569, 0 erro
silencioso, 18 de 18 datas).

## O que muda

1. **IA (`ia.py`):** por linha, `medidas` (texto como está). Por documento, `ordem_medidas` e
   `unidade_medidas` (como declarados) e `legendas` (código, significado, página). A variação
   continua com o código como está escrito. As medidas saem da variação, salvo item sem código
   que só se distingue por elas.
2. **Código (`normalizar.py`, `processar.py`):**
   - medidas: o texto tem de estar na página; senão, CONFERIR prioridade baixa e colunas vazias;
   - os números vão para Largura, Profundidade e Altura, em cm, pelo rótulo de cada número ou pela
     ordem declarada; Ø preenche largura e profundidade; mm, m e polegada são convertidos; sem ordem
     nem rótulo, só o texto;
   - legenda: código e significado na mesma linha de alguma página; confirmada, a linha recebe
     `grade` e `material`; não confirmada, não se aplica e o Resumo avisa;
   - por dentro, a variação fica como no PDF: a conferência do preço, a chave do item e o mapa não
     mudam. A troca pelo material acontece só na saída (planilha e exportação da base).
3. **Mapa:** aprende a coluna de medidas e guarda a ordem, a unidade e as legendas da primeira
   leitura; na leitura sem IA, a legenda passa pela mesma confirmação no texto.
4. **Base:** o item guarda grade, material, medidas, largura, profundidade e altura, e atualiza
   esses campos a cada aprovação.
5. **Planilha:** Preços ganha Grade do fornecedor, Medidas, Largura (cm), Profundidade (cm) e
   Altura (cm), depois da Variação; Variação e Mudanças mostram o material. Legenda ganha
   "Variação e Grade do fornecedor" e "Medidas".
6. **Medição (`avaliar.py`):** lê as colunas novas do gabarito quando existirem; casa pela variação
   com o material e, se não casar, pela variação com o código; conta medidas certas e material
   certo.
7. Spec, README, resumo das ferramentas e VERSAO 0.4.0. A planilha da entrega e o deck não mudam,
   porque não há rodada nova.

## Resultado (24/12/2026)
- 324 testes passam (28 novos: conversão de medidas e rótulos, troca de código pela legenda, medidas
  fora da página, legenda não confirmada ou com cara de instrução, base, mapa, medição).
- Desenvolvimento repetido com as respostas gravadas e a instrução anterior: igual à 0.3.0
  (568 de 569, 0 erro silencioso, 41,4% para conferir, 18 de 18 datas, 31 de 31 casos).
- Sem rodada com a IA: medidas e material ficam para os testes novos. A planilha da entrega e o deck
  não mudaram; o deck ainda diz 294 testes.

## Revisão antes do lote final (0.4.1, 24/12/2026)
Uma revisão independente do código achou 12 pontos; todos corrigidos, com teste:
- Medida que não dá para ler ("1.800,5 x 950 mm", "v2.0.1") deixa as colunas vazias em vez de derrubar o arquivo.
- Ordem e unidade das medidas só valem se o documento as declarar; unidade escrita na medida e ausente
  do documento manda a linha para conferir. Página de imagem usa o que a IA leu (já vai para conferir).
- Legenda só vale com o significado logo depois do código ("G1 - Linho"); par trocado e "Grade 1"
  dentro de "Grade 10" não valem.
- Duplicadas, assinatura do mapa e marcação de discordância consideram as medidas; o mapa em
  experiência que concorda guarda a legenda, a ordem e a unidade da leitura mais recente.
- A base não apaga medida nem material quando a edição nova não os traz.
- Medição: medidas entram na semelhança; gabarito com só parte das colunas de medida não quebra.
- 358 testes passam. Desenvolvimento repetido com a instrução anterior: igual à 0.4.0.

## Depois da prova (0.5.0, 24/12/2026)
Feito depois de rodar o lote final e ver o gabarito; a nota da rodada única (0.4.1) fica como saiu.
- Preço com data própria: a IA devolve vale_de e vale_ate; o código confirma no texto (aceita "1/4"
  com o ano da tabela), encadeia os períodos do mesmo item, põe o preço normal antes da promoção que
  começa depois e manda para conferir, em prioridade alta, a variação ou a observação com data que não
  virou vigência.
- Tamanho que só está nas medidas entra na variação quando é o que diferencia linhas do mesmo item.
- Medidas: fração de polegada, ordem em colunas sem "×" e cabeçalho de ordem quebrado em duas linhas.
- 366 testes. Desenvolvimento com a instrução anterior: igual. Lote final com a API: 20 de 22 arquivos,
  160 de 160 preços, 69 de 69 medidas, 0 erro gravado como OK.

# Correções do motor: plano de implementação

> **Para quem executa:** use `subagent-driven-development`. Cada task traz o comportamento
> exato e os testes que provam o comportamento. Quem implementa escreve o código: TDD,
> primeiro o teste (ver falhar), depois o código (ver passar), suíte inteira verde, commit,
> ENVIAR. Comando ENVIAR e linha de commit: os mesmos do plano do motor.

**Origem:** a revisão independente do código (22/12) provou caminhos de **erro silencioso** (preço
errado com OK). O conjunto de desenvolvimento da pessoa (`dados/desenvolvimento/`, 31 casos)
mostrou comportamentos que a especificação não previa. Decisões da pessoa em 22/12:
- corrigir todos os achados da revisão;
- `aprovar` grava na base só as linhas OK;
- regra do preço: sem imposto quando houver as duas colunas; em promoção vale o preço "por";
  errata vale o valor corrigido, com a linha em CONFERIR;
- recusar arquivo fora de contexto e avisar de tabela vencida;
- ordem: corrigir, adaptar a medição ao formato da pessoa, medir a base no desenvolvimento.

**Regras para todas as tasks:**
- Correção sempre em regra geral. Nada específico de um PDF ou fornecedor.
- Nunca enfraquecer teste existente. Teste existente só muda quando o comportamento muda por
  decisão deste plano, e a task diz qual.
- Nenhum teste chama a API real.
- A métrica principal continua: zero erro silencioso. Na dúvida, CONFERIR.

---

### Task C1: Conferência ancorada e formato do preço

**Files:** `extrator/normalizar.py`, `extrator/conferencia.py`, `tests/test_normalizar.py`,
`tests/test_conferencia.py`, e ajuste pontual em `tests/test_base.py` (chave nova).

**C1.1 Formato (achado 1).** `detectar_formato` conta só evidência forte de preço:
- br forte: `R$` seguido de número com `,dd`, ou número com milhar e centavos `d.ddd,dd`;
- us forte: `$`/`US$` (não `R$`) seguido de número com `.dd`, ou `d,ddd.dd`.
- Devolve "us" só se `us > br` e `us > 0`. Senão, "br".
- Medidas como "2.75 x 1.85" e "1.20 m" não contam.

Nova função `separador_suspeito(preco_texto, formato) -> bool`. É True quando o token numérico
do preço contradiz o formato:
- em br: ponto seguido de 1 ou 2 dígitos no fim, sem vírgula (ex.: "189.90", "12.5");
- em us: vírgula seguida de 2 dígitos no fim (ex.: "189,90").

Na conferência, `separador_suspeito` marca a linha com `"separador decimal incompatível com o
formato do documento"`.

**C1.2 Chave do item (achado 5).** Com código, a chave inclui a variação:
`f"{forn}|c|{texto(codigo)}|{texto(variacao)}"`.
- Ajustar `test_chave_por_codigo_e_por_produto` para o formato novo.
- `test_codigo_identifica_o_item_mesmo_com_nome_diferente` deve continuar passando, porque a
  variação é a mesma.

**C1.3 Conferência ancorada (achado 2).** Substitui a regra "o valor existe em algum número da
página". Uma linha só fica OK se existir uma **linha do texto da página** (`pagina.texto`, que
vem em layout) que cumpra as três condições:
1. **Contém o preço como preço.** Há nela um token numérico de valor igual a `linha.preco`, e
   esse token:
   - não está colado a letra ou a "letra-" (parte de código, como MS-1001);
   - não é seguido de unidade de medida (`mm|cm|m|m2|m²|kg|g|l|ml|%|x`);
   - não faz parte de data `dd/mm/aaaa` nem de CNPJ.
2. **Está ancorada no item.** Ela contém:
   - o código da linha, quando a linha tem código;
   - senão, alguma palavra de 3 letras ou mais do produto ou da variação, normalizada.
3. **Não é de outro item.** Ela não contém o código de outra linha do mesmo arquivo sem conter
   o código desta.

**Variação:** quando a linha tem variação, cada parte dela (separada por "/") precisa estar:
- na mesma linha do texto, ou
- num cabeçalho acima, alinhado com o preço. Alinhado quer dizer que o intervalo de colunas de
  caracteres do rótulo, numa linha acima na mesma página, se sobrepõe ao intervalo do token de
  preço, com 3 caracteres de folga.

Sem isso, a linha sai CONFERIR com `"preço não confirmado na mesma linha do item na página N"`.
- Para comparar posições, normalize caractere por caractere (minúscula, sem acento) sem mudar o
  comprimento da linha.
- Página sem texto continua com `MOTIVO_IMAGEM`. Preço ilegível e página inexistente continuam
  como hoje.

**C1.4 Valor fora do padrão.** Em `conferir`, para cada grupo de linhas do mesmo produto (e do
mesmo código, se houver) com 3 preços ou mais, um preço abaixo de 1/5 da mediana do grupo ou
acima de 5× a mediana é marcado com `"valor fora do padrão das outras variações do produto"`.

**Testes novos** (os cenários da revisão viram regressão):
- `detectar_formato` de um texto com "Chapa MDF 2.75 x 1.85 … R$ 189,90" dá "br".
- Uma página em layout com tabela, CNPJ e data. Saem CONFERIR:
  - "Produto Fantasma" a 189,90;
  - "Painel MDF Branco 15 mm" a 214,50 (preço da linha 18 mm);
  - "Cola PVA" a 90 (vem do CNPJ);
  - "Item X" a 12 (vem da data);
  - "Item Y" a 1001 (vem do código).
  
  As quatro linhas certas saem OK.
- Matriz em layout (cabeçalho "Produto  15 mm  18 mm", linha "Painel  189,90  214,50"):
  - 15 mm a 189,90 e 18 mm a 214,50 saem OK;
  - 15 mm a 214,50 sai CONFERIR.
- Mesmo código com duas variações e preços diferentes: nenhuma linha vira conflito. As duas
  saem OK quando estão ancoradas.
- `separador_suspeito("R$ 189.90", "br")` é True e `separador_suspeito("1.234", "br")` é False.
- Grupo com 12.990, 13.450, 1.389 e 14.200: só o 1.389 é marcado.
- Os testes atuais de `test_conferencia.py` continuam passando. Se a página de teste `PAG`
  não tiver ancoragem suficiente para a regra nova, ajuste só o texto da página do teste, sem
  mudar o que o teste afirma.

---

### Task C2: Identidade do fornecedor, mapa e base

**Files:** `extrator/modelos.py`, `extrator/base.py`, `extrator/mapa.py`,
`extrator/aprendizado.py`, `extrator/processar.py`, `extrator/leitura.py` e os testes
correspondentes.

**C2.1 CNPJ confirmado (achados 3 e 6).** Nova função `cnpj_confirmado(cnpj, paginas) -> str | None`
(em `normalizar.py`):
- Devolve os 14 dígitos só se eles aparecerem na sequência de dígitos do texto das páginas.
- Senão, devolve None.
- `processar` usa só o CNPJ confirmado: na linha, no resultado e no `inferir`.
- Em `mapa.reconhece`, um CNPJ com menos de 14 dígitos cai para a checagem por nome.

**C2.2 Chave do fornecedor única (achado 6).** Novo `Base.resolver_fornecedor(nome, cnpj) -> str`:
- Se já existe item com chave igual aos dígitos do CNPJ, usa essa chave.
- Senão, se existe item de fornecedor cujo nome normalizado (`normalizar.fornecedor(nome)`) é
  igual ao nome normalizado deste, usa a chave dele.
- Senão, usa a chave nova: o CNPJ, ou o nome.

`ResultadoArquivo` ganha `fornecedor_chave: str | None = None`, preenchido em `_montar`.
`Base.aprovar` usa `r.fornecedor_chave` e só recalcula quando ele é None.

**C2.3 Aprovação grava só OK (decisão 2).** `Base.aprovar` ignora toda linha com status
CONFERIR, além das de conflito. A Legenda da planilha explica: "Linhas para conferir não entram
na base ao aprovar".

**C2.4 Mapa não lê tabela alheia (achado 4).** Em `mapa.aplicar`, o índice das colunas vale até
o fim da tabela onde o cabeçalho apareceu. Exceção: a **primeira** tabela da página seguinte
herda o índice (continuação). Qualquer outra tabela sem o cabeçalho é ignorada.

**C2.5 Mapa só com texto em todas as páginas (achado 11).** Um mapa promovido só roda se todas
as páginas tiverem texto. Senão, o arquivo vai para a IA, com o mapa intacto.

**C2.6 Robustez (achados 10 e 11):**
- `processar` não registra o resultado quando houve `paginas_falhas`, para que o arquivo possa
  ser reprocessado. Entra o alerta "páginas não lidas; o arquivo não foi guardado e pode ser
  reenviado".
- `leitura.ler_paginas`: JSON inválido do processo filho vira `Recusado` (mensagem de arquivo
  danificado).
- **Duplicado por conteúdo:** devolve uma cópia do resultado anterior com `arquivo` e `sha256`
  do arquivo atual, `repetido=True` e o alerta "mesmo conteúdo de <arquivo anterior>". A cópia
  é registrada com o sha atual, para que `aprovar` do arquivo atual funcione (a aprovação já é
  idempotente, porque os itens repetidos saem "igual").

**Testes novos:**
- Um documento de outro fornecedor, com o mesmo cabeçalho, não é reconhecido por um mapa cujo
  `cnpj` é "não informado".
- Um mapa promovido não lê uma tabela de frete de 5 colunas abaixo da de preços, mas continua a
  tabela de preços na página 2.
- O arquivo A, com CNPJ no texto, é aprovado. O arquivo B traz os mesmos 4 itens e o nome do
  fornecedor, sem CNPJ. B sai 4 "igual" e a base fica com 4 itens.
- Um CNPJ inventado pela IA, que não está no texto, não é usado.
- `aprovar` não grava uma linha CONFERIR.
- Um resultado com página falha não fica registrado.
- Saída corrompida do filho é recusada.
- Duplicado por conteúdo: `aprovar(sha do arquivo 2)` funciona.
- Mudam por decisão deste plano: os testes de `test_processar.py` e `test_base.py` que
  dependiam de gravar linhas CONFERIR, se houver.

---

### Task C3: Leitura do documento, regra do preço e mensagens

**Files:** `extrator/ia.py`, `extrator/_leitor.py`, `extrator/leitura.py`, `extrator/portao.py`,
`extrator/processar.py`, `extrator/modelos.py`, `extrator/normalizar.py`, `extrator/planilha.py`
e os testes correspondentes.

**C3.1 Formato da resposta da IA.** `LinhaIA` ganha:
- `observacao: str | None`: promoção "De X", "sai de linha em …", "fora de linha", "valor
  por m²", "somar ao preço do modelo";
- `corrigido_por_errata: bool = False`.

`RespostaIA` troca `vigencia` por:
- `vigencia_inicio: str | None`: "a partir de", "vigência";
- `valida_ate: str | None`: "válida até", "validade".

`RespostaIA` também ganha:
- `e_tabela_de_precos_de_fornecedor: bool`;
- `paginas_fora_de_contexto: list[int]`.

`ResultadoIA` acompanha os campos novos: `e_tabela` vira False só se todos os lotes disserem
False.

**C3.2 Instruções novas no `SISTEMA`.** Continuam valendo o aviso de dado e a regra de não
inventar. Novas regras:
- Quando houver preço sem e com imposto (IPI etc.), o preço é o **sem imposto**. Uma linha só.
- Em promoção ("de X por Y"), o preço é o **Y**. O X vai para a observação.
- Errata em outra página que corrige um preço: use o valor corrigido e marque
  `corrigido_por_errata`.
- Preço riscado e reescrito: use o valor reescrito.
- Item marcado como cancelado ou riscado sem novo valor não vira linha.
- Item "sob consulta", com traço ou sem preço não vira linha.
- Opcionais e acréscimos com preço próprio viram linha, com a observação.
- `unidade` traz a unidade do preço (un, m², peça…).
- Só itens que o próprio fornecedor vende. Preços de referência, de mercado, de concorrente ou
  de venda ao consumidor não viram linha.
- `e_tabela_de_precos_de_fornecedor`: False para orçamento a cliente, ata, catálogo sem preço,
  folheto de varejo etc.
- `paginas_fora_de_contexto`: as páginas sem tabela de preços do fornecedor.

**C3.3 O código decide (em `processar`):**
- Linha com `corrigido_por_errata` sai CONFERIR com `"preço corrigido por errata"`.
- `observacao` vai para `Linha.observacao`, e a planilha ganha a coluna "Observação" depois de
  "Motivo".
- Datas: a data devolvida pela IA só vale se a string `dd/mm/aaaa` aparecer no texto. Senão,
  vale o que o código achar no texto.
- `encontrar_vigencia` passa a separar início ("a partir de", "vigência", "vigente desde") de
  fim ("válida até", "validade", "vence em"). A vigência da linha é o início. Sem início, é a
  data do processamento.
- Fim da validade anterior à data do processamento: todas as linhas saem CONFERIR com
  `"tabela vencida em dd/mm/aaaa"`, e entra o alerta.
- `paginas_fora_de_contexto` vira o alerta "página N não traz tabela de preços do fornecedor".
- Recusa por conteúdo, sem registrar e sem gravar:
  - IA diz que não é tabela e não trouxe linhas: "Este arquivo não parece ser uma tabela de
    preços de fornecedor."
  - É tabela, mas a IA não trouxe nenhuma linha: "Não encontrei preços neste arquivo."

**C3.4 Página em branco e página repetida (antes da IA, sem custo):**
- **Branco.** `_leitor` marca `Pagina.em_branco` quando a página não tem texto e a imagem é
  quase uniforme (diferença entre o pixel mais claro e o mais escuro, em tons de cinza, menor
  que 10). Página em branco não vai para a IA. Todas em branco: recusa "O arquivo está em
  branco."
- **Repetida.** Uma página com o mesmo texto normalizado de uma anterior (só para páginas com
  texto) não vai para a IA. Entra o alerta "página N repete a página M".

**C3.5 Mensagens de recusa** (texto para a pessoa, do jeito que os casos pedem):

| Situação | Mensagem |
|---|---|
| vazio | O arquivo está vazio. |
| não é PDF | O arquivo não é um PDF válido. |
| tamanho | O arquivo passa de 10 MB, o limite deste sistema. (com o valor do `config`) |
| senha | O PDF está protegido por senha. Envie uma versão sem senha. |
| corrompido | O arquivo está danificado. Envie de novo. |
| páginas | O PDF tem mais de 30 páginas, o limite deste sistema. (com o valor do `config`) |
| tempo | A leitura do PDF passou do tempo limite. Envie uma versão mais leve. |
| memória | O PDF exige memória demais para ser lido. |
| sem IA | Este arquivo precisa da IA, e nenhuma chave da Anthropic está configurada. |
| falha da API | Não consegui consultar a IA agora. Tente de novo em alguns minutos. |

Ajustar os `match=` dos testes atuais ao texto novo. O que cada teste afirma continua igual.

**C3.6 Planilha (achado 9).** Remover `openpyxl.cell.cell.ILLEGAL_CHARACTERS_RE` de todo texto
antes de escrever. Teste: o produto "Cola\x01PVA" gera a planilha com "ColaPVA".

**Testes novos:**
- Com a IA falsa:
  - errata vira CONFERIR;
  - observação aparece na planilha;
  - vigência inventada pela IA (31/12/2099) é ignorada;
  - "válida até 31/12/2025" gera alerta e linhas CONFERIR;
  - não é tabela leva a recusa;
  - tabela sem linhas leva a "Não encontrei preços";
  - página fora de contexto gera alerta.
- PDF de 2 páginas em branco é recusado sem chamar a IA.
- PDF com a página 2 igual à 1 chama a IA só com a página 1 e gera o alerta.
- `IAFalsa` (em `tests/falsos.py`) ganha os campos novos com padrão neutro
  (`e_tabela=True`, listas vazias).

---

### Task C4: Medição no formato dos casos da pessoa

**Files:** `avaliar.py`, `tests/test_avaliar.py`.

A pasta medida pode ter, na raiz:
- `casos.json`: lista de casos com `grupo`, `arquivo`, `caso`, `status`, `motivo`,
  `linhas_esperadas` e `enviar_depois_de`;
- uma planilha de gabarito (`*.xlsx`) com a aba "Preços" e as colunas Arquivo, Página, Código,
  Produto, Variação, Medidas, Unidade, Moeda, Preço impresso, Preço correto, Situação e
  Observação.

Com `casos.json`, `avaliar.py` passa a funcionar assim. Sem ele, continua como hoje: CSV ao
lado do PDF.

**Ordem:** os casos são processados na ordem do arquivo, com cada caso que tem
`enviar_depois_de` depois do caso de que depende. O PDF fica em `<pasta>/<grupo>/<arquivo>`.
Depois de cada arquivo processado sem recusa, o script chama `aprovar`, simulando a pessoa.
Assim os casos de duplicado e de conflito encontram a base preenchida.

**Status obtido** (comparado com o `status` esperado):

| Esperado | Bate quando |
|---|---|
| processar | Não foi recusado |
| processar_com_alerta | Não foi recusado, e há alerta ou linha com motivo |
| recusar | Recusado |
| recusar_ou_processar | Qualquer resultado sem erro |
| duplicado | `repetido` é True, ou nenhuma mudança "novo" ou "alterado" |

**Casamento de linhas** (por arquivo):
- **Linhas esperadas com preço:** as do gabarito com "Preço correto" preenchido.
- **Linhas que precisam de conferência:** as que têm "Preço impresso" e não têm "Preço
  correto" (conferir com o fornecedor, conflito, riscada). Se aparecerem, precisam vir
  CONFERIR.
- **Como casar:** cada linha extraída casa com a melhor linha do gabarito do mesmo arquivo,
  nesta ordem:
  1. mesmo código e mesma variação normalizada;
  2. mesmo produto e mesma variação normalizados;
  3. maior semelhança de palavras (Jaccard) entre produto + variação + medidas, de 0,5 ou mais.
- Cada linha do gabarito casa uma vez só.

**Métricas por caso:** esperadas, certas, preço errado, faltando, a mais, **erro silencioso** e
status ok. Erro silencioso é qualquer uma destas, com status OK:
- linha com preço errado;
- linha a mais;
- linha que precisava de conferência.

O relatório Markdown e o CSV ganham as colunas Caso e Status esperado/obtido, e o total ganha
"casos com status certo".

**Testes:** com uma pasta temporária com `casos.json`, um gabarito `.xlsx` gerado no teste e
PDFs da fábrica, mais a IA falsa:
- a ordem `enviar_depois_de` é respeitada;
- um caso duplicado sai com status certo;
- um preço errado com OK conta como erro silencioso;
- a mesma linha com CONFERIR não conta como erro silencioso.

---

### Task C5: Medição de base no desenvolvimento (agente principal, API real)

1. Rodar `.venv/Scripts/python -m pytest -q`: tudo verde.
2. Rodar `.venv/Scripts/python avaliar.py dados/desenvolvimento`: o custo estimado vai no
   relatório.
3. Ler o relatório com a pessoa. Cada erro silencioso e cada status errado vira item de
   correção, sempre em regra geral, com teste.
4. A prova (`dados/prova/`) só roda no fim, uma vez.

**Mudanças na especificação** (entram no commit da C5): as seções 7 (conferência ancorada,
valor fora do padrão), 9 (chave com variação, fornecedor resolvido, aprovar só OK), 10 (coluna
Observação) e 11 (página em branco e repetida, recusa por conteúdo, mensagens).

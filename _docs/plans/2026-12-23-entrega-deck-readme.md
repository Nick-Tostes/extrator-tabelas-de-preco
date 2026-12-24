# Entrega: planilha, deck, README e resumo das ferramentas — plano

> **Para agentes:** executar tarefa por tarefa, na ordem. Passos com checkbox (`- [ ]`).

**Objetivo:** fechar o que o formulário do case pede — a planilha do PDF de exemplo, o deck da
reunião de 20 min com o gestor (PPTX + PDF), o link do código com README e o resumo das
ferramentas — a partir do sistema como ficou e dos números medidos.

**Arquitetura:** o deck é gerado por script (`apresentacao/gerar_deck.py`, python-pptx), para
que número e texto venham de um lugar só e o deck possa ser refeito quando a prova sair. O
fluxo é um arquivo Mermaid (`apresentacao/fluxo.mmd`) usado no README (o GitHub desenha) e
renderizado em PNG para o deck. O PDF do deck sai do próprio PowerPoint.

**Ferramentas:** python-pptx 1.0.2 (já instalado no Python global), PowerPoint 2016+ (exportar
PDF e PNG de cada slide), Mermaid no tema padrão.

**Público:** o deck e o README são para o gestor da Novo Ambiente e para quem avaliar o
código. Texto em português, sem jargão de programação no deck.

---

## Depende de

- **Prova feita** (Task 18 do plano do motor): números da prova em
  `relatorios/prova-claude-sonnet-5-6/relatorio.md` (e do Haiku, se aprovado).
- Sem a prova, o deck sai só com o desenvolvimento e diz isso no slide de resultados.

## Ressalva a declarar no deck e no README

O PDF de exemplo do case está no conjunto de desenvolvimento (caso D1). Ele foi usado para
ajustar regras, então **não é prova cega**. A prova cega é `dados/prova/`. O slide de
resultados separa as duas coisas.

---

### Tarefa 1: Planilha do PDF de exemplo (API real)

- [ ] Rodar
  `.venv/Scripts/python -m extrator processar "dados/desenvolvimento/a_tabelas_validas/Case_IA_Tabela_de_Precos_Exemplo.pdf" --saida "saida/Planilha - Case Novo Ambiente.xlsx"`
  com base e mapas limpos (pastas `base/` e `mapas/` novas, para não herdar a medição).
- [ ] Conferir a planilha aberta: as 4 abas; linhas OK e CONFERIR com motivo; custo no Resumo.
- [ ] Comparar com o gabarito (D1) pela medição:
  `.venv/Scripts/python avaliar.py` não serve para um arquivo só; usar `_scratch/` com
  `comparar_casos` e registrar acertos, erro silencioso e % para conferir.
- [ ] Copiar para `Downloads/novo-ambiente-entrega/`.

Saída esperada: zero erro silencioso. Se houver, ele entra no deck como achado, com a causa.

### Tarefa 2: Fluxo como ficou (Mermaid)

**Arquivo:** `apresentacao/fluxo.mmd`

- [ ] Escrever o fluxo a partir do código (`extrator/processar.py`), tema padrão, sem estilo:

```mermaid
flowchart TD
    A[PDF do fornecedor] --> B{Portão: tipo, tamanho, páginas, senha}
    B -- recusa --> R[Mensagem para a pessoa]
    B --> C{Já processado? mesmo arquivo ou mesmo conteúdo}
    C -- sim --> D[Devolve o resultado anterior, sem custo]
    C -- não --> E[Leitura isolada: texto por página, imagem se escaneada]
    E --> F{Layout com mapa promovido?}
    F -- sim --> G[Mapa: só código, custo zero]
    F -- não --> H[IA: extrai linhas, sem ferramentas, formato fixo]
    G --> I[Conferência por código: preço no texto, na linha do item, coluna certa]
    H --> I
    I --> J[Comparação com a base: novo, igual, alterado, conflito, sumiu]
    J --> K[Planilha: Preços, Mudanças, Resumo, Legenda]
    K --> L{Pessoa confere as linhas CONFERIR e aprova}
    L --> M[(Base de preços: só linhas OK)]
    L --> N[3 aprovações iguais ao mapa: mapa promovido]
```

- [ ] Conferir cada caixa contra o código: nome de etapa que não existe no código sai.
- [ ] Renderizar em PNG (decisão D1 abaixo) para `apresentacao/fluxo.png`.

### Tarefa 3: README

**Arquivo:** `README.md` (raiz do repositório)

- [ ] Seções, nesta ordem:
  1. O que é (2 frases) e o resultado medido (tabela curta: dev e prova).
  2. Como rodar: instalar, `.env` com `ANTHROPIC_API_KEY`, `processar`, `aprovar`,
     `exportar-base`, `avaliar.py` (com `--gravar`/`--respostas`).
  3. Como funciona: o fluxo Mermaid da Tarefa 2 e onde entram IA, código e pessoa.
  4. Segurança: o PDF é dado hostil; tabela curta da seção 11 da especificação.
  5. Medição: o que é erro silencioso e por que é a métrica central; a ressalva do PDF de
     exemplo.
  6. Limites conhecidos: cabeçalho de colunas sem espaço (Tapetes Zanzará, 100% para
     conferir), página escaneada sempre para conferir, nome da variação pode vir em
     formato diferente do ERP.
  7. Estrutura do repositório e testes (`pytest`, `pytest -m ia`).
- [ ] Texto revisado com a skill `conteudo-natural`.

### Tarefa 4: Resumo das ferramentas

**Arquivo:** `apresentacao/resumo-das-ferramentas.md` (texto curto para colar no formulário)

- [ ] Até 12 linhas: Python 3.12; pdfplumber (texto com colunas e imagem de página
  escaneada); Claude Sonnet 5.6 via SDK Anthropic com saída estruturada;
  pydantic (formato fixo da resposta e do mapa); SQLite (base de preços e duplicidade);
  openpyxl (planilha); pytest, reportlab e pypdf (testes, PDFs de ataque, medição); Claude Code no desenvolvimento.
  Uma frase por ferramenta dizendo para que serve. Conferir cada item no `pyproject.toml`.
- [ ] Revisado com `conteudo-natural`.

### Tarefa 5: Deck

**Arquivos:** `apresentacao/gerar_deck.py`, `apresentacao/Extrator de tabelas de preço.pptx`

- [ ] Roteiro (seção 15 da especificação), um recado por slide, com nota do apresentador:

| # | Slide | Min | Recado |
|---|---|---|---|
| 1 | Capa | — | Extrator de tabelas de preço · nome · data |
| 2 | O problema | 1 | Todo mês, PDFs em formatos diferentes viram digitação e conferência manual; preço errado passa calado |
| 3 | Discovery: quem ouvir | 2 | Quem digita (acompanhar uma digitação), quem aprova, compras, quem usa o preço, dono do ERP, 1–2 fornecedores ("mandam em planilha?" é a solução mais barata e vem antes da IA) |
| 4 | Discovery: o que medir | 2 | Linha de base: PDFs/mês, linhas/PDF, tempo por tabela, erros que chegam ao sistema, layouts distintos, % escaneado, tempo até o preço estar no sistema |
| 5 | A solução em uma imagem | 2 | Fluxo da Tarefa 2 |
| 6 | Onde entra a IA, o código e a pessoa | 2 | IA lê; código confere e decide OK/CONFERIR; pessoa aprova; nada entra na base sem aprovação |
| 7 | Custo que cai com o uso | 1 | Mapa aprendido: depois de 3 aprovações, o layout roda sem IA |
| 8 | Demo | 4 | PDF de exemplo → planilha (roteiro de demo nas notas; a planilha da Tarefa 1 como plano B) |
| 9 | Resultados | 2 | Erro silencioso, acerto, % para conferir, custo por tabela — dev e prova separados |
| 10 | Segurança | 1 | PDF hostil: instrução escondida não muda preço; 31 casos, 11 ataques |
| 11 | Limites e próximos passos | 2 | Limites da Tarefa 3; piloto com 1 mês de tabelas reais medindo a linha de base; integração com o ERP |
| 12 | Fecho | — | O que pedir ao gestor: acesso a 1 mês de tabelas e 1 hora com quem digita |

- [ ] Visual: fundo claro nos slides de conteúdo e escuro na capa e no fecho; uma cor de
  destaque só, usada para o número ou alerta principal de cada slide; título que é a frase
  do recado, não um rótulo. Sem logotipo nem identidade visual da Novo Ambiente.
- [ ] Leis de UX aplicadas ao deck: uma coisa se destaca por slide (Von Restorff); o número
  mais importante abre e fecha o slide de resultados (posição serial); indicador de seção
  no rodapé (Miller); o último slide diz o próximo passo (pico-fim).
- [ ] Textos revisados com `conteudo-natural` antes de entrar no script.
- [ ] Gerar: `python apresentacao/gerar_deck.py` (Python global, onde está o python-pptx).

### Tarefa 6: PDF, revisão visual e entrega

- [ ] Exportar PDF e PNG de cada slide pelo PowerPoint (PowerShell, objeto
  `PowerPoint.Application`, `SaveAs` com formato PDF e PNG).
- [ ] Olhar cada PNG: texto cortado, sobreposição, contraste. Corrigir no script e gerar de novo.
- [ ] Revisão de design com a skill `ui-ux-pro-max` sobre os PNGs; aplicar o que couber.
- [ ] Montar `Downloads/novo-ambiente-entrega/`: planilha, deck PPTX e PDF, resumo das
  ferramentas, link do repositório.
- [ ] Commit (deck, script, fluxo, README, resumo) e ENVIAR.

---

## Decisões para a pessoa

- **D1. Como renderizar o Mermaid em PNG para o deck.**
  (a) **Recomendado:** Playwright (já instalado) abre o Edge local com o `mermaid` oficial,
  versão fixa, carregado do jsDelivr; nada é instalado na máquina. (b) mermaid.ink: o texto
  do fluxo vai a um serviço externo (o fluxo não tem dado sensível). (c) Desenhar o fluxo com
  formas do PowerPoint, igual ao Mermaid do README.
- **D2. Visibilidade do repositório na entrega.** (a) **Recomendado:** público, sem `dados/`
  (que já está fora do git) — o avaliador abre o link sem pedir acesso. (b) Privado, com
  convite a quem a Novo Ambiente indicar.
- **D3. Página no `infra-1`:** fica para depois da entrega, antes da entrevista (recomendado),
  ou entra antes de entregar.

## Critério de pronto

- Planilha do PDF de exemplo gerada com a API real, aberta e conferida.
- Deck com 12 slides em PPTX e PDF, sem texto cortado nos PNGs, revisado pela `conteudo-natural`
  e pela `ui-ux-pro-max`.
- README renderiza no GitHub com o fluxo Mermaid.
- Pasta de entrega montada nos Downloads.

## Resultado (24/12/2026)

- Planilha do PDF de exemplo refeita com a v0.2.4 (API real, base limpa): 99 de 99 certas, 0 erro
  silencioso, 104 linhas, 12 para conferir (2 em prioridade alta), US$ 0,10.
- Fluxo completo atualizado (`apresentacao/fluxo.mmd`, no README) e fluxo resumido do slide
  (`apresentacao/fluxo-resumo.mmd`), desenhados por `apresentacao/desenhar_fluxo.py`.
  - O resumido saiu em duas linhas de 4 caixas: numa linha só, a letra ficava com uns 7 pt.
  - Os rótulos do resumido são curtos para o texto crescer no slide.
- README, resumo das ferramentas e deck de 12 slides (PPTX e PDF), com os textos revisados pela
  `conteudo-natural`: a varredura não achou padrão de texto de IA.
- Revisão visual em 3 passadas, a última por um subagente que não viu o código. As correções:
  - letra do corpo, dos rótulos e do rodapé maior;
  - números em Calibri, porque a Georgia tem algarismos de altura variável e o "0" virava "o";
  - títulos com uma linha só;
  - cartões na altura do conteúdo;
  - seções certas no rodapé.
- `ui-ux-pro-max`: todos os pares de cor passam de 4,5:1, e o menor é o destaque sobre o fundo, com
  4,92. As cores do fluxo seguem o tema padrão do Mermaid, por regra do projeto.
- Sem as notas das rodadas 2 a 4 e do bloco final, o deck mostra o que foi medido e não cita nota.

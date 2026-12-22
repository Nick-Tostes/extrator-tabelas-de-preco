# NovoAmbiente

## O que é
Case prático do processo seletivo da Novo Ambiente (Analista de IA e Automação de Processos): ler tabelas de preço de fornecedores em PDF e gerar planilha com produto, variação e preço.

## Stack
Python 3.12 · pdfplumber · SDK Anthropic · pydantic · openpyxl · FastAPI · pytest. Sem banco.
Design: `_docs/specs/2026-12-22-extrator-de-precos-design.md`.

## Comandos
- Instalar: `<comando>`
- Rodar (dev): `<comando>`
- Verificar antes de finalizar: `<typecheck / testes / lint>`

## Convenções específicas
- Fluxos em Mermaid no tema padrão, sem estilização própria.
- O fluxo do deck é desenhado no fim, a partir do sistema como ficou, não do rascunho.

## Decisões e vocabulário
- Decisão de arquitetura ou produto vira `_docs/adr/NNNN-titulo.md` — contexto, decisão,
  consequência. Uma por arquivo.
- Termo de domínio com significado próprio vai para `CONTEXT.md` na raiz.
- Crie os dois **sob demanda**, quando houver o que escrever. Nunca vazios.

## Onde mora o quê
- `_docs/plans/` — planos de implementação aprovados antes do código.
<2-3 linhas de mapa: onde estão as partes principais do código>

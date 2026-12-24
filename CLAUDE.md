# NovoAmbiente

## O que é
Case prático do processo seletivo da Novo Ambiente (Analista de IA e Automação de Processos): ler tabelas de preço de fornecedores em PDF e gerar planilha com produto, variação e preço.

## Stack
Python 3.12 · pdfplumber · SDK Anthropic · pydantic · openpyxl · SQLite · pytest.
Design: `_docs/specs/2026-12-22-extrator-de-precos-design.md`.

## Comandos
- Instalar: `python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"`
- Rodar: `.venv/Scripts/python -m extrator processar <pdf...> --saida saida/planilha.xlsx`
- Verificar antes de finalizar: `.venv/Scripts/python -m pytest`
- Teste com a API real: `.venv/Scripts/python -m pytest -m ia`
- Enviar: `git -c credential.helper= -c 'credential.helper=!f() { echo username=x-access-token; echo "password=$(gh auth token --user Nick-Tostes)"; }; f' push`

## Convenções específicas
- Fluxos em Mermaid no tema padrão, sem estilização própria.
- O fluxo do deck é desenhado no fim, a partir do sistema como ficou, não do rascunho.
- Nada específico de um PDF ou fornecedor no código: ajuste só em regra geral ou na instrução da IA.
- O conjunto de prova (`dados/prova/`) e o PDF do case rodam uma vez, no fim. Ajustar vendo a prova invalida a nota.

## Decisões e vocabulário
- Decisão de arquitetura ou produto vira `_docs/adr/NNNN-titulo.md` — contexto, decisão,
  consequência. Uma por arquivo.
- Termo de domínio com significado próprio vai para `CONTEXT.md` na raiz.
- Crie os dois **sob demanda**, quando houver o que escrever. Nunca vazios.

## Onde mora o quê
- `_docs/plans/` — planos de implementação aprovados antes do código.
- `extrator/` — o sistema (portão, leitura, IA, conferência, base, mapa, planilha, CLI); `tests/` — testes e ataques.
- `avaliar.py` e `gravacao.py` — medição contra gabarito e repetição das respostas da IA sem custo.

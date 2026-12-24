# Ferramentas utilizadas

- **Python 3.12:** a linguagem do projeto todo.
- **pdfplumber:** tira o texto de cada página do PDF, com a posição das colunas, e gera a imagem da página escaneada.
- **Claude Sonnet 5.6, pelo SDK da Anthropic:** lê a tabela e devolve produto, variação e preço num formato fixo, sem acesso a ferramentas.
- **pydantic:** define esse formato fixo e recusa qualquer resposta fora dele.
- **SQLite:** guarda a base de preços com histórico e reconhece o arquivo que já foi processado.
- **openpyxl:** monta a planilha de saída (Preços, Condições, Resumo e Legenda, mais Mudanças quando a base já tem preço do fornecedor) e lê a planilha revisada pela pessoa.
- **pytest, reportlab e pypdf:** os 358 testes automáticos, com os PDFs de teste e de ataque gerados por código.
- **Mermaid:** desenha o fluxo do sistema.
- **Claude Code:** assistente de programação no desenvolvimento.

Código: https://github.com/Nick-Tostes/extrator-tabelas-de-preco

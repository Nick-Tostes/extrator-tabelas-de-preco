# Correções da rodada 3 (v0.2.1)

Origem: feedback da rodada 3 (Freixotel). Aprovado em 23/12/2026.

**Critério de sucesso:** a suíte passa; a página com pouco texto e figura grande vai como imagem;
documento sem moeda sai com a coluna Moeda em branco e as linhas para conferir (prioridade alta);
a revisão aceita a moeda preenchida pela pessoa; o replay do desenvolvimento não piora
(0 erro silencioso); o Freixotel, rodado uma vez com a API real, traz as bases London e EUR.

## Tarefas

1. **Página-imagem.** Em `_leitor.py`, a página também vira imagem quando tem menos de
   `POUCO_TEXTO` (200) caracteres e uma figura com `FIGURA_GRANDE_PCT` (30%) ou mais da página
   (área recortada aos limites da página). `Pagina.tem_texto` passa a ser falso quando a página
   foi como imagem. Teste: PDF de fábrica com pouco texto e figura grande.
2. **Moeda desconhecida.** Sem sinal no texto e sem indicação da IA: `moeda=None`, linhas marcadas
   "moeda não identificada no documento" (prioridade alta) e alerta no arquivo. A planilha deixa a
   célula em branco.
3. **Revisão lê a moeda.** `ler_revisao` devolve preço e moeda (BRL/USD/EUR, senão nada) por linha.
   A aprovação aplica a moeda da pessoa e recusa o arquivo quando uma linha OK ficou sem moeda,
   sem gravar nada (a pessoa preenche e aprova de novo).
4. **Aviso de página fora de contexto:** "página N não foi lida como tabela de preços: confira se
   há preços nela".
5. Versão 0.2.1, spec atualizada, replay do desenvolvimento por subagentes, Freixotel com a API
   real (~US$ 0,05), commit e envio.

## Resultado

- Suíte: 261 testes passam.
- Desenvolvimento (replay das respostas dos subagentes): 31 de 31 casos, 568 de 569 preços certos,
  0 erro silencioso, 40,9% para conferir (2,6% alta), igual à medição anterior. Nenhum caso ficou
  sem moeda.
- Regra da página-imagem em 148 páginas (desenvolvimento, exemplo, rodadas 1 a 3): pega só a
  página 3 do Freixotel e a capa da Artebel.
- Freixotel com a API real (US$ 0,12, respostas em `dados/prova/_respostas_r3_correcao`,
  relatório em `relatorios/correcao-r3-v0.2.1`): 116 linhas, antes 92; as 24 das bases London
  vieram da imagem; moeda EUR indicada pela IA, com alerta.
- Ficou de fora: a página 2 do Freixotel tem o texto com letras dobradas ("aaccaabbaa…"), então
  45 preços dela não se confirmam no texto e vão para conferir com prioridade alta.

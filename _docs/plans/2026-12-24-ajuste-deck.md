# Ajuste do deck: método, 5W2H e cuidado no desenvolvimento

**Pedido (24/12):** passar o deck pela skill `conteudo-natural`, mostrar um método que vale
para todo projeto de automação (5W2H sugerido), manter "ouvir quem vive o processo" e
"medir o ponto de partida", e mostrar o cuidado com segurança, custo e reprodutibilidade,
com os casos fictícios feitos com ajuda de IA.

**Critério de sucesso:** deck regenerado (PPTX + PDF) com os slides novos; `checar_invariantes`
sem número mudado sem motivo; revisão visual por subagente sem problema aberto; notas
somando 20 min; Downloads atualizado; commit e push.

## Fatos levantados
- Pesquisa: 5W2H é ferramenta de plano de ação; SIPOC e DMAIC vêm do Seis Sigma, mais
  pesados para este tamanho de projeto. A literatura de RPA converge em 4 critérios para
  escolher o que automatizar: volume, regra clara, entrada digital e processo estável.
- Arquivos de teste únicos (por hash): 105. São 96 fictícios, 8 recortes de tabelas reais
  e o PDF do case. Desenvolvimento: 31 casos (30 arquivos). Prova cega: 6 rodadas,
  91 envios, 79 arquivos únicos (a última repetiu arquivos para pegar regressão).
- 284 testes automáticos, 12 deles de ataque.

## Estrutura proposta (15 slides, 20 min)
1. Capa · 2. Problema · **3. Método (novo)** · 4. Entender (era 3) · 5. Medir (era 4) ·
**6. Plano em 5W2H (novo)** · 7. Fluxo · 8. IA, código e pessoa · 9. Custo · 10. Demonstração ·
**11. Cuidado no desenvolvimento (novo)** · 12. Resultados · 13. Segurança · 14. Próximos passos · 15. Fecho

## Passos
1. Aplicar as decisões da rodada no `apresentacao/gerar_deck.py` (slides novos + ajustes de texto).
2. Extrair o texto do deck, rodar `varrer.py` e `checar_invariantes.py` contra o original.
3. Gerar, exportar PDF/PNG, revisão visual por subagente, corrigir e verificar de novo.
4. Atualizar `Downloads\novo-ambiente-entrega`, commit e push.

## Resultado (24/12/2026)
- Aprovado: método em 5 etapas com 5W2H (1a), 15 slides com Segurança separado (2a), frases do
  slide de cuidado e US$ 4,67 confirmados (3), `conteudo-natural` em todo o texto (4).
- Deck com 15 slides, notas somando 20 min. Rodapés seguem as etapas do método.
- `varrer.py`: 0 ocorrências. `checar_invariantes.py`: só mudaram a numeração "n de 15", os
  tempos das notas e os números novos (105, 96, 8, 31, 284, US$ 4,67, US$ 5).
- Revisão visual por subagente. Corrigido: recuo dos itens com marcador, textos longos nos
  cartões estreitos (slides 3 e 6), rótulo repetido no slide 11. Não aplicado: tema do fluxo
  (o CLAUDE.md manda o tema padrão do Mermaid) e ajustes em slides já revisados ontem.
- PPTX e PDF copiados para `Downloads\novo-ambiente-entrega`.

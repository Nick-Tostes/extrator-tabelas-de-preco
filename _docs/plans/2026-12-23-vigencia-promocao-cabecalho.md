# Vigência por período, prazo da promoção e cabeçalho colado

Aprovado em 23/12/2026 ("Pode seguir recomendações"), a partir de quatro pontos levantados na revisão
da medição de desenvolvimento.

**Critério de sucesso:** testes novos falham antes e passam depois; `pytest` inteiro verde; na nova
medição do desenvolvimento, 0 erro silencioso, Zanzará e Bem-Te-Quer com vigência 01/01/2027, a
observação das promoções com a data de fim, a Varandim com a vigência em branco e as linhas da
Zanzará saindo de CONFERIR.

## Tarefas

1. **Estado do mapa com motivo** (`processar.py`). "não aprendido: página sem texto" quando alguma
   página é imagem; "não aprendido: layout não reproduzido" no resto; "promovido, não usado: página
   sem texto" quando o mapa promovido não roda.
2. **Prazo da promoção na observação** (`processar.py`). Com `promocao_ate`, a observação ganha
   "promoção até dd/mm/aaaa" (ou o texto como veio, se a data não for lida). Sem mudar a instrução.
3. **Vigência por mês e semestre** (`normalizar.py`, `processar.py`, `ia.py`).
   - Ler "janeiro/2027", "janeiro de 2027", "jan/2027", "1º semestre de 2027", "2º semestre de 2027".
     Início: dia 1 do mês, 01/01 ou 01/07. Fim: último dia do mês, 30/06 ou 31/12.
   - No texto: depois dos rótulos de sempre, ou sozinho no topo da primeira página (primeiras 8
     linhas com texto) sem rótulo de fim antes.
   - A data da IA vale se o mesmo período estiver no texto; em página de imagem, com o alerta de
     conferir.
   - Instrução: "a data ou o período (mês, semestre) ... carimbo de recebimento não é vigência".
     Muda a chave dos pedidos: gravar e responder os 21 de novo com subagentes.
4. **Sem início de vigência, célula em branco** (`processar.py`, `base.py`). A linha segue OK, o
   alerta do Resumo fica, e a base usa a data da aprovação como já fazia.
5. **Cabeçalho com um espaço só entre colunas** (`conferencia.py`). Se o cabeçalho não se divide em
   colunas, procurar nele os rótulos das variações da página e contar da direita para a esquerda; só
   confirma quando o número de rótulos é igual ao de preços da linha.
6. **Medir de novo**, atualizar a planilha em `Downloads/novo-ambiente-resultado-desenvolvimento/`,
   atualizar a especificação onde ela fala de vigência e do estado do mapa, commit e push.

## Resultado (23/12/2026)

Feito: tarefas 1 a 6, mais uma que a medição pediu. Os 21 pedidos foram respondidos de novo com
subagentes (`_pedidos_v3`). Nessa rodada a IA separou as partes da variação com " - ", e a
conferência mandou para CONFERIR 82% a 91% das linhas do exemplo e da Arauá. O hífen com espaço
dos dois lados passou a separar partes (`SEPARADOR_PARTES`), como o "·" já separava.

Medição do desenvolvimento: 31 de 31 casos com o status certo; 569 de 569 preços certos; 0 erro
silencioso; 20,5% das linhas para conferir (antes 40,9%); custo estimado de US$ 0,5906.
- Zanzará: de 100% para 19% em CONFERIR; sobram as 10 linhas de "Sob medida" (o rótulo está na
  linha de cima do cabeçalho, onde aparece "R$/m²") e 6 células sem preço.
- Zanzará e Bem-Te-Quer com vigência 01/01/2027; Bem-Te-Quer com o alerta de data lida de imagem.
- Varandim com a vigência em branco. A IA devolveu "verão 2027", e estação do ano não é lida.
- A data de fim aparece na observação das 6 linhas com promoção.

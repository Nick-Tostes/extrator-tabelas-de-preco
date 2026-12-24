# Vigência por linha, saída de linha e condições do fornecedor (v0.3.0)

**Pedido (24/12):** o quadro de correções do PDF do case tem três instruções, e só a errata
foi tratada. Promoção em vigor e "sai de linha" saem OK, com a condição só na Observação; as
condições gerais da página 1 não aparecem. Decisões aprovadas depois de pesquisa (SAP, Odoo,
Oracle): uma linha por preço, cada uma com a sua vigência; condições numa aba própria.

**Critério de sucesso**
- Teste com o quadro do case: Alecrim 65 Freijó sai em duas linhas (1.390,00 de 04/01 a
  31/01/2027; 1.650,00 a partir de 01/02/2027), as duas OK; Quartzo Travertino sai OK com
  Vigência fim 31/03/2027; Resumo avisa a saída de linha.
- "Fora de linha" sem data vai para CONFERIR (não há data para gravar e não aceita pedido novo).
- A aba Condições lista as condições do documento, uma por linha, como estão escritas.
- A base grava a vigência fim; a exportação mostra o preço em vigor e os futuros, cada um com
  início e fim; item que saiu de linha não aparece depois da data.
- `avaliar.py` mede também as linhas com situação de data no gabarito (promoção, sai de
  linha, fora de linha) e não conta a linha "depois da promoção" como linha a mais.
- Todos os testes passam; o desenvolvimento repetido (sem custo) continua com 0 erro silencioso.
- Uma rodada real no PDF do case (~US$ 0,10) mostra a aba Condições preenchida.

## Fatos
- Hoje: `Linha.vigencia` é só o início. `_promocao` só age quando a promoção venceu.
- A IA já escreve "sai de linha em ..." e "fora de linha" na observação (instrução atual).
- Desenvolvimento: 4 promoções em vigor, 2 vencidas, 3 "sai de linha", 9 "fora de linha".
  Lumiara (3 FL) sai OK hoje; Bem-Te-Quer (riscado) já vai para CONFERIR.
- As respostas gravadas não mudam com a instrução nova: a aba Condições só se prova com API.

## Passos (TDD, um commit no fim)
1. `modelos.py`: `Linha.vigencia_fim`, `Mudanca.vigencia_fim_nova`, `ResultadoArquivo.condicoes`
   (lista de página + texto + confirmada).
2. `processar.py`:
   - promoção em vigor com data confirmada: a linha ganha `vigencia_fim`; com preço normal,
     uma segunda linha com esse preço, vigência a partir do dia seguinte;
   - "sai de linha / sairá de linha / descontinuado" com data confirmada na observação:
     `vigencia_fim`, alerta no Resumo; sem data confirmada, CONFERIR;
   - "fora de linha", "não fabrica mais", "sem pedido novo" sem data: CONFERIR.
3. `conferencia.py`: conflito dentro do arquivo passa a ser mesmo item, **mesma vigência**,
   dois preços.
4. `ia.py`: campo `condicoes` no documento (página + texto como está escrito). O código confere
   se o texto está na página; se não, marca "não encontrada no texto".
5. `base.py`: coluna `vigencia_fim` em `versoes`; `aprovar` grava; `vigentes(hoje)` devolve o
   preço em vigor e os futuros, com fim = o próprio ou o dia anterior ao próximo início.
6. `planilha.py`: "Vigência" vira "Vigência início" e "Vigência fim" (Preços, Mudanças, base);
   aba Condições; Legenda.
7. `avaliar.py`: métrica de situação de data.
8. Spec, README (limites e números), VERSAO 0.3.0, planilha da entrega, slide 14 se mudar.

## Resultado (24/12/2026)
- 294 testes passam (10 novos: promoção em duas linhas, base com os dois preços, sai de linha
  com e sem data confirmada, fora de linha, aba Condições, vigentes por data, métrica de datas).
- Desenvolvimento repetido sem custo com a instrução anterior da IA (a chave da gravação inclui
  a instrução; a nova só acrescenta `condicoes`): 31 de 31 casos, 568 de 569, 0 erro silencioso,
  41,4% para conferir (era 40,9%: fora de linha agora vai para conferir), 3,3% alta,
  **18 de 18 situações de data**.
- Rodada real no PDF do case (US$ 0,11): 105 linhas, 12 para conferir (2 alta). Alecrim em duas
  linhas (1.390 até 31/01/2027; 1.650 a partir de 01/02/2027), Travertino com fim em 31/03/2027 e
  alerta, Cambará couro pela errata; 9 condições, todas achadas no texto. Aprovada e exportada:
  a base mostra as duas linhas do Alecrim e o fim do Travertino.
- README, spec, resumo das ferramentas, deck (slides 9, 11, 12 e notas da demonstração) e a
  pasta de entrega atualizados. Versão 0.3.0.

## Ajuste depois da revisão (24/12/2026)
- Aba Mudanças só sai quando a base já tem preço do fornecedor (alguma mudança diferente de
  "novo"). Na primeira tabela ela só repetiria a Preços. A planilha do case sai com Preços,
  Condições, Resumo e Legenda.
- Legenda enxuta: só o que a pessoa usa para agir. Saíram as descrições de aba, os caminhos e o
  custo estimado; as classificações entram junto com a aba Mudanças.
- 296 testes passam (2 novos). Planilha do case refeita do resultado guardado, sem nova chamada
  à IA: Preços, Condições e Resumo iguais aos da rodada real.

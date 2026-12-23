# Correções a partir da rodada 1 da prova

Aprovado em 23/12/2026. A rodada 1 passou a ser material de desenvolvimento.

**Nota da rodada 1, na primeira tentativa: 12 de 15.** É ela que vale para o deck.
Falhas: Sossego com o preço dividido por mil ($3,370 lido como 3,37), Sonhaluz escaneada não
reconhecida como repetida, tabela de frete aceita como produto. Pesam, sem reprovar: moeda,
vigência em branco em 6 tabelas, conferência demais (alarme igual para o grave e o fraco) e códigos
de cor trocados na Siesta (inconsistência do próprio PDF). Custo: US$ 0,80 (previsto US$ 0,71).

**Critério de sucesso:** testes novos falham antes e passam depois; `pytest` verde; desenvolvimento
sem erro silencioso; nos 5 arquivos da rodada 1 (Sossego, as duas Sonhaluz, frete, Nordvik), com a
API real: Sossego em 3.370, Sonhaluz escaneada repetida, frete recusado, moeda certa, vigência lida.

## Tarefas

1. **Número sem centavos.** `detectar_formato`: sem evidência com centavos, vale o milhar do
   documento ("3,370" → us; "1.260" → br). `separador_suspeito`: 3 casas depois do separador
   decimal do documento é suspeito.
2. **Moeda.** Coluna Moeda (BRL, USD, EUR) em Preços e Mudanças; "Preço" sem "(R$)". Do texto
   ("R$", "US$", "$", "€", "EUR"); em documento com imagem e sem sinal no texto, a `moeda` da IA;
   sem nada, BRL. Fora de BRL, alerta no Resumo; a linha segue como está. A base guarda a moeda.
3. **Repetido pelo que foi extraído.** Fornecedor, itens e preços iguais aos de um arquivo já
   processado: o arquivo vira repetido, com "mesmo conteúdo de '<original>'".
4. **Frete e serviço.** A IA responde `motivo_se_nao_for_tabela = "servico"`; recusa
   "Este arquivo parece ser uma tabela de frete ou de serviço, não de produtos."
5. **Datas.** aaaa.mm.dd, aaaa-mm-dd; mês em inglês ("Jan 15, 2027", "July, 2026"); mês com espaço
   ou vírgula antes do ano ("fev 2027"); mm/aaaa ("01/2027"); intervalo de meses ("jan/fev 2027",
   vale o primeiro no início e o último no fim). Rótulos "em vigor a partir de", "as of",
   "effective". A data da IA se confirma pelo valor, em qualquer formato escrito no texto.
6. **Prioridade da conferência.** Coluna Prioridade: "baixa" quando todos os motivos são posição
   não confirmada ou leitura de imagem; "alta" no resto. Destaque mais forte para alta; Resumo conta
   as altas.
7. **Documento inconsistente.** A IA aponta por linha (`inconsistencia`) quando o documento se
   contradiz (código, medida, cor ou preço que não combina com o item); a linha vai para CONFERIR
   com "documento inconsistente: …".
8. **Gravar as respostas da API** no script da prova, para repetir sem custo depois.
9. Responder de novo os 21 pedidos do desenvolvimento com subagentes e medir; rodar os 5 arquivos
   da rodada 1 com a API real (~US$ 0,25); mudar a versão; especificação; commit e push.
10. Depois: rodada 2 uma vez, sem mexer em mais nada.

## Resultado (23/12/2026, versão 0.2.0)

- `pytest`: 254 testes passam.
- Desenvolvimento (21 pedidos respondidos de novo por subagentes, sem API): 31 de 31 casos com o
  status certo, 568 de 569 preços certos, 0 erro silencioso. Para conferir: 40,9% das linhas,
  7,1% com prioridade alta. A alta frente aos 20,5% anteriores vem de Zanzará e Varandim: nesta
  rodada a IA nomeou a variação de outro jeito ("Retangular 1,50 × 2,00", "3 lugares" separado do
  produto) e a posição deixou de se confirmar. Tudo com prioridade baixa. Reduzir esse alarme é o
  item 6(b), que espera decisão.
- Os 5 arquivos da rodada 1 com a API real: US$ 0,22. Sossego em 3.370 e USD; frete recusado;
  Nordvik em EUR com vigência 15/01/2027; Sossego com vigência 01/07/2026; Sonhaluz com
  01/01/2027. A Sonhaluz escaneada não saiu repetida, porque a IA dividiu produto e variação de
  outro jeito nas duas leituras. A impressão digital passou a usar as palavras de produto e variação
  juntas, sem o código. Repetidas as respostas reais gravadas, a escaneada sai repetida.
- Ajuste no caminho: sem sinal de moeda no texto, vale a moeda da IA também em documento com
  texto (a Artebel só traz "IVA"), com o alerta "(indicada pela IA, sem sinal de moeda no texto)".

# Correções da validação final (v0.2.3)

Origem: feedback da validação final. Aprovado em 24/12/2026.

**Critério de sucesso:** a suíte passa, com um teste novo para cada caso (número, data, comparação),
todos sem IA. Repetindo a validação final com as respostas gravadas (sem custo):
- Porca Azul sai com 12,4 / 0,085 / 0,19 / 1,25 / 2,375 / 18,9, OK;
- Alto da Torre: a tabela 21 sai OK, e a tabela 22 sai com vigência 01/03/2027 e como reajuste
  (alterados e iguais por código + variação, AT-40 sumido, AT-50 novo);
- Beira Mata nova sai com vigência 01/03/2027 e 5 alterados (+4%);
- Meridiano 01/01/2027, Rua do Engenho 10/03/2027, Tuohy 02/10/2026;
- o desenvolvimento repetido mantém 0 erro silencioso.

## Tarefas

1. **Número em reais.** Em documento em BRL, vírgula é decimal: "1,250" é 1,25, e não fica marcado
   como separador ambíguo. A exceção é a prova forte do outro formato, como "1,250.00". Número que
   começa com "0," ou "0." nunca é milhar, em qualquer moeda. A conferência compara o valor
   convertido, mas com o mesmo formato da leitura; por isso o erro vinha do formato, e é lá que se
   corrige.
2. **Datas.** Dia e mês com um dígito ("1/3/2027", "10/3/27"). "Nº bimestre" e "Nº trimestre" com
   "/" ou "de" antes do ano, ao lado do semestre, que já existe. Data completa no topo da página
   também vale como vigência ("Seating: 902 October 2, 2026"), e não só mês e ano. A Tuohy dependia
   da IA devolver a data: na rodada 4 ela devolveu, desta vez veio nula.
3. **Sem data não é conflito.** Preço diferente do da base, num arquivo sem vigência, é alterado e
   vai para conferir com "vigência não identificada" (alta). Aprovado pela pessoa, passa a valer a
   partir de hoje, ou da vigência anterior se ela for mais nova.
4. **Coluna da variação no cabeçalho.** Achado: o Alto da Torre não virou produto novo pelo nome. A
   comparação já usa fornecedor + código + variação quando há código. A causa foi que nenhum dos 10
   preços da tabela 21 se confirmou na conferência: o cabeçalho "Tecido (R$) Couro (R$)" não casava
   coluna a coluna, por causa do "(R$)" e das medidas na linha. Os preços foram para conferir, o lote
   só grava o que está OK, e a tabela 22 não teve com o que comparar. Correção: célula do cabeçalho
   que é só moeda ("(R$)", "US$", "€") não conta como coluna, e os preços se alinham aos rótulos da
   direita para a esquerda, como já acontece no cabeçalho com colunas espaçadas. Um teste novo
   garante que a medida no nome não muda a comparação por código.
5. Versão 0.2.3 e spec. Replay do desenvolvimento e da validação final inteira. Com a API real
   (~US$ 0,20, opcional): Porca Azul, Alto da Torre (2), Beira Mata (2), Rua do Engenho, Meridiano
   e Tuohy. Depois, commit e envio.

Risco que muda de lado (tarefa 1): uma tabela em reais escrita "R$ 1,250" querendo dizer mil
duzentos e cinquenta passa a sair 1,25. É o costume ao contrário do brasileiro, e a regra do
feedback assume isso.

## Resultado

- Suíte: 283 testes passam (10 novos: número, data, comparação e cabeçalho, todos sem IA).
- Desenvolvimento (replay): igual à v0.2.2. São 31 de 31 casos, 568 de 569 preços certos, 0 erro
  silencioso e 40,9% para conferir (3,0% alta).
- Validação final (replay, sem custo): mudou só o que era alvo; nenhuma outra linha mudou de preço
  ou de status.
  - Porca Azul: 12,4 / 0,085 / 0,19 / 1,25 / 2,375 / 18,9, OK.
  - Alto da Torre: a tabela 21 sai OK. A tabela 22 sai com vigência 01/03/2027: 6 alterados (+7% e
    -5%), 2 iguais, 2 novos (AT-50) e 2 sumidos (AT-40).
  - Beira Mata nova: vigência 01/03/2027 e 5 alterados (+4%).
  - Meridiano: 01/01/2027, e as 12 linhas confirmadas pela coluna do cabeçalho (antes eram 12 para
    conferir).
  - Rua do Engenho: 10/03/2027. Tuohy: 02/10/2026.
- API real (US$ 0,20; `dados/prova/_respostas_vf_correcao`): os mesmos preços, moedas, status e
  vigências do replay, mesmo com a IA escrevendo produto e variação de outro jeito (medida no
  nome, "Nacionalizado R$").
- Achado: no Rua do Engenho, desta vez a IA não marcou `riscado` nos 2 preços reescritos à mão. Os
  preços saíram certos (os novos) e a observação diz "riscado e reescrito à mão", mas as linhas
  ficaram em prioridade baixa em vez de alta.
- Sem mudança: Nordvik, Zanzara e Urucuiana continuam com quase tudo para conferir. A causa não é
  a do cabeçalho com moeda.

## Depois (v0.2.4, aprovado em 24/12/2026)

- Riscado também pela observação: quando a observação da IA diz "riscado", a linha vai para
  conferir com "item ou preço riscado no documento" (alta), mesmo sem o campo marcado.
- Replay: Rua do Engenho volta a 3 linhas em prioridade alta. No desenvolvimento, 31 de 31, 568 de
  569 e 0 erro silencioso; a prioridade alta passa de 3,0% para 3,3%. São os 2 preços reescritos à
  mão do Bem-Te-Quer (Sofá Dona Flor e Poltrona Cafezinho).

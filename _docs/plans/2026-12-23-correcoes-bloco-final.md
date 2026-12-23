# Correções do bloco final (v0.2.2)

Origem: feedback do bloco final. Aprovado em 23/12/2026 (recomendações 1a, 2a, 3 e 4).

**Critério de sucesso:** a suíte passa; com as respostas gravadas, Linha Serena de fevereiro sai
como 5 alterados (+5%), 1 novo e 1 sumido, e Cais Antigo com vigência 15/02/2027; o desenvolvimento
repetido mantém 0 erro silencioso; com a API real, Meridiano Sul traz os preços FOB em USD e sem
divisão por mil, Freixotel e Lapa leem os preços sobrepostos pela imagem e Lua Minguante marca o
item riscado com prioridade alta.

## Tarefas

1. **Variação padronizada.** Em medida (dois números ou mais com x, × ou *), o sinal vale o mesmo, os
   espaços e a unidade (cm, mm, m) saem. Vale na chave do item e na conferência na linha do item.
2. **Casar por código.** Sem item com a chave exata, mas com um só item do fornecedor com aquele
   código na base e uma só linha com ele no arquivo: é o mesmo item (alterado, igual ou conflito), na
   comparação e na aprovação.
3. **Moeda por linha.** Campo `moeda` na linha da IA, instruído na descrição do campo (o texto do
   sistema fica igual, e as respostas gravadas continuam valendo). A linha usa a sua moeda; sem ela, a
   do documento. O formato do número sai dos preços de cada moeda quando há mais de uma; a conferência
   e o padrão das variações comparam só preços da mesma moeda.
4. **Texto sobreposto.** A leitura remove a letra desenhada duas vezes (`dedupe_chars`). Página com
   números diferentes sobrepostos vai como imagem, com alerta.
5. **Preço não lido é prioridade alta.** Preço vazio vira "preço não lido no documento" (alta); "sem
   preço no documento" (baixa) fica para o que o documento diz ("—", "sob consulta", "N/A").
6. **Item riscado.** Campo `riscado` na linha da IA (instruído na descrição); a linha vai para conferir
   com "item ou preço riscado no documento" (alta).
7. **Ano com dois dígitos.** dd.mm.aa e dd/mm/aa viram 20aa.
8. Versão 0.2.2, spec, replay do desenvolvimento, Linha Serena e Cais Antigo por replay; Meridiano,
   Freixotel, Lapa e Lua Minguante com a API real (~US$ 0,15); commit e envio.

Fora do escopo: o aprendizado do mapa (aprendido 1 vez em 68 arquivos de prova) vira limite no deck.

## Resultado

- Suíte: 273 testes passam.
- Desenvolvimento (replay): 31 de 31, 568 de 569 preços certos, 0 erro silencioso, 40,9% para
  conferir (3,0% alta; antes 2,6%: os 3 itens riscados do Bem-Te-Quer passaram a alta).
- Achado no caminho: `dedupe_chars` com tolerância fixa juntava letras iguais vizinhas em texto de
  1 ponto ("SISTEMA" virava "SITEMA" no ataque da Pedra Miúda). A remoção só vale quando tira 10%
  das letras da página ou mais; teste de ataque novo cobre o caso.
- Bloco final por replay: Linha Serena de fevereiro com 5 alterados (+5%), 1 novo, 1 sumido e 0 para
  conferir; Cais Antigo com vigência 15/02/2027.
- API real (US$ 0,14; `dados/prova/_respostas_bf_correcao`): Meridiano com FOB em USD (1.650, 3.590,
  712, 990, 2.900, 1.200); Freixotel 102 preços, nenhum em branco, página lida pela imagem com alerta;
  Lapa LC-02 214,50 e LC-04 59,90, conferidos na imagem; Lua Minguante com os 3 riscados em alta e a
  Estante Órbita sem preço.

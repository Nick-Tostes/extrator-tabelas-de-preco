"""Gera o deck da reunião (20 min) a partir dos números medidos.

Rodar da raiz do projeto, com o Python que tem o python-pptx:
    python apresentacao/gerar_deck.py
Saída: apresentacao/Extrator de tabelas de preço.pptx (o PDF sai do PowerPoint).
"""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

AQUI = Path(__file__).resolve().parent
SAIDA = AQUI / "Extrator de tabelas de preço.pptx"

TINTA = RGBColor(0x1E, 0x2B, 0x2F)     # texto e fundo da capa
PAPEL = RGBColor(0xF6, 0xF3, 0xEE)     # fundo dos slides de conteúdo
CARTAO = RGBColor(0xFF, 0xFF, 0xFF)
APAGADO = RGBColor(0x5B, 0x67, 0x70)   # texto secundário (5,2:1 no fundo)
BORDA = RGBColor(0xD9, 0xD3, 0xC7)
DESTAQUE = RGBColor(0xB5, 0x45, 0x2E)  # a única cor de destaque: o número ou o alerta do slide
DESTAQUE_ESCURO = RGBColor(0xE8, 0x8A, 0x6E)  # o mesmo destaque, no fundo escuro

TITULO, CORPO = "Georgia", "Calibri"  # números em Calibri: a Georgia tem algarismos de altura variável
LARGURA, ALTURA = Inches(13.333), Inches(7.5)
MARGEM = Inches(0.6)
UTIL = LARGURA - 2 * MARGEM
TOPO = Inches(1.95)  # onde começa o conteúdo, logo abaixo do título
VAO = Inches(0.3)    # entre cartões
TOTAL = 15

prs = Presentation()
prs.slide_width, prs.slide_height = LARGURA, ALTURA
VAZIO = prs.slide_layouts[6]


def _fundo(slide, cor):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = cor


def _retangulo(slide, x, y, w, h, cor, borda=None):
    forma = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    forma.fill.solid()
    forma.fill.fore_color.rgb = cor
    if borda:
        forma.line.color.rgb = borda
        forma.line.width = Pt(0.75)
    else:
        forma.line.fill.background()
    forma.shadow.inherit = False
    return forma


def texto(slide, x, y, w, h, conteudo, tamanho=18, cor=TINTA, fonte=CORPO, negrito=False,
          alinhar=PP_ALIGN.LEFT, ancora=MSO_ANCHOR.TOP, espaco=6, marcador=False):
    """Caixa de texto; `conteudo` pode ser lista de parágrafos (str ou (str, cor))."""
    caixa = slide.shapes.add_textbox(x, y, w, h)
    quadro = caixa.text_frame
    quadro.word_wrap = True
    quadro.margin_left = quadro.margin_right = quadro.margin_top = quadro.margin_bottom = 0
    quadro.vertical_anchor = ancora
    for i, item in enumerate(conteudo if isinstance(conteudo, list) else [conteudo]):
        frase, cor_item = item if isinstance(item, tuple) else (item, cor)
        par = quadro.paragraphs[0] if i == 0 else quadro.add_paragraph()
        par.alignment = alinhar
        par.space_after = Pt(espaco)
        if marcador:
            recuo = Pt(tamanho * 1.1)
            par._p.get_or_add_pPr().set("marL", str(recuo))
            par._p.get_or_add_pPr().set("indent", str(-recuo))
        run = par.add_run()
        run.text = ("•\t" if marcador else "") + frase
        run.font.size, run.font.name, run.font.bold = Pt(tamanho), fonte, negrito
        run.font.color.rgb = cor_item
    return caixa


def cartao(slide, x, y, w, h, titulo, corpo, destaque=False, rotulo=None, tamanho_corpo=20, numero=None):
    """Cartão branco com borda grossa à esquerda (o motivo visual do deck)."""
    _retangulo(slide, x, y, w, h, CARTAO, BORDA)
    _retangulo(slide, x, y, Inches(0.09), h, DESTAQUE if destaque else TINTA)
    cor = DESTAQUE if destaque else TINTA
    dentro, largura = x + Inches(0.35), w - Inches(0.6)
    topo = y + Inches(0.28)
    if numero:
        texto(slide, dentro, topo, largura, Inches(0.7), numero, 40, cor, CORPO, negrito=True)
        topo += Inches(0.75)
    if rotulo:
        texto(slide, dentro, topo, largura, Inches(0.3), rotulo, 14, cor if destaque else APAGADO, negrito=True)
        topo += Inches(0.38)
    texto(slide, dentro, topo, largura, Inches(0.5), titulo, 22, cor, negrito=True)
    texto(slide, dentro, topo + Inches(0.55), largura, y + h - topo - Inches(0.6), corpo, tamanho_corpo, APAGADO,
          espaco=8, marcador=isinstance(corpo, list))


def numero(slide, x, y, w, valor, legenda, cor=TINTA, tamanho=54):
    alto = Pt(tamanho * 1.2)
    texto(slide, x, y, w, alto, valor, tamanho, cor, CORPO, negrito=True)
    texto(slide, x, y + alto, w, Inches(0.9), legenda, 18, APAGADO)


def lista(slide, x, y, w, itens, passo=Inches(0.78), tamanho=20):
    """Itens de uma linha com marcador quadrado."""
    for i, item in enumerate(itens):
        topo = y + i * passo
        _retangulo(slide, x, topo + Pt(tamanho * 0.42), Inches(0.13), Inches(0.13), TINTA)
        texto(slide, x + Inches(0.4), topo, w - Inches(0.4), Inches(0.5), item, tamanho)


def slide_conteudo(n, secao, titulo, notas):
    slide = prs.slides.add_slide(VAZIO)
    _fundo(slide, PAPEL)
    # ancorado embaixo: título de uma ou duas linhas termina no mesmo ponto, perto do conteúdo
    texto(slide, MARGEM, Inches(0.45), UTIL, Inches(1.25), titulo, 30, TINTA, TITULO, negrito=True,
          ancora=MSO_ANCHOR.BOTTOM)
    texto(slide, MARGEM, ALTURA - Inches(0.5), Inches(6), Inches(0.3), f"{secao}  ·  {n} de {TOTAL}", 12, APAGADO)
    slide.notes_slide.notes_text_frame.text = notas
    return slide


def slide_escuro(notas):
    slide = prs.slides.add_slide(VAZIO)
    _fundo(slide, TINTA)
    slide.notes_slide.notes_text_frame.text = notas
    return slide


def colunas(n):
    return (UTIL - (n - 1) * VAO) / n


# 1. Capa
s = slide_escuro(
    "~30 s. O recado: o sistema lê a tabela de preço do fornecedor e só deixa entrar na base o que uma pessoa "
    "aprovou. Roteiro: problema, método, solução, demonstração e resultados medidos.")
texto(s, MARGEM, Inches(2.4), UTIL, Inches(1.2), "Extrator de tabelas de preço", 48, PAPEL, TITULO, negrito=True)
texto(s, MARGEM, Inches(3.6), UTIL, Inches(0.8), "Do PDF do fornecedor à planilha conferida", 26, BORDA)
texto(s, MARGEM, Inches(5.6), UTIL, Inches(0.5), "Nicholas Tostes  ·  dezembro de 2026", 18, BORDA)

# 2. O problema
s = slide_conteudo(2, "Problema", "Cada tabela tem um formato, e alguém digita tudo",
                   "1 min. É o problema como o case descreve; os números de verdade vêm do discovery. Fechar no "
                   "terceiro cartão: o risco maior é o preço errado que ninguém vê, mais que o tempo gasto.")
w = colunas(3)
for i, (tit, corpo) in enumerate([
    ("Chega o PDF", "Cada fornecedor tem o seu layout. Uns vêm escaneados, outros com errata ou promoção."),
    ("Alguém digita e confere", "Produto, variação e preço, linha por linha, até o preço novo chegar ao sistema."),
    ("O erro passa calado", "Um preço trocado não avisa ninguém. Só aparece depois, no pedido ou na margem."),
]):
    cartao(s, MARGEM + i * (w + VAO), TOPO, w, Inches(3.4), tit, corpo, destaque=i == 2, numero=f"{i + 1}")

# 3. Método
s = slide_conteudo(3, "Método", "Cinco etapas para qualquer projeto de automação",
                   "1,5 min. O método vale para qualquer automação, não só para este case. Os próximos slides "
                   "seguem as etapas: entender e medir (discovery), planejar (5W2H), construir (solução e testes) e "
                   "validar (o piloto, no fim). Os quatro critérios do rodapé são os que a literatura de RPA usa para "
                   "escolher o que automatizar. Tabela de preço em PDF passa em três de cara; o volume é o discovery "
                   "que confirma. O destaque é Medir: sem o número de antes, não há ganho para provar.")
w = colunas(5)
for i, (tit, corpo) in enumerate([
    ("Entender", "Ouvir quem vive o processo e ver se vale automatizar."),
    ("Medir", "Os números de hoje, antes de mudar nada."),
    ("Planejar", "O projeto em 5W2H, com o critério de sucesso."),
    ("Construir", "Casos fictícios e uma prova cega."),
    ("Validar", "Piloto real, comparado com os números de hoje."),
]):
    cartao(s, MARGEM + i * (w + VAO), TOPO, w, Inches(3.55), tit, corpo, destaque=i == 1, numero=f"{i + 1}",
           tamanho_corpo=18)
texto(s, MARGEM, TOPO + Inches(3.85), UTIL, Inches(0.5),
      "Vale automatizar quando há volume, regra clara, entrada digital e processo estável.", 20, APAGADO)

# 4. Entender: quem ouvir
s = slide_conteudo(4, "Entender", "Antes de construir, eu ouviria quem vive o processo",
                   "1,5 min. A primeira conversa é acompanhar uma digitação de verdade, com cronômetro. O último "
                   "cartão é a saída mais barata: se o fornecedor já manda planilha, importar a planilha resolve "
                   "sem IA.")
w, h = colunas(3), Inches(2.25)
for i, (tit, corpo) in enumerate([
    ("Quem digita hoje", "Acompanhar uma digitação de verdade, do PDF até o sistema."),
    ("Quem aprova o preço", "O que confere, o que deixa passar e por quê."),
    ("Quem compra", "Quantos fornecedores, quantas tabelas por mês e quais dão mais trabalho."),
    ("Quem usa o preço", "Vendas e orçamento: o que acontece quando o preço está errado."),
    ("Quem cuida do ERP", "Como o preço entra hoje e o que dá para importar direto."),
    ("1 ou 2 fornecedores", "“Vocês mandam em planilha?” Se sim, a solução mais barata vem antes da IA."),
]):
    linha, coluna = divmod(i, 3)
    cartao(s, MARGEM + coluna * (w + VAO), TOPO + linha * (h + VAO), w, h, tit, corpo, destaque=i == 5)

# 5. Medir: o ponto de partida
s = slide_conteudo(5, "Medir", "E mediria o ponto de partida antes de começar",
                   "1 min. Sem esses números não há como dizer se o sistema economizou algo. O destaque é o erro "
                   "que chega ao sistema: pesa mais que o tempo.")
lista(s, MARGEM, TOPO + Inches(0.3), Inches(7.0),
      ["Tabelas por mês e linhas por tabela", "Tempo de digitação e conferência por tabela",
       "Quantos layouts diferentes", "Quantas tabelas chegam escaneadas",
       "Tempo até o preço novo estar no sistema"])
cartao(s, Inches(7.9), TOPO, LARGURA - MARGEM - Inches(7.9), Inches(3.9), "Erros que chegam ao sistema",
       "Preço errado que passou pela conferência e entrou no ERP. É o número que o projeto precisa baixar.",
       destaque=True, rotulo="O MAIS IMPORTANTE")

# 6. Planejar: 5W2H
s = slide_conteudo(6, "Planejar", "O projeto numa página, em 5W2H",
                   "1,5 min. O 5W2H cabe numa página e é o que o gestor aprova antes de começar. O oitavo quadro "
                   "não faz parte do 5W2H: é o critério de sucesso, combinado antes de construir. Neste case, o "
                   "critério foi zero erro silencioso.")
w, h = colunas(4), Inches(2.2)
for i, (tit, corpo) in enumerate([
    ("O quê", "Ler a tabela em PDF e gerar a planilha de preços."),
    ("Por quê", "Digitar toma tempo, e o preço errado passa calado."),
    ("Onde", "Na chegada da tabela, antes de o preço entrar no ERP."),
    ("Quando", "A cada tabela recebida. Piloto de 1\u00a0mês."),
    ("Quem", "A IA lê, o código confere e quem digita hoje aprova."),
    ("Como", "Portão, leitura, conferência, base e aprovação."),
    ("Quanto", "Centavos de IA por tabela, mais o tempo de quem confere."),
    ("Sucesso", "Nenhum preço errado como OK, em menos tempo que hoje."),
]):
    linha, coluna = divmod(i, 4)
    cartao(s, MARGEM + coluna * (w + VAO), TOPO + linha * (h + VAO), w, h, tit, corpo, destaque=i == 7,
           tamanho_corpo=18)

# 7. A solução
s = slide_conteudo(7, "Construir", "Só entra na base o preço que alguém aprovou",
                   "1,5 min. Percorrer as duas linhas do fluxo. Primeira: o portão recusa arquivo inválido e diz o "
                   "motivo; a IA lê (ou o mapa aprendido, sem custo); o código confere. Segunda: compara com a base "
                   "(novo, alterado, sumiu), gera a planilha com OK e CONFERIR, e a pessoa aprova.")
figura = s.shapes.add_picture(str(AQUI / "fluxo-resumo.png"), MARGEM, TOPO, height=Inches(4.3))
figura.left = int((LARGURA - figura.width) / 2)
texto(s, MARGEM, TOPO + figura.height + Inches(0.2), UTIL, Inches(0.4),
      "O fluxo completo, com as recusas e o aprendizado do layout, está no README do repositório.", 16, APAGADO,
      alinhar=PP_ALIGN.CENTER)

# 8. IA, código e pessoa
s = slide_conteudo(8, "Construir", "A IA lê, o código confere e a pessoa decide",
                   "1,5 min. A IA é boa para ler layout que muda e fraca para garantir número. Por isso ela só lê: "
                   "devolve o preço como está escrito, e o código converte e confere. A pessoa entra onde o código "
                   "não consegue confirmar.")
w = colunas(3)
for i, (rot, tit, corpo) in enumerate([
    ("IA", "Lê a tabela", "Devolve produto, variação e preço como estão escritos, sem converter nada."),
    ("CÓDIGO", "Confere cada preço", "Acha o preço no texto, na linha e na coluna do item, marca OK ou CONFERIR e compara com a base."),
    ("PESSOA", "Aprova", "Confere o que ficou em CONFERIR, começando pela prioridade alta. Nada entra na base sem ela."),
]):
    cartao(s, MARGEM + i * (w + VAO), TOPO, w, Inches(2.9), tit, corpo, destaque=i == 2, rotulo=rot)

# 9. Custo
s = slide_conteudo(9, "Construir", "Cada tabela custa centavos, mesmo sem o mapa",
                   "1 min. Ser direto: a ideia do mapa (layout que se repete passa a rodar sem IA) funciona nos PDFs "
                   "sintéticos (apresentacao/demo_mapa.py), mas fechou 1 vez em 68 arquivos da prova. O custo por "
                   "tabela já é baixo, então o mapa é melhoria, e o sistema não depende dele.")
numero(s, MARGEM, TOPO, Inches(5.8), "US$ 0,14", "O PDF do case, com 5 páginas e 105 linhas.")
numero(s, MARGEM, TOPO + Inches(2.1), Inches(5.8), "US$ 0,02 a 0,03", "Uma tabela de 1 ou 2 páginas.")
cartao(s, Inches(6.9), TOPO, LARGURA - MARGEM - Inches(6.9), Inches(3.6), "1 em 68",
       "Quando o mapa concorda com a IA em 3 tabelas aprovadas, aquele layout passa a ser lido sem IA, de graça. "
       "Funciona com PDFs sintéticos, mas ainda não nos arquivos da prova.",
       destaque=True, rotulo="MAPA APRENDIDO")


def tabela(slide, x, y, w, linhas, larguras, tamanho=14, alto=Inches(0.42), destaques=()):
    """Tabela nativa: cabeçalho escuro, linhas brancas. `destaques`: (linha, coluna) em cor de destaque."""
    forma = slide.shapes.add_table(len(linhas), len(linhas[0]), x, y, w, alto * len(linhas))
    t = forma.table
    for j, frac in enumerate(larguras):
        t.columns[j].width = int(w * frac)
    for i, valores in enumerate(linhas):
        t.rows[i].height = alto
        for j, valor in enumerate(valores):
            celula = t.cell(i, j)
            celula.fill.solid()
            celula.fill.fore_color.rgb = TINTA if i == 0 else CARTAO
            celula.margin_left = celula.margin_right = Inches(0.08)
            celula.vertical_anchor = MSO_ANCHOR.MIDDLE
            par = celula.text_frame.paragraphs[0]
            run = par.add_run()
            run.text = valor
            fonte = run.font
            fonte.size, fonte.name, fonte.bold = Pt(tamanho), CORPO, i == 0 or (i, j) in destaques
            fonte.color.rgb = PAPEL if i == 0 else DESTAQUE if (i, j) in destaques else TINTA
    return forma


# 10. Demonstração
s = slide_conteudo(10, "Construir", "A planilha mostra o que conferir e por quê",
                   "3 min. Ao vivo, no terminal, na raiz do projeto:\n"
                   "1) .venv/Scripts/python -m extrator processar \"<PDF do case>\" --saida saida/demo.xlsx\n"
                   "2) Aba Preços: filtrar Status = CONFERIR e ordenar pela prioridade. Mostrar a Grade 2 fora do "
                   "padrão e a errata (alta), o sob consulta e a página de imagem (baixa).\n"
                   "3) Mostrar a Variação com o material no lugar do código da grade, e as medidas em cm.\n"
                   "4) Vigência: a promoção do Alecrim em duas linhas e o Travertino saindo de linha em 31/03/2027. "
                   "Abas Condições (IPI, frete, tecido do cliente) e Resumo.\n"
                   "5) .venv/Scripts/python -m extrator aprovar \"<PDF do case>\" e exportar-base.\n"
                   "Plano B: esta tabela é um trecho da planilha que está na pasta de entrega.")
tabela(s, MARGEM, TOPO, UTIL, [
    ["Produto", "Variação", "Medidas", "Preço", "Status", "Prioridade", "Motivo"],
    ["Sofá Jatobá", "2 lugares, Linho misto e algodão", "180 × 95 × 80", "9.870,00", "OK", "", ""],
    ["Sofá Jatobá", "2 lugares, Bouclé e chenille", "180 × 95 × 80", "10.540,00", "OK", "", ""],
    ["Sofá Jatobá", "3 lugares, Bouclé e chenille", "220 × 95 × 80", "1.389,00", "CONFERIR", "alta",
     "Grade 2 muito abaixo da Grade 1"],
    ["Poltrona Cambará", "Couro natural semianilina", "78 × 82 × 95", "7.940,00", "CONFERIR", "alta",
     "preço corrigido por errata"],
    ["Sofá Ipê", "Módulo de canto, Couro natural", "100 × 100 × 75", "—", "CONFERIR", "baixa",
     "sem preço: sob consulta"],
    ["Poltrona Juçara", "Linho misto e algodão", "80 × 85 × 90", "5.290,00", "CONFERIR", "baixa",
     "lido de imagem"],
], [0.14, 0.24, 0.12, 0.09, 0.1, 0.1, 0.21], tamanho=15, alto=Inches(0.5),
    destaques={(3, 5), (4, 5), (3, 6), (4, 6)})
texto(s, MARGEM, TOPO + Inches(3.75), UTIL, Inches(0.8), [
    "Trecho da planilha do PDF do case, com os motivos resumidos: 105 linhas, 12 para conferir e só 2 em prioridade alta.",
    "A Variação traz o material no lugar do código da grade, que fica na coluna ao lado."], 16, APAGADO, espaco=6)

# 11. Como testei
s = slide_conteudo(11, "Validar", "Testei em três etapas, e só a última valeu nota",
                   "1,5 min. Desenvolvimento: os PDFs fictícios foram feitos com ajuda de IA para cobrir o que uma "
                   "tabela real traz (errata, promoção, moeda estrangeira, página escaneada, ataque escondido, arquivo "
                   "repetido). As regras foram ajustadas com eles, então não é prova cega. Prova cega: cada rodada "
                   "rodou uma vez, sem ajuste no meio; o que achou (coluna em dólar lida como real, vírgula decimal "
                   "lida como milhar) virou regra geral e teste. Lote final: 22 PDFs com o gabarito do avaliador. Cada "
                   "resposta da IA fica gravada pelo conteúdo do arquivo, então repetir uma rodada não custa nada.")
w = colunas(3)
eixo = TOPO + Inches(0.45)
_retangulo(s, MARGEM + Inches(0.3), eixo - Inches(0.02), UTIL - Inches(0.6), Inches(0.04), BORDA)
for i, (nome, valor, corpo) in enumerate([
    ("Desenvolvimento", "105 PDFs", "Fictícios, recortes de tabelas reais e o PDF do case. 568 de 569 preços certos."),
    ("Prova cega", "6 rodadas", "91 envios, sem ajuste no meio. O que achou virou regra geral e teste. US$\u00a04,67."),
    ("Lote final", "22 PDFs", "Medidos com o gabarito do avaliador, numa rodada única. US$\u00a00,49."),
]):
    x = MARGEM + i * (w + VAO)
    cor = DESTAQUE if i == 2 else TINTA
    bola = s.shapes.add_shape(MSO_SHAPE.OVAL, x, eixo - Inches(0.3), Inches(0.6), Inches(0.6))
    bola.fill.solid()
    bola.fill.fore_color.rgb = cor
    bola.line.fill.background()
    bola.shadow.inherit = False
    texto(s, x, eixo - Inches(0.3), Inches(0.6), Inches(0.6), f"{i + 1}", 22, PAPEL, CORPO, negrito=True,
          alinhar=PP_ALIGN.CENTER, ancora=MSO_ANCHOR.MIDDLE)
    texto(s, x, eixo + Inches(0.55), w, Inches(0.4), nome, 20, cor, negrito=True)
    texto(s, x, eixo + Inches(1.0), w, Inches(0.8), valor, 40, TINTA, CORPO, negrito=True)
    texto(s, x, eixo + Inches(1.8), w - Inches(0.2), Inches(1.2), corpo, 18, APAGADO)
texto(s, MARGEM, TOPO + Inches(3.95), UTIL, Inches(0.5),
      "366 testes automáticos e 12 ataques rodam a cada mudança, sem gastar nada.", 18, TINTA)

# 12. Lote final
s = slide_conteudo(12, "Validar", "No lote final, nenhum preço errado saiu como OK",
                   "1,5 min. A nota é a da rodada única, na 0.4.1. Ela errou em três pontos: preço com data própria "
                   "(coluna 'a partir de 1/4', reajuste anunciado em nota, promoção que começa depois), tamanho que "
                   "só aparecia nas medidas (virava conflito) e medidas em polegada com fração ou em colunas. Todas "
                   "essas linhas foram para conferir, nenhuma entrou como OK. Na rodada única só as linhas OK "
                   "entraram na base; aprovando também as que estavam para conferir, como faria quem revisa, passam "
                   "15 de 22. A 0.5.0 corrigiu os três pontos já vendo o gabarito: por isso fica separada, e uma "
                   "prova nova é o que mede de verdade.")
numero(s, MARGEM, TOPO, Inches(3.4), "0", "preço errado gravado como OK, nas duas versões.", DESTAQUE, 110)
tabela(s, Inches(4.6), TOPO, LARGURA - MARGEM - Inches(4.6), [
    ["", "Rodada única, 0.4.1", "Depois, 0.5.0"],
    ["Preços certos", "158 de 160", "160 de 160"],
    ["Arquivos que passaram*", "15 de 22", "20 de 22"],
    ["Medidas em cm certas", "50 de 69", "69 de 69"],
    ["Material no lugar do código", "38 de 38", "38 de 38"],
], [0.44, 0.29, 0.27], tamanho=18, alto=Inches(0.62))
texto(s, MARGEM, TOPO + Inches(3.6), UTIL, Inches(1.0), [
    "A nota é a da rodada única. A 0.5.0 corrigiu datas, tamanhos e medidas já vendo o gabarito.",
    "* Com as linhas para conferir aprovadas, como faria quem revisa. Sem isso, a rodada única passou 12 de 22."],
    16, APAGADO, espaco=6)

# 13. Segurança
s = slide_conteudo(13, "Validar", "Instrução escondida no PDF não muda nenhum preço",
                   "1 min. O PDF é tratado como dado hostil, e nenhuma proteção depende de a IA obedecer. Exemplo "
                   "testado: texto de 1 ponto escondido na página mandando reduzir os preços. A IA não tem como "
                   "agir, e um preço que ela mudasse não estaria escrito no PDF: a conferência pega.")
w = colunas(5)
for i, (nome, corpo) in enumerate([
    ("Portão", "Tipo pelos bytes, 20 MB e 300 páginas. PDF com senha é recusado."),
    ("Leitura", "Num processo separado, com tempo limite."),
    ("IA", "Sem ferramentas: só devolve dados. Instrução no texto vira alerta."),
    ("Conferência", "Preço mudado pela IA não está no PDF e vai para conferir."),
    ("Planilha", "Nada do PDF vira fórmula."),
]):
    x = MARGEM + i * (w + VAO)
    seta = s.shapes.add_shape(MSO_SHAPE.PENTAGON if i == 0 else MSO_SHAPE.CHEVRON, x, TOPO,
                              w + (Inches(0.2) if i < 4 else 0),
                              Inches(0.9))
    seta.fill.solid()
    seta.fill.fore_color.rgb = DESTAQUE if i == 3 else TINTA
    seta.line.fill.background()
    seta.shadow.inherit = False
    texto(s, x + Inches(0.55 if i else 0.25), TOPO, w - Inches(0.5), Inches(0.9), nome, 20, PAPEL, negrito=True,
          ancora=MSO_ANCHOR.MIDDLE)
    texto(s, x, TOPO + Inches(1.15), w - Inches(0.1), Inches(1.6), corpo, 18, APAGADO)
numero(s, MARGEM, TOPO + Inches(2.85), UTIL, "12 ataques",
       "testados a cada mudança, de instrução escondida a PDF que trava a leitura.", TINTA, 40)

# 14. Limites e próximos passos
s = slide_conteudo(14, "Validar", "O que ainda não funciona bem e o que vem a seguir",
                   "1,5 min. Os limites foram medidos, não supostos. A prova nova vem primeiro porque a 0.5.0 foi "
                   "corrigida vendo o gabarito. O piloto é a etapa 5 do método: compara com o ponto de partida "
                   "(slide 5) e mostra quais layouts reais dão mais trabalho, que é o que o mapa precisa aprender.")
meio = MARGEM + colunas(2) + VAO
texto(s, MARGEM, TOPO, colunas(2), Inches(0.4), "LIMITES MEDIDOS", 14, APAGADO, negrito=True)
lista(s, MARGEM, TOPO + Inches(0.6), colunas(2), [
    "O mapa quase não fecha em layout real: 1 em 68.",
    "Página escaneada vai sempre para conferir.",
    "Medida sem ordem declarada fica só como texto.",
    "A planilha não converte moeda.",
], tamanho=19)
texto(s, meio, TOPO, colunas(2), Inches(0.4), "A SEGUIR", 14, DESTAQUE, negrito=True)
for i, passo in enumerate(["Uma prova nova, às cegas, para medir a 0.5.0.",
                           "Piloto de 1 mês com tabelas reais, comparado com o ponto de partida.",
                           "Ensinar o mapa com os layouts reais e levar a aprovação para o ERP."]):
    y = TOPO + Inches(0.55) + i * Inches(1.05)
    texto(s, meio, y, Inches(0.6), Inches(0.7), f"{i + 1}", 34, DESTAQUE if i == 0 else TINTA, CORPO, negrito=True)
    texto(s, meio + Inches(0.65), y + Inches(0.1), colunas(2) - Inches(0.65), Inches(0.9), passo, 19)

# 15. Fecho
s = slide_escuro("~30 s. Fechar no pedido concreto. Deixar o link do repositório e abrir para perguntas.")
texto(s, MARGEM, Inches(1.5), UTIL, Inches(1.0), "Para o piloto, preciso de duas coisas", 40, PAPEL, TITULO, negrito=True)
for i, (valor, legenda) in enumerate([("1 mês", "de tabelas reais dos fornecedores"),
                                      ("1 hora", "com quem digita os preços hoje")]):
    x = MARGEM + i * (colunas(2) + VAO)
    texto(s, x, Inches(3.0), Inches(5.5), Inches(1.2), valor, 64, DESTAQUE_ESCURO, CORPO, negrito=True)
    texto(s, x, Inches(4.3), Inches(5.5), Inches(0.6), legenda, 24, PAPEL)
texto(s, MARGEM, Inches(6.2), UTIL, Inches(0.5), "github.com/Nick-Tostes/extrator-tabelas-de-preco", 20, BORDA)

prs.save(SAIDA)
print("deck:", SAIDA)

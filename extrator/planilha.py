"""Planilha de saída: Preços, Mudanças, Condições, Resumo e Legenda.

Uma linha por informação, sem célula mesclada. Texto é sempre gravado como texto, então um
produto chamado "=HYPERLINK(...)" nunca vira fórmula.
"""

from collections import Counter
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from extrator import VERSAO
from extrator.conferencia import prioridade
from extrator.modelos import MOEDAS, Linha, Mudanca, ResultadoArquivo, Revisada
from extrator.normalizar import converter_preco

COLUNAS_PRECOS = ["Nº", "Fornecedor", "Código do fornecedor", "Produto", "Variação", "Grade do fornecedor", "Medidas",
                  "Largura (cm)", "Profundidade (cm)", "Altura (cm)", "Unidade", "Moeda", "Preço", "Status",
                  "Prioridade", "Motivo", "Observação", "Vigência início", "Vigência fim", "Arquivo", "Página"]
COLUNAS_MUDANCAS = ["Classificação", "Status", "Fornecedor", "Código do fornecedor", "Produto", "Variação",
                    "Preço anterior", "Preço novo", "Moeda", "Variação (%)", "Vigência anterior", "Vigência nova",
                    "Vigência nova até"]
COLUNAS_CONDICOES = ["Fornecedor", "Arquivo", "Página", "Condição", "Conferência"]
COLUNAS_RESUMO = ["Fornecedor", "Arquivo", "Páginas", "Linhas", "Para conferir", "Para conferir (prioridade alta)",
                  "Caminho", "Estado do mapa",
                  "Novos", "Iguais", "Alterados", "Conflitos", "Sumidos", "Duplicadas descartadas",
                  "Tokens de entrada", "Tokens de saída", "Custo estimado (US$)", "Alertas", "Processado em",
                  "Conferência aprovada em"]

FORMATO_PRECO = "#,##0.00##"
FORMATO_DATA = "DD/MM/YYYY"
FORMATO_DATAHORA = "DD/MM/YYYY HH:MM"
FORMATO_PCT = "0.00"
FORMATO_CUSTO = "0.0000"
DESTAQUE = PatternFill(start_color="FFF4CC", end_color="FFF4CC", fill_type="solid")
DESTAQUE_ALTA = PatternFill(start_color="F8CBAD", end_color="F8CBAD", fill_type="solid")
FONTE = "Arial"
CABECALHO = PatternFill(start_color="000000", end_color="000000", fill_type="solid")
COM_QUEBRA = {"Motivo", "Observação", "Condição", "Alertas"}  # texto longo: quebra a linha em vez de alargar

LEGENDA = [
    ("Status OK", "Todas as conferências automáticas passaram."),
    ("Status CONFERIR", "Alguma conferência falhou. O motivo está na coluna Motivo. "
     "Linhas para conferir não entram na base ao aprovar."),
    ("Prioridade alta", "Conferir primeiro: o preço pode estar errado (não achado, ambíguo, em conflito, "
     "documento inconsistente e afins). Destaque mais forte."),
    ("Prioridade baixa", "O preço foi achado na página e só a posição dele na linha do item, ou a leitura de imagem, "
     "não deu para confirmar; o documento não traz preço para o item (célula vazia, sob consulta); ou o item está "
     "fora de linha."),
    ("Vigência início e fim", "De quando a quando o preço vale. Fim em branco: sem prazo. Promoção com prazo vira duas "
     "linhas: o preço da promoção até o fim e o preço normal a partir do dia seguinte. Item que sai de linha tem o "
     "fim na data de saída."),
    ("Variação e Grade do fornecedor", "Quando o documento explica o código da variação numa legenda (grade de "
     "tecido, código de acabamento), a Variação mostra o material e a Grade do fornecedor guarda o código, que é "
     "o que vai no pedido ao fornecedor."),
    ("Medidas", "Como estão no PDF. Largura, Profundidade e Altura em cm, preenchidas quando o documento diz a "
     "ordem das medidas. Em item redondo, largura e profundidade são o diâmetro."),
    ("Moeda", "A moeda do documento (BRL, USD, EUR). A planilha não converte: o preço fica como está no PDF. "
     "Em branco quando o documento não diz: preencha antes de aprovar."),
    ("Condições", "Aba com as condições gerais do fornecedor (imposto, frete, pagamento, desconto), uma por linha, "
     "como estão escritas no PDF. Não são aplicadas aos preços."),
    ("Célula vazia", "O PDF não traz essa informação."),
    ("Aprovar uma linha", "Para aprovar uma linha em CONFERIR, corrija o preço e a moeda se preciso, troque o Status "
     "para OK e rode aprovar com esta planilha."),
]
LEGENDA_MUDANCAS = [  # só quando a aba Mudanças existe
    ("Aba Mudanças", "O que este envio muda na base. Itens iguais aos da base não aparecem aqui."),
    ("novo", "Item que não existia na base."),
    ("igual", "Item com o mesmo preço da base. Não é gravado de novo."),
    ("alterado", "Preço diferente com vigência mais nova. Vira nova versão, e a anterior fica no histórico."),
    ("conflito", "Preço diferente com a mesma vigência ou mais antiga. Não é gravado."),
    ("sumiu", "Estava na base e não veio neste arquivo."),
]


def _cabecalho(ws) -> None:
    for celula in ws[1]:
        celula.font = Font(name=FONTE, bold=True, color="FFFFFF")
        celula.fill = CABECALHO
        celula.alignment = Alignment(vertical="top")


def _pagina(ws) -> None:
    """Sem linhas de grade; impressão em paisagem, uma página de largura, repetindo o cabeçalho."""
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"


def _escrever(ws, nome_tabela: str, colunas: list[str], linhas: list[list], formatos: dict[int, str],
              congelar: str = "A2") -> None:
    ws.append(colunas)
    _cabecalho(ws)
    for i, valores in enumerate(linhas, start=2):
        for j, valor in enumerate(valores, start=1):
            celula = ws.cell(row=i, column=j)
            celula.font = Font(name=FONTE)
            celula.alignment = Alignment(vertical="top", wrap_text=colunas[j - 1] in COM_QUEBRA)
            if isinstance(valor, str):
                valor = ILLEGAL_CHARACTERS_RE.sub("", valor)  # caractere de controle quebra o .xlsx
            celula.value = valor
            if isinstance(valor, str):
                celula.data_type = "s"  # texto nunca vira fórmula
            if j in formatos and valor is not None:
                celula.number_format = formatos[j]
    ultima = get_column_letter(len(colunas))
    if linhas:
        ws.add_table(Table(displayName=nome_tabela, ref=f"A1:{ultima}{len(linhas) + 1}",
                           tableStyleInfo=TableStyleInfo(name="TableStyleLight1", showRowStripes=True)))
    else:
        ws.auto_filter.ref = f"A1:{ultima}1"
    ws.freeze_panes = congelar
    _pagina(ws)
    for j, nome in enumerate(colunas, start=1):
        maior = max([len(nome)] + [len(str(v[j - 1])) for v in linhas if v[j - 1] is not None])
        ws.column_dimensions[get_column_letter(j)].width = min(maior + 4, 60)  # folga para a letra em Arial e o botão do filtro


def _precos(ws, linhas: list[Linha]) -> None:
    numero = Counter()  # Nº da linha dentro do arquivo: é por ele que a revisão volta para a aprovação
    valores = []
    for l in linhas:
        numero[l.arquivo] += 1
        valores.append([numero[l.arquivo], l.fornecedor, l.codigo, l.produto, l.variacao_exibida, l.grade, l.medidas,
                        l.largura, l.profundidade, l.altura, l.unidade, l.moeda, l.preco, l.status, prioridade(l),
                        "; ".join(l.motivos) or None, l.observacao, l.vigencia, l.vigencia_fim, l.arquivo, l.pagina])
    indice = lambda nome: COLUNAS_PRECOS.index(nome) + 1
    _escrever(ws, "Precos", COLUNAS_PRECOS, valores, {indice("Preço"): FORMATO_PRECO,
                                                      indice("Vigência início"): FORMATO_DATA,
                                                      indice("Vigência fim"): FORMATO_DATA},
              congelar=f"{get_column_letter(indice('Produto') + 1)}2")  # cabeçalho e colunas até Produto
    if linhas:
        faixa = f"A2:{get_column_letter(len(COLUNAS_PRECOS))}{len(linhas) + 1}"
        coluna = lambda nome: get_column_letter(indice(nome))
        ws.conditional_formatting.add(faixa, FormulaRule(formula=[f'${coluna("Prioridade")}2="alta"'],
                                                         fill=DESTAQUE_ALTA, stopIfTrue=True))
        ws.conditional_formatting.add(faixa, FormulaRule(formula=[f'${coluna("Status")}2="CONFERIR"'], fill=DESTAQUE))


def _preco_revisado(valor) -> Decimal | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float, Decimal)):
        preco = Decimal(str(valor))
        return preco if preco > 0 else None
    return converter_preco(valor, "br") if isinstance(valor, str) else None


def _moeda_revisada(valor) -> str | None:
    moeda = valor.strip().upper() if isinstance(valor, str) else None
    return moeda if moeda in MOEDAS else None


def ler_revisao(caminho: Path) -> dict[str, dict[int, Revisada]]:
    """Da planilha revisada pela pessoa: por arquivo, o Nº de cada linha deixada OK, o preço e a moeda dela.

    Só lê valores; fórmula não é calculada (vale o último valor salvo pelo Excel, ou nada).
    """
    ws = load_workbook(caminho, read_only=True, data_only=True)["Preços"]
    linhas = ws.iter_rows(values_only=True)
    colunas = {nome: i for i, nome in enumerate(next(linhas, ()))}
    revisao: dict[str, dict[int, Revisada]] = {}
    for valores in linhas:
        status, numero, arquivo = (valores[colunas[c]] for c in ("Status", "Nº", "Arquivo"))
        preco = _preco_revisado(valores[colunas["Preço"]])
        if (isinstance(status, str) and status.strip().upper() == "OK" and isinstance(numero, int)
                and isinstance(arquivo, str) and preco is not None):
            revisao.setdefault(arquivo, {})[numero] = Revisada(preco, _moeda_revisada(valores[colunas["Moeda"]]))
    return revisao


def _mudanca(m: Mudanca) -> list:
    pct = m.variacao_pct
    return [m.classificacao, m.status, m.fornecedor, m.codigo, m.produto, m.variacao_material or m.variacao, m.preco_anterior, m.preco_novo, m.moeda,
            pct.quantize(Decimal("0.01")) if pct is not None else None, m.vigencia_anterior, m.vigencia_nova,
            m.vigencia_fim_nova]


def aviso_repetido(r: ResultadoArquivo) -> str:
    quando = f"{r.processado_em:%d/%m/%Y %H:%M}"
    if r.original:
        return f"mesmo conteúdo de '{r.original}', processado em {quando}; nada a aprovar"
    if r.aprovado_em:
        return f"já processado em {quando} e aprovado; nada a aprovar"
    return f"já processado em {quando}; as linhas estão na planilha daquele processamento"


def _alertas(r: ResultadoArquivo) -> str | None:
    itens = list(r.alertas)
    if r.recusa:
        itens.insert(0, f"recusado: {r.recusa}")
    return "; ".join(itens) or None


def _resumo(r: ResultadoArquivo) -> list:
    if r.repetido:  # as linhas são as do processamento anterior; o custo é o desta leitura, se houve
        return [r.fornecedor, r.arquivo, r.paginas, 0, 0, 0, "repetido", None, 0, 0, 0, 0, 0, 0,
                r.tokens_entrada, r.tokens_saida, r.custo_usd, aviso_repetido(r), r.processado_em, r.aprovado_em]
    altas = sum(1 for linha in r.linhas if prioridade(linha) == "alta")
    return [r.fornecedor, r.arquivo, r.paginas, len(r.linhas), r.para_conferir, altas, r.caminho, r.estado_mapa,
            r.contagem("novo"), r.contagem("igual"), r.contagem("alterado"), r.contagem("conflito"),
            r.contagem("sumiu"), r.descartadas, r.tokens_entrada, r.tokens_saida, r.custo_usd, _alertas(r),
            r.processado_em, r.aprovado_em]


def _legenda(ws, com_mudancas: bool = False) -> None:
    ws.append(["Item", "Significado"])
    _cabecalho(ws)
    for item, significado in LEGENDA + (LEGENDA_MUDANCAS if com_mudancas else []) + [("Versão", f"extrator {VERSAO}")]:
        ws.append([item, significado])
        for celula in ws[ws.max_row]:
            celula.font = Font(name=FONTE)
            celula.alignment = Alignment(vertical="top", wrap_text=True)
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 90
    ws.freeze_panes = "A2"
    _pagina(ws)


def escrever_planilha(caminho: Path, resultados: list[ResultadoArquivo]) -> None:
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Preços"
    # Arquivo repetido devolve o resultado anterior: as linhas e mudanças dele já saíram naquela vez.
    _precos(ws, [linha for r in resultados if not r.repetido for linha in r.linhas])
    # primeira tabela do fornecedor: tudo é novo, não há com o que comparar, e a aba só repetiria a Preços
    todas = [m for r in resultados if not r.repetido for m in r.mudancas]
    com_mudancas = any(m.classificacao != "novo" for m in todas)
    if com_mudancas:
        _escrever(wb.create_sheet("Mudanças"), "Mudancas", COLUNAS_MUDANCAS,
                  [_mudanca(m) for m in todas if m.classificacao != "igual"],
                  {COLUNAS_MUDANCAS.index(nome) + 1: formato for nome, formato in (
                      ("Preço anterior", FORMATO_PRECO), ("Preço novo", FORMATO_PRECO), ("Variação (%)", FORMATO_PCT),
                      ("Vigência anterior", FORMATO_DATA), ("Vigência nova", FORMATO_DATA),
                      ("Vigência nova até", FORMATO_DATA))})
    condicoes = [[r.fornecedor, r.arquivo, c.pagina, c.texto,
                  "achada no texto" if c.confirmada else "não achada no texto: confira"]
                 for r in resultados if not r.repetido for c in r.condicoes]
    _escrever(wb.create_sheet("Condições"), "Condicoes", COLUNAS_CONDICOES, condicoes, {})
    _escrever(wb.create_sheet("Resumo"), "Resumo", COLUNAS_RESUMO, [_resumo(r) for r in resultados],
              {17: FORMATO_CUSTO, 19: FORMATO_DATAHORA, 20: FORMATO_DATAHORA})
    _legenda(wb.create_sheet("Legenda"), com_mudancas)
    wb.save(caminho)


def escrever_base(caminho: Path, linhas: list[Linha]) -> None:
    """Planilha com os preços vigentes de toda a base."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Preços"
    _precos(ws, linhas)
    _legenda(wb.create_sheet("Legenda"))
    wb.save(caminho)

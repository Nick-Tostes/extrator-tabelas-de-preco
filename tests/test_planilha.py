from datetime import date, datetime
from decimal import Decimal

from openpyxl import load_workbook

from extrator.modelos import Condicao, Linha, Mudanca, ResultadoArquivo
from extrator.planilha import COLUNAS_PRECOS, FORMATO_PRECO, escrever_base, escrever_planilha, ler_revisao

FORMULA = '=HYPERLINK("http://exemplo.invalido";"Clique")'


def _linha(produto="Painel", status="OK", motivos=()):
    return Linha(fornecedor="Madeiras Silva", produto=produto, variacao="15 mm", preco=Decimal("189.90"),
                 preco_texto="R$ 189,90", vigencia=date(2026, 12, 1), pagina=1, arquivo="a.pdf",
                 status=status, motivos=list(motivos))


def _resultado():
    return ResultadoArquivo(
        arquivo="a.pdf", sha256="s", fornecedor="Madeiras Silva", paginas=1, caminho="ia-texto",
        linhas=[_linha(FORMULA), _linha("Cola", "CONFERIR", ["preço não encontrado no texto da página 1"])],
        mudancas=[Mudanca(classificacao="novo", fornecedor="Madeiras Silva", produto="Cola", preco_novo=Decimal("32")),
                  Mudanca(classificacao="igual", fornecedor="Madeiras Silva", produto="Painel",
                          preco_novo=Decimal("189.90"))],
        tokens_entrada=1000, tokens_saida=200, custo_usd=Decimal("0.004"),
        processado_em=datetime(2026, 12, 22, 10, 0))


def _abrir(tmp_path, resultados):
    caminho = tmp_path / "saida" / "p.xlsx"
    escrever_planilha(caminho, resultados)
    return load_workbook(caminho)


def test_abas_e_cabecalho(tmp_path):
    wb = _abrir(tmp_path, [_resultado()])
    assert wb.sheetnames == ["Preços", "Mudanças", "Condições", "Resumo", "Legenda"]
    assert [c.value for c in wb["Preços"][1]] == COLUNAS_PRECOS


def test_preco_e_numero_e_vigencia_e_data(tmp_path):
    ws = _abrir(tmp_path, [_resultado()])["Preços"]
    celula = {nome: ws.cell(row=2, column=COLUNAS_PRECOS.index(nome) + 1) for nome in COLUNAS_PRECOS}
    assert float(celula["Preço"].value) == 189.9
    assert celula["Preço"].number_format == FORMATO_PRECO
    assert celula["Moeda"].value == "BRL"
    assert celula["Vigência início"].value.date() == date(2026, 12, 1)


def test_texto_com_igual_nao_vira_formula(tmp_path):
    celula = _abrir(tmp_path, [_resultado()])["Preços"]["D2"]
    assert celula.value == FORMULA
    assert celula.data_type == "s"


def test_tabela_com_filtro_e_cabecalho_congelado(tmp_path):
    ws = _abrir(tmp_path, [_resultado()])["Preços"]
    assert "Precos" in ws.tables
    assert ws.freeze_panes == "E2"  # cabeçalho e as colunas até Produto
    assert COLUNAS_PRECOS[3] == "Produto"


def test_status_prioridade_e_motivo_logo_depois_do_preco():
    i = COLUNAS_PRECOS.index("Preço")
    assert COLUNAS_PRECOS[i + 1:i + 4] == ["Status", "Prioridade", "Motivo"]
    assert COLUNAS_PRECOS[i - 1] == "Moeda"


def test_formato_das_abas_para_ler_e_imprimir(tmp_path):
    r = _resultado()
    r.alertas = ["texto longo de alerta"]
    r.condicoes = [Condicao(pagina=1, texto="IPI incluso", confirmada=True)]
    wb = _abrir(tmp_path, [r])
    for ws in wb.worksheets:
        topo = ws["A1"]
        assert topo.font.b and topo.font.name == "Arial" and topo.font.color.rgb.endswith("FFFFFF")
        assert topo.fill.start_color.rgb.endswith("000000")
        assert ws["A2"].font.name == "Arial" and ws["A2"].alignment.vertical == "top"
        assert ws.sheet_view.showGridLines is False
        assert ws.page_setup.orientation == "landscape"
        assert ws.page_setup.fitToWidth == 1 and ws.page_setup.fitToHeight == 0
        assert ws.sheet_properties.pageSetUpPr.fitToPage
        assert ws.print_title_rows == "$1:$1"
    for aba, coluna in [("Preços", "Motivo"), ("Preços", "Observação"), ("Condições", "Condição"),
                        ("Resumo", "Alertas"), ("Legenda", "Significado")]:
        ws = wb[aba]
        j = [c.value for c in ws[1]].index(coluna) + 1
        assert ws.cell(row=2, column=j).alignment.wrap_text, (aba, coluna)
    assert not wb["Preços"].cell(row=2, column=COLUNAS_PRECOS.index("Produto") + 1).alignment.wrap_text


def test_mudancas_mostram_o_status_da_linha(tmp_path):
    r = _resultado()
    r.mudancas[0].status = "CONFERIR"
    ws = _abrir(tmp_path, [r])["Mudanças"]
    assert [c.value for c in ws[1]][:2] == ["Classificação", "Status"]
    assert ws["B2"].value == "CONFERIR"


def test_mudancas_sem_iguais(tmp_path):
    ws = _abrir(tmp_path, [_resultado()])["Mudanças"]
    assert ws.max_row == 2
    assert ws["A2"].value == "novo"


def test_resumo(tmp_path):
    linha = [c.value for c in _abrir(tmp_path, [_resultado()])["Resumo"][2]]
    assert linha[3:6] == [2, 1, 1]   # Linhas, Para conferir, Para conferir (prioridade alta)
    assert linha[8:10] == [1, 1]   # Novos, Iguais


def test_recusado_aparece_no_resumo_e_planilha_vazia_nao_quebra(tmp_path):
    r = ResultadoArquivo(arquivo="x.pdf", sha256="s", caminho="recusado", recusa="não é um PDF",
                         processado_em=datetime(2026, 12, 22, 10, 0))
    wb = _abrir(tmp_path, [r])
    assert "recusado: não é um PDF" in _linha_resumo(wb["Resumo"], 2)["Alertas"]
    assert wb["Preços"].max_row == 1


def test_exportar_base(tmp_path):
    caminho = tmp_path / "base.xlsx"
    escrever_base(caminho, [_linha()])
    assert load_workbook(caminho).sheetnames == ["Preços", "Legenda"]


def test_caractere_de_controle_e_removido(tmp_path):
    ws = _abrir(tmp_path, [ResultadoArquivo(arquivo="a.pdf", sha256="s", caminho="ia-texto",
                                            linhas=[_linha("Cola\x01PVA")],
                                            processado_em=datetime(2026, 12, 22, 10, 0))])["Preços"]
    assert ws["D2"].value == "ColaPVA"


def test_arquivo_repetido_nao_repete_as_mudancas(tmp_path):
    repetido = _resultado().model_copy(update={"repetido": True})
    ws = _abrir(tmp_path, [_resultado(), repetido])["Mudanças"]
    assert ws.max_row == 2


def _linha_resumo(ws, linha=3):
    return dict(zip([c.value for c in ws[1]], [c.value for c in ws[linha]]))


def test_arquivo_repetido_nao_poe_linhas_e_zera_o_resumo(tmp_path):
    repetido = _resultado().model_copy(update={"repetido": True, "arquivo": "b.pdf", "original": "a.pdf",
                                               "tokens_entrada": 0, "tokens_saida": 0, "custo_usd": Decimal("0")})
    wb = _abrir(tmp_path, [_resultado(), repetido])
    assert wb["Preços"].max_row == 3  # cabeçalho + as 2 linhas do original
    resumo = _linha_resumo(wb["Resumo"])
    assert resumo["Caminho"] == "repetido"
    assert resumo["Linhas"] == resumo["Para conferir"] == resumo["Novos"] == resumo["Custo estimado (US$)"] == 0
    assert resumo["Alertas"] == "mesmo conteúdo de 'a.pdf', processado em 22/12/2026 10:00; nada a aprovar"


def test_mesmo_arquivo_repetido_diz_se_ja_foi_aprovado(tmp_path):
    pendente = _resultado().model_copy(update={"repetido": True})
    aprovado = pendente.model_copy(update={"aprovado_em": datetime(2026, 12, 22, 11, 0)})
    ws = _abrir(tmp_path, [pendente, aprovado])["Resumo"]
    assert _linha_resumo(ws, 2)["Alertas"] == ("já processado em 22/12/2026 10:00; "
                                              "as linhas estão na planilha daquele processamento")
    assert _linha_resumo(ws, 3)["Alertas"] == "já processado em 22/12/2026 10:00 e aprovado; nada a aprovar"


def test_linhas_numeradas_por_arquivo(tmp_path):
    outro = _resultado()
    outro.arquivo = "b.pdf"
    for linha in outro.linhas:
        linha.arquivo = "b.pdf"
    ws = _abrir(tmp_path, [_resultado(), outro])["Preços"]
    assert COLUNAS_PRECOS[0] == "Nº"
    assert [ws.cell(row=i, column=1).value for i in range(2, 6)] == [1, 2, 1, 2]


def _revisar(tmp_path, edicoes):
    """Imita a pessoa: muda células da aba Preços e salva."""
    caminho = tmp_path / "saida" / "p.xlsx"
    escrever_planilha(caminho, [_resultado()])
    wb = load_workbook(caminho)
    ws = wb["Preços"]
    colunas = {c.value: c.column for c in ws[1]}
    for linha, coluna, valor in edicoes:
        ws.cell(row=linha, column=colunas[coluna]).value = valor
    wb.save(caminho)
    return caminho


def test_ler_revisao_traz_as_linhas_ok_com_o_preco_da_pessoa(tmp_path):
    caminho = _revisar(tmp_path, [(3, "Status", "OK"), (3, "Preço", 35)])
    assert ler_revisao(caminho) == {"a.pdf": {1: (Decimal("189.9"), "BRL"), 2: (Decimal("35"), "BRL")}}


def test_ler_revisao_ignora_preco_invalido_e_status_conferir(tmp_path):
    caminho = _revisar(tmp_path, [(2, "Status", "CONFERIR"), (3, "Status", " ok "), (3, "Preço", "1.490,00")])
    assert ler_revisao(caminho) == {"a.pdf": {2: (Decimal("1490.00"), "BRL")}}
    for invalido in (0, "abc", None, -5):
        caminho = _revisar(tmp_path, [(3, "Status", "OK"), (3, "Preço", invalido)])
        assert ler_revisao(caminho) == {"a.pdf": {1: (Decimal("189.9"), "BRL")}}


def test_repetido_mostra_o_custo_da_leitura_que_o_descobriu(tmp_path):
    repetido = _resultado().model_copy(update={"repetido": True, "arquivo": "b.pdf", "original": "a.pdf"})
    resumo = _linha_resumo(_abrir(tmp_path, [_resultado(), repetido])["Resumo"])
    assert resumo["Linhas"] == 0 and float(resumo["Custo estimado (US$)"]) == 0.004


def test_prioridade_e_moeda_nas_abas(tmp_path):
    r = _resultado()
    r.linhas.append(_linha("Lixa", "CONFERIR", ["preço não confirmado na mesma linha do item na página 1"]))
    r.mudancas[0].moeda = "EUR"
    wb = _abrir(tmp_path, [r])
    precos = [dict(zip([c.value for c in wb["Preços"][1]], [c.value for c in linha])) for linha in wb["Preços"].iter_rows(min_row=2)]
    assert [p["Prioridade"] for p in precos] == [None, "alta", "baixa"]
    assert _linha_resumo(wb["Mudanças"], 2)["Moeda"] == "EUR"


def test_ler_revisao_traz_a_moeda_da_pessoa(tmp_path):
    caminho = _revisar(tmp_path, [(2, "Moeda", " eur "), (3, "Status", "OK"), (3, "Preço", 35), (3, "Moeda", "R$")])
    assert ler_revisao(caminho) == {"a.pdf": {1: (Decimal("189.9"), "EUR"), 2: (Decimal("35"), None)}}


def test_primeira_tabela_do_fornecedor_sai_sem_a_aba_mudancas(tmp_path):
    r = _resultado()
    r.mudancas = [m for m in r.mudancas if m.classificacao == "novo"]  # nada na base para comparar
    wb = _abrir(tmp_path, [r])
    assert wb.sheetnames == ["Preços", "Condições", "Resumo", "Legenda"]
    itens = [v[0] for v in wb["Legenda"].iter_rows(min_row=2, values_only=True)]
    assert "alterado" not in itens and "Aba Mudanças" not in itens and "Caminho mapa" not in itens
    assert {"Status CONFERIR", "Prioridade alta", "Vigência início e fim", "Aprovar uma linha", "Versão"} <= set(itens)


def test_com_o_que_comparar_a_aba_mudancas_e_a_legenda_dela_aparecem(tmp_path):
    wb = _abrir(tmp_path, [_resultado()])  # um item igual ao da base
    itens = [v[0] for v in wb["Legenda"].iter_rows(min_row=2, values_only=True)]
    assert "Mudanças" in wb.sheetnames and {"Aba Mudanças", "novo", "alterado", "sumiu"} <= set(itens)

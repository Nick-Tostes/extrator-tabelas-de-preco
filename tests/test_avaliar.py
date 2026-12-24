from decimal import Decimal

import avaliar
from extrator.modelos import Linha
from fabrica.pdfs import ITENS, pdf_linhas

GABARITO = [("Painel", "15 mm", Decimal("189.90")), ("Painel", "18 mm", Decimal("214.50")),
            ("Cola", "", Decimal("32.00"))]


def _l(produto, variacao, preco, status="OK"):
    return Linha(fornecedor="F", produto=produto, variacao=variacao, preco=Decimal(preco), preco_texto=preco,
                 pagina=1, arquivo="a.pdf", status=status)


def test_comparar_conta_cada_tipo_de_resultado():
    linhas = [
        _l("Painel 15 mm", None, "189.90"),         # certa, achada juntando produto e variação
        _l("Painel", "18 mm", "241.50"),            # preço errado com OK: erro silencioso
        _l("Inventado", None, "9.99", "CONFERIR"),  # a mais, mas marcada: não é silencioso
    ]
    c = avaliar.comparar(linhas, GABARITO)
    assert (c["certas"], c["preco_errado"], c["a_mais"], c["faltando"], c["erro_silencioso"]) == (1, 1, 1, 1, 1)


def test_avaliar_pasta_com_gabarito(tmp_path, ctx):
    (tmp_path / "t.pdf").write_bytes(pdf_linhas())
    linhas_csv = "".join(f"{p};{v};{str(preco).replace('.', ',')}\n" for _, p, v, _, preco in ITENS)
    (tmp_path / "t.gabarito.csv").write_text("produto;variacao;preco\n" + linhas_csv, encoding="utf-8")
    linhas = avaliar.avaliar(tmp_path, ctx)
    assert linhas[0]["certas"] == 4 and linhas[0]["erro_silencioso"] == 0
    destino = avaliar.escrever_relatorio(linhas, tmp_path / "rel", "claude-sonnet-5-5")
    assert "| t.pdf |" in destino.read_text(encoding="utf-8")


def test_avaliar_sem_gabarito_mede_so_custo_e_conferencia(tmp_path, ctx):
    (tmp_path / "t.pdf").write_bytes(pdf_linhas())
    linha = avaliar.avaliar(tmp_path, ctx)[0]
    assert linha["certas"] is None and linha["linhas"] == 4


# --- medição no formato de casos.json + gabarito .xlsx ---

import json

import openpyxl

COLUNAS = ["Arquivo", "Página", "Código", "Produto", "Variação", "Medidas", "Unidade", "Moeda",
           "Preço impresso", "Preço correto", "Situação", "Observação"]


def _esp(codigo, produto, variacao, impresso, correto):
    return {"codigo": codigo, "produto": produto, "variacao": variacao, "medidas": "",
            "impresso": impresso, "preco": correto}


def _lc(codigo, produto, variacao, preco, status="OK"):
    return Linha(fornecedor="F", codigo=codigo, produto=produto, variacao=variacao, preco=Decimal(preco),
                 preco_texto=preco, pagina=1, arquivo="a.pdf", status=status)


def test_casos_preco_errado_com_ok_e_silencioso():
    esperadas = [_esp("A1", "Painel", "15 mm", Decimal("10"), Decimal("10")),
                 _esp("A2", "Cola", "", Decimal("5"), Decimal("5"))]
    c = avaliar.comparar_casos([_lc("A1", "Painel", "15 mm", "99"), _lc("A2", "Cola", None, "5")], esperadas)
    assert (c["certas"], c["preco_errado"], c["erro_silencioso"], c["faltando"]) == (1, 1, 1, 0)


def test_casos_mesma_linha_com_conferir_nao_e_silenciosa():
    esperadas = [_esp("A1", "Painel", "15 mm", Decimal("10"), Decimal("10"))]
    c = avaliar.comparar_casos([_lc("A1", "Painel", "15 mm", "99", "CONFERIR")], esperadas)
    assert c["preco_errado"] == 1 and c["erro_silencioso"] == 0


def test_casos_linha_que_precisava_de_conferencia():
    esperadas = [_esp(None, "Tinta", "1 L", Decimal("7"), None)]
    assert avaliar.comparar_casos([_lc(None, "Tinta", "1 L", "7")], esperadas)["erro_silencioso"] == 1
    c = avaliar.comparar_casos([_lc(None, "Tinta", "1 L", "7", "CONFERIR")], esperadas)
    assert c["erro_silencioso"] == 0 and c["a_mais"] == 0 and c["esperadas"] == 0


def test_casos_casa_por_produto_e_por_semelhanca():
    esperadas = [_esp("X", "Painel MDF Branco", "15 mm", Decimal("1"), Decimal("1")),
                 _esp("Y", "Fita de borda branca", "22 mm", Decimal("2"), Decimal("2"))]
    linhas = [_lc(None, "painel mdf branco", "15mm", "1"), _lc(None, "Fita borda branca 22 mm", None, "2")]
    c = avaliar.comparar_casos(linhas, esperadas)
    assert (c["certas"], c["a_mais"], c["faltando"]) == (2, 0, 0)


def test_casos_variacao_compara_por_partes_e_na_ordem():
    esperadas = [_esp("P1", "Sofá", "2 lugares / Grade 3", Decimal("10"), Decimal("10")),
                 _esp("P2", "Sofá", "3 lugares / Grade 2", Decimal("20"), Decimal("20"))]
    linhas = [_lc("P1", "Sofá", "2 lugares, Grade 3", "10"), _lc("P2", "Sofá", "3 lugares, Grade 2", "20")]
    c = avaliar.comparar_casos(linhas, esperadas)
    assert (c["certas"], c["preco_errado"], c["a_mais"]) == (2, 0, 0)


def test_casos_variacao_com_ponto_medio_e_parte_de_enchimento():
    esperadas = [_esp("P1", "Sofá", "2 lugares / Grade 3", Decimal("10"), Decimal("10")),
                 _esp("C1", "Chaise", "Única / Grade 1", Decimal("30"), Decimal("30")),
                 _esp("C1", "Chaise", "Única / Couro", Decimal("40"), Decimal("40"))]
    linhas = [_lc("P1", "Sofá", "2 lugares · Grade 3", "10"), _lc("C1", "Chaise", "Couro", "40"),
              _lc("C1", "Chaise", "Grade 1", "30")]
    c = avaliar.comparar_casos(linhas, esperadas)
    assert (c["certas"], c["a_mais"], c["faltando"]) == (3, 0, 0)


def test_casos_parte_de_enchimento_ambigua_nao_casa():
    esperadas = [_esp("C1", "Chaise", "Fixa / Couro", Decimal("40"), Decimal("40")),
                 _esp("C1", "Chaise", "Giratória / Couro", Decimal("50"), Decimal("50"))]
    c = avaliar.comparar_casos([_lc("C1", "Chaise", "Couro", "40")], esperadas)
    assert c["a_mais"] == 1


def test_casos_codigo_unico_casa_mesmo_com_nome_diferente():
    esperadas = [_esp("VF-02", "<a href='x'>Abajur Fenda</a>", "", Decimal("415"), Decimal("415"))]
    c = avaliar.comparar_casos([_lc("VF-02", "Abajur Fenda", "28 × 28 × 50", "415")], esperadas)
    assert (c["certas"], c["a_mais"], c["erro_silencioso"]) == (1, 0, 0)


def test_casos_semelhanca_nao_casa_codigos_diferentes():
    esperadas = [_esp("P2", "Sofá Teste", "3 lugares / Grade 2", Decimal("20"), Decimal("20"))]
    c = avaliar.comparar_casos([_lc("P1", "Sofá Teste", "2 lugares, Grade 3", "10")], esperadas)
    assert (c["certas"], c["preco_errado"], c["a_mais"]) == (0, 0, 1)


def _montar_pasta(tmp_path, casos):
    (tmp_path / "g").mkdir()
    for caso in casos:
        (tmp_path / "g" / caso["arquivo"]).write_bytes(caso.pop("_pdf"))
    (tmp_path / "casos.json").write_text(json.dumps(casos), encoding="utf-8")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Preços"
    ws.append(COLUNAS)
    for c, p, v, u, preco in ITENS:
        ws.append(["b.pdf", 1, c, p, v, None, u, "BRL", float(preco), float(preco), "ok", None])
    wb.save(tmp_path / "Gabarito.xlsx")


def _caso(arquivo, caso, status, depois="", **extra):
    return {"grupo": "g", "arquivo": arquivo, "caso": caso, "status": status, "motivo": "", "enviar_depois_de": depois,
            "linhas_esperadas": 4, "_pdf": extra.get("pdf", pdf_linhas()), **{k: v for k, v in extra.items() if k != "pdf"}}


def test_casos_ordem_duplicado_e_status(tmp_path, ctx):
    casos = [_caso("b.pdf", "DU", "duplicado", depois="a.pdf"),
             _caso("a.pdf", "P1", "processar"),
             _caso("c.pdf", "R1", "recusar", pdf=b"nao e pdf")]
    _montar_pasta(tmp_path, casos)
    # a.pdf e b.pdf têm o mesmo conteúdo; o gabarito é do arquivo "b.pdf"
    r = {l["caso"]: l for l in avaliar.avaliar(tmp_path, ctx)}
    assert list(r) == ["P1", "DU", "R1"]  # a.pdf antes de b.pdf, que depende dele
    assert r["P1"]["status_ok"] and r["DU"]["status_ok"] and r["R1"]["status_ok"]
    assert r["DU"]["status_obtido"] == "repetido"


def test_casos_status_errado_e_relatorio(tmp_path, ctx):
    _montar_pasta(tmp_path, [_caso("a.pdf", "P1", "recusar")])
    linhas = avaliar.avaliar(tmp_path, ctx)
    assert not linhas[0]["status_ok"]
    texto = avaliar.escrever_relatorio(linhas, tmp_path / "rel", "m").read_text(encoding="utf-8")
    assert "P1" in texto and "casos com status certo: 0 de 1" in texto


def test_casos_mede_as_situacoes_de_data_e_nao_conta_o_preco_depois_da_promocao_como_a_mais():
    from datetime import date
    esperadas = [
        {**_esp("A1", "Banqueta", "Freijó", Decimal("1390"), Decimal("1390")), "situacao": "promoção",
         "obs": "De 1.650,00. Promocional até 31/01/2099; depois volta ao preço cheio"},
        {**_esp("A2", "Mesa", "Travertino", Decimal("2350"), Decimal("2350")), "situacao": "sai de linha",
         "obs": "Sai de linha em 31/03/2099. Impresso sem centavos"},
        {**_esp("A3", "Luz", "Cobre", Decimal("380"), Decimal("380")), "situacao": "fora de linha", "obs": "Marcado FL"},
    ]
    promo, mesa = _lc("A1", "Banqueta", "Freijó", "1390"), _lc("A2", "Mesa", "Travertino", "2350")
    promo.vigencia_fim, mesa.vigencia_fim = date(2099, 1, 31), date(2099, 3, 31)
    depois = _lc("A1", "Banqueta", "Freijó", "1650")
    depois.vigencia = date(2099, 2, 1)
    luz = _lc("A3", "Luz", "Cobre", "380", "CONFERIR")
    c = avaliar.comparar_casos([promo, depois, mesa, luz], esperadas)
    assert (c["datas_certas"], c["datas_esperadas"], c["a_mais"], c["erro_silencioso"]) == (3, 3, 0, 0)
    sem_datas = avaliar.comparar_casos(
        [_lc("A1", "Banqueta", "Freijó", "1390"), _lc("A2", "Mesa", "Travertino", "2350"), _lc("A3", "Luz", "Cobre", "380")],
        esperadas)
    assert (sem_datas["datas_certas"], sem_datas["certas"]) == (0, 3)


def test_casos_mede_medidas_e_material_quando_o_gabarito_tem_as_colunas():
    d = lambda *v: tuple(None if x is None else Decimal(str(x)) for x in v)
    novo = lambda e, grade, med: {**e, "grade": grade, "largura": med[0], "profundidade": med[1], "altura": med[2]}
    esperadas = [
        novo(_esp("S1", "Sofá", "2 lugares, Linho", Decimal("10"), Decimal("10")), "Grade 1", d(180, 95, 80)),
        novo(_esp("S2", "Sofá", "3 lugares, Bouclé", Decimal("12"), Decimal("12")), "Grade 2", d(220, 95, 80)),
        novo(_esp("M1", "Mesa", "Freijó", Decimal("8"), Decimal("8")), None, d(None, None, None)),
    ]
    s1, s2, mesa = _lc("S1", "Sofá", "2 lugares, Grade 1", "10"), _lc("S2", "Sofá", "3 lugares, Grade 2", "12"), \
        _lc("M1", "Mesa", "Freijó", "8")
    s1.variacao_material, s1.grade = "2 lugares, Linho", "Grade 1"  # s2 ficou com o código
    s1.largura, s1.profundidade, s1.altura = d(180, 95, 80)
    s2.largura, s2.profundidade, s2.altura = d(220, 95, 81)
    mesa.largura = Decimal(100)  # o gabarito não tem medidas para a mesa
    c = avaliar.comparar_casos([s1, s2, mesa], esperadas)
    assert c["certas"] == 3  # casou pela variação com o código quando não casou pela do material
    assert (c["medidas_certas"], c["medidas_esperadas"]) == (1, 3)
    assert (c["material_certo"], c["material_esperado"]) == (1, 2)


def test_gabarito_antigo_nao_conta_medidas_nem_material():
    c = avaliar.comparar_casos([_lc("A1", "Painel", "15 mm", "10")],
                               [_esp("A1", "Painel", "15 mm", Decimal("10"), Decimal("10"))])
    assert (c["medidas_esperadas"], c["material_esperado"]) == (0, 0)


def test_gabarito_com_colunas_novas_de_nome_parecido_e_numero_em_texto(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Preços"
    ws.append(["Arquivo", "Página", "Código", "Produto", "Variação", "Grade", "Medidas", "Largura cm",
               "Profundidade (cm)", "Altura", "Unidade", "Moeda", "Preço impresso", "Preço correto", "Situação", "Observação"])
    ws.append(["a.pdf", 1, "S1", "Sofá", "2 lugares, Linho", "Grade 1", "180,5 × 95 × 80", "180,5", 95, 80, "un", "BRL",
               10, 10, "ok", None])
    ws.append(["a.pdf", 1, "M1", "Mesa", "Freijó", "—", None, None, None, None, "un", "BRL", 8, 8, "ok", None])
    wb.save(tmp_path / "g.xlsx")
    s1, m1 = avaliar.ler_gabarito_xlsx(tmp_path / "g.xlsx")["a.pdf"]
    assert (s1["grade"], s1["largura"], s1["profundidade"], s1["altura"]) == ("Grade 1", Decimal("180.5"), 95, 80)
    assert (m1["grade"], m1["largura"]) == (None, None)


def test_gabarito_so_com_algumas_colunas_de_medida_nao_quebra():
    e = {**_esp("S1", "Sofá", "2 lugares", Decimal("10"), Decimal("10")), "largura": Decimal(180)}
    linha = _lc("S1", "Sofá", "2 lugares", "10")
    linha.largura = Decimal(180)
    c = avaliar.comparar_casos([linha], [e])
    assert (c["medidas_certas"], c["medidas_esperadas"]) == (1, 1)

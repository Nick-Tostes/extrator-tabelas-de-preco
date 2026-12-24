from datetime import date
from decimal import Decimal

import pytest

from extrator import normalizar as n
from extrator.modelos import Pagina


def test_texto_tira_acento_caixa_e_espacos():
    assert n.texto("  Painel  MDF   Branco ") == "painel mdf branco"
    assert n.texto("Variação") == "variacao"


def test_texto_junta_numero_e_unidade():
    assert n.texto("Chapa 15 mm") == n.texto("chapa 15mm") == "chapa 15mm"


def test_texto_vazio():
    assert n.texto(None) == ""


def test_fornecedor_por_cnpj():
    assert n.fornecedor("Qualquer nome", "12.345.678/0001-95") == "12345678000195"


def test_fornecedor_sem_sufixo_societario():
    assert n.fornecedor("Madeiras Silva Ltda.") == n.fornecedor("MADEIRAS SILVA") == "madeiras silva"
    assert n.fornecedor("Tintas Cor S.A.") == "tintas cor"


def test_chave_por_codigo_e_por_produto():
    assert n.chave("f", "MS-1", "Qualquer", None) == "f|c|ms-1|"
    assert n.chave("f", "MS-1", "Qualquer", "18 mm") == "f|c|ms-1|18mm"
    assert n.chave("f", None, "Painel", "15 mm") == n.chave("f", "", "painel", "15mm")


def test_chave_ignora_o_separador_e_a_ordem_das_partes_da_variacao():
    formas = ["2 lugares, Grade 1", "2 lugares · Grade 1", "2 lugares / Grade 1", "Grade 1 | 2 lugares",
              "2 lugares - Grade 1", "2 lugares – Grade 1"]
    assert len({n.chave("f", "A1", "Sofá", v) for v in formas}) == 1
    assert n.chave("f", "A1", "Espuma", "D-33") != n.chave("f", "A1", "Espuma", "D 33")
    assert n.chave("f", "A1", "Sofá", "2 lugares, Grade 1") != n.chave("f", "A1", "Sofá", "2 lugares, Grade 2")


@pytest.mark.parametrize(
    "bruto,formato,esperado",
    [
        ("R$ 1.234,56", "br", "1234.56"),
        ("189,90", "br", "189.90"),
        ("1.234", "br", "1234"),
        ("1,234.56", "us", "1234.56"),
        ("12.5", "us", "12.5"),
        ("R$189,90/m²", "br", "189.90"),
    ],
)
def test_converter_preco(bruto, formato, esperado):
    assert n.converter_preco(bruto, formato) == Decimal(esperado)


@pytest.mark.parametrize("bruto", [None, "", "sob consulta", "0,00"])
def test_converter_preco_invalido(bruto):
    assert n.converter_preco(bruto) is None


def test_numeros_e_parece_preco():
    achados = n.numeros("Painel 15 mm  R$ 189,90  cx 10", "br")
    assert [t for t, _ in achados] == ["15", "189,90", "10"]
    assert n.parece_preco("189,90", "br")
    assert not n.parece_preco("15", "br")
    assert not n.parece_preco("1.234", "br")


def test_detectar_formato():
    assert n.detectar_formato(["R$ 1.234,56 e 99,90"]) == "br"
    assert n.detectar_formato(["$1,234.56 and 99.90"]) == "us"


def test_detectar_formato_ignora_medidas():
    assert n.detectar_formato(["Chapa MDF 2.75 x 1.85 m  1.20 m  R$ 189,90"]) == "br"
    assert n.detectar_formato(["Chapa 2.75 x 1.85 e 3.10 x 2.20"]) == "br"


def test_separador_suspeito():
    assert n.separador_suspeito("R$ 189.90", "br")
    assert n.separador_suspeito("12.5", "br")
    assert not n.separador_suspeito("1.234", "br")
    assert not n.separador_suspeito("R$ 1.234,56", "br")
    assert n.separador_suspeito("$189,90", "us")
    assert not n.separador_suspeito("$1,234.56", "us")


def test_converter_data():
    assert n.converter_periodo("01/12/2026") == date(2026, 12, 1)
    assert n.converter_periodo("31/02/2026") is None
    assert n.converter_periodo(None) is None


def test_encontrar_vigencia():
    assert n.encontrar_vigencia("Tabela válida a partir de 01/12/2026") == date(2026, 12, 1)
    assert n.encontrar_vigencia("Emitido em 01/12/2026") is None


def test_vigencia_separa_inicio_de_fim():
    assert n.encontrar_vigencia("Vigente desde 05/01/2027") == date(2027, 1, 5)
    assert n.encontrar_vigencia("Tabela válida até 31/12/2025") is None
    assert n.encontrar_validade("Tabela válida até 31/12/2025") == date(2025, 12, 31)
    assert n.encontrar_validade("Validade: 28/02/2027") == date(2027, 2, 28)
    assert n.encontrar_validade("Vence em 10/03/2027") == date(2027, 3, 10)
    assert n.encontrar_validade("Tabela válida a partir de 01/12/2026") is None


def test_data_confirmada_so_se_estiver_no_texto():
    assert n.data_confirmada("31/12/2099", "válida a partir de 01/12/2026") is None
    assert n.data_confirmada("a partir de 01/12/2026", "válida a partir de 01/12/2026") == date(2026, 12, 1)
    assert n.data_confirmada(None, "01/12/2026") is None


def test_cnpj_confirmado_so_se_estiver_no_texto():
    paginas = [Pagina(numero=1, texto="Madeiras Silva CNPJ 12.345.678/0001-95")]
    assert n.cnpj_confirmado("12.345.678/0001-95", paginas) == "12345678000195"
    assert n.cnpj_confirmado("11.222.333/0001-81", paginas) is None
    assert n.cnpj_confirmado("12.345", paginas) is None
    assert n.cnpj_confirmado(None, paginas) is None


def test_cnpj_com_digito_verificador_errado_nao_vale():
    paginas = [Pagina(numero=1, texto="Fornecedor A CNPJ 00.000.000/0001-00 · Fornecedor B 12.345.678/0001-90")]
    assert n.cnpj_confirmado("00.000.000/0001-00", paginas) is None
    assert n.cnpj_confirmado("12.345.678/0001-90", paginas) is None
    assert n.cnpj_confirmado("11.222.333/0001-81", [Pagina(numero=1, texto="CNPJ 11.222.333/0001-81")]) == "11222333000181"


def test_periodo_mes_e_semestre():
    assert n.converter_periodo("Janeiro/2027") == date(2027, 1, 1)
    assert n.converter_periodo("março de 2027") == date(2027, 3, 1)
    assert n.converter_periodo("FEV/2027") == date(2027, 2, 1)
    assert n.converter_periodo("1º semestre de 2027") == date(2027, 1, 1)
    assert n.converter_periodo("2o semestre 2027") == date(2027, 7, 1)
    assert n.converter_periodo("fevereiro/2027", fim=True) == date(2027, 2, 28)
    assert n.converter_periodo("1º semestre de 2027", fim=True) == date(2027, 6, 30)
    assert n.converter_periodo("2º semestre de 2027", fim=True) == date(2027, 12, 31)
    assert n.converter_periodo("05/01/2027") == date(2027, 1, 5)
    assert n.converter_periodo("Mármore 2027") is None
    assert n.converter_periodo(None) is None


def test_vigencia_por_periodo_no_rotulo_ou_no_topo():
    assert n.encontrar_vigencia("Vigência: janeiro/2027") == date(2027, 1, 1)
    assert n.encontrar_vigencia("TAPETES\nLista de preços\n1º semestre de 2027\nItem 1.260") == date(2027, 1, 1)
    assert n.encontrar_vigencia("TABELA DE PREÇOS - JANEIRO/2027") == date(2027, 1, 1)
    assert n.encontrar_vigencia("Tabela válida até junho/2027") is None
    longe = "\n".join(f"linha {i}" for i in range(12)) + "\nlançamentos de março/2027"
    assert n.encontrar_vigencia(longe) is None
    assert n.encontrar_validade("Tabela válida até junho/2027") == date(2027, 6, 30)


def test_periodo_confirmado_pelo_valor_no_texto():
    assert n.data_confirmada("Janeiro/2027", "Tabela de janeiro de 2027") == date(2027, 1, 1)
    assert n.data_confirmada("1º semestre de 2027", "lista do 1o semestre de 2027") == date(2027, 1, 1)
    assert n.data_confirmada("fevereiro/2027", "Tabela de janeiro de 2027") is None
    assert n.data_confirmada("junho/2027", "válida até junho/2027", fim=True) == date(2027, 6, 30)


def test_formato_sem_centavos_vale_o_milhar_do_documento():
    assert n.detectar_formato(["Jequitibá $3,370 $3,830 $4,550 $740"]) == "us"
    assert n.detectar_formato(["Areal 1.260 2.100 2.520 483"]) == "br"
    assert n.detectar_formato(["R$ 1.234,56 e 3,370"]) == "br"  # centavos pesam mais que milhar
    assert n.converter_preco("$3,370", n.detectar_formato(["$3,370 $4,550"])) == Decimal("3370")


def test_tres_casas_depois_do_separador_decimal_e_suspeito():
    assert n.separador_suspeito("$3,370", "br")
    assert n.separador_suspeito("1.260", "us")
    assert not n.separador_suspeito("3,37", "br")
    assert not n.separador_suspeito("1.260", "br")
    assert not n.separador_suspeito("3,370.00", "us")


def test_datas_em_outros_formatos():
    assert n.converter_periodo("2026.11.08") == date(2026, 11, 8)
    assert n.converter_periodo("2026-11-08") == date(2026, 11, 8)
    assert n.converter_periodo("Jan 15, 2027") == date(2027, 1, 15)
    assert n.converter_periodo("15 de janeiro de 2027") == date(2027, 1, 15)
    assert n.converter_periodo("July, 2026") == date(2026, 7, 1)
    assert n.converter_periodo("fev 2027") == date(2027, 2, 1)
    assert n.converter_periodo("01/2027") == date(2027, 1, 1)
    assert n.converter_periodo("jan/fev 2027") == date(2027, 1, 1)
    assert n.converter_periodo("jan/fev 2027", fim=True) == date(2027, 2, 28)
    assert n.converter_periodo("2026.13.08") is None


def test_vigencia_com_rotulos_e_formatos_novos():
    assert n.encontrar_vigencia("TP_JAR | Em vigor a partir de 2026.11.08 | Preços sujeitos a IVA") == date(2026, 11, 8)
    assert n.encontrar_vigencia("Prices as of July, 2026") == date(2026, 7, 1)
    assert n.encontrar_vigencia("Sonhaluz      Tabela lojista Sudeste\n   jan/fev 2027") == date(2027, 1, 1)
    assert n.encontrar_vigencia("PEDRAS MONTE\nTabela 01/2027, válida até 28/02/2027.") == date(2027, 1, 1)
    assert n.encontrar_validade("Tabela 01/2027, válida até 28/02/2027.") == date(2027, 2, 28)


def test_data_da_ia_se_confirma_pelo_valor():
    texto = "Issued / Emissão Valid / Validade\nDec 15, 2026   Jan 15, 2027 – Jul 14, 2027"
    assert n.data_confirmada("Jan 15, 2027", texto) == date(2027, 1, 15)
    assert n.data_confirmada("15/01/2027", texto) == date(2027, 1, 15)
    assert n.data_confirmada("Jul 14, 2027", texto, fim=True) == date(2027, 7, 14)
    assert n.data_confirmada("16/01/2027", texto) is None
    assert n.data_confirmada("2026.11.08", "Em vigor a partir de 2026.11.08") == date(2026, 11, 8)


def test_detectar_moeda_pelo_sinal_ou_pelo_nome():
    assert n.detectar_moeda(["Preço € 62,45", "€ 70,00"]) == "EUR"
    assert n.detectar_moeda(["Price $3,370"]) == "USD"
    assert n.detectar_moeda(["US$ 1.180,00 e USD 2.000,00"]) == "USD"
    assert n.detectar_moeda(["R$ 189,90 e R$ 10,00; frete US$ 5"]) == "BRL"
    assert n.detectar_moeda(["Valores em euros, sem IVA"]) == "EUR"
    assert n.detectar_moeda(["Preço 189,90"]) is None


def test_chave_padroniza_a_medida():
    formas = ["210 × 90 × 80", "210 x 90 x 80 cm", "210x90x80", "210 * 90 * 80 cm", "210 cm x 90 cm x 80 cm"]
    assert {n.chave("f", "LS-01", "Sofá", v) for v in formas} == {"f|c|ls-01|210x90x80"}
    assert n.chave("f", "A", "Painel", "15 mm") != n.chave("f", "A", "Painel", "18 mm")
    assert n.chave("f", "A", "Painel", "15 mm") == "f|c|a|15mm"  # medida de um número só fica como está


def test_ano_com_dois_digitos():
    assert n.converter_periodo("15.02.27") == date(2027, 2, 15)
    assert n.converter_periodo("15/02/27") == date(2027, 2, 15)
    assert n.converter_periodo("15.02.2027") == date(2027, 2, 15)
    assert n.encontrar_vigencia("Tabela para revenda – vigência a partir de 15.02.27") == date(2027, 2, 15)
    assert n.data_confirmada("15/02/2027", "vigência a partir de 15.02.27") == date(2027, 2, 15)


def test_em_reais_virgula_e_sempre_decimal():
    tabela = ["Preço (R$)", "PA-01 Parafuso cento 12,400", "PA-04 Dobradiça un 1,250", "PA-05 un 2,375"]
    assert n.detectar_formato(tabela, "BRL") == "br"
    assert n.converter_preco("1,250", n.detectar_formato(tabela, "BRL")) == Decimal("1.250")
    assert not n.separador_suspeito("1,250", "br", "BRL")
    assert n.separador_suspeito("1,250", "br")  # sem saber a moeda continua suspeito
    assert n.detectar_formato(["R$ 1,250.00 e R$ 3,370.00"], "BRL") == "us"  # prova forte do outro formato vale
    assert n.detectar_formato(["Jequitibá $3,370 $3,830 $4,550"], "USD") == "us"


def test_numero_que_comeca_com_zero_nunca_e_milhar():
    assert n.converter_preco("0,085", "us") == Decimal("0.085")
    assert n.converter_preco("0.085", "br") == Decimal("0.085")
    assert n.detectar_formato(["0,085 0,190 0,250"]) == "br"


def test_dia_e_mes_com_um_digito():
    assert n.converter_periodo("1/3/2027") == date(2027, 3, 1)
    assert n.converter_periodo("10/3/27") == date(2027, 3, 10)
    assert n.encontrar_vigencia("Tabela 22 – vigência a partir de 1/3/2027") == date(2027, 3, 1)
    assert n.data_confirmada("10/3/27", "válida a partir de 10/03/2027") == date(2027, 3, 10)


def test_bimestre_e_trimestre():
    assert n.converter_periodo("1º bimestre/2027") == date(2027, 1, 1)
    assert n.converter_periodo("2º BIMESTRE DE 2027") == date(2027, 3, 1)
    assert n.converter_periodo("2º bimestre de 2027", fim=True) == date(2027, 4, 30)
    assert n.converter_periodo("3º trimestre 2027") == date(2027, 7, 1)
    assert n.converter_periodo("2º semestre de 2027") == date(2027, 7, 1)
    assert n.encontrar_vigencia("Importadora X\nTabela 1º bimestre/2027 – preços sem centavos") == date(2027, 1, 1)


def test_data_completa_no_topo_vale_como_vigencia():
    assert n.encontrar_vigencia("Seating: 902 October 2, 2026\nProduct Number") == date(2026, 10, 2)
    assert n.encontrar_vigencia("Tabela de preços\nválida até 31/03/2027") is None


# medidas -------------------------------------------------------------------
cm = lambda *v: tuple(None if x is None else Decimal(str(x)) for x in v)


@pytest.mark.parametrize("bruto, ordem, unidade, esperado", [
    ("180 × 95 × 80", "L × P × A", "cm", cm(180, 95, 80)),
    ("180 × 95 × 80", "largura × profundidade × altura", "centímetros", cm(180, 95, 80)),
    ("180 × 95 × 80 cm", "Medidas em cm (L × P × A)", None, cm(180, 95, 80)),
    ("1800 × 950 × 800 mm", "L × P × A", None, cm(180, 95, 80)),
    ("1,80 × 0,95 × 0,80 m", "L × P × A", None, cm(180, 95, 80)),
    ("72 × 36 × 30 in", "W × D × H", None, cm("182.88", "91.44", "76.2")),
    ("Ø 45 × 55 cm", None, None, cm(45, 45, 55)),
    ("Ø 50", None, "cm", cm(50, 50, None)),
    ("L 180 × P 95 × A 80 cm", None, None, cm(180, 95, 80)),
    ("Larg. 180 / Prof. 95 / Alt. 80", None, "cm", cm(180, 95, 80)),
    ("A 80 × L 180 × P 95 cm", "L × P × A", None, cm(180, 95, 80)),  # o rótulo vale mais que a ordem
])
def test_medidas_em_cm(bruto, ordem, unidade, esperado):
    assert n.medidas_em_cm(bruto, ordem, unidade) == esperado


@pytest.mark.parametrize("bruto, ordem, unidade", [
    ("180 × 95 × 80", None, "cm"),  # sem ordem nem rótulo: não chuta
    ("180 × 95 × 80", "L × P × A", None),  # sem unidade
    ("180 × 95", "L × P × A", "cm"),  # faltou um número
    ("180 × 95 × 80", "C × L × E", "cm"),  # ordem que não é de largura, profundidade e altura
    (None, "L × P × A", "cm"),
])
def test_medidas_sem_ordem_ou_unidade_ficam_vazias(bruto, ordem, unidade):
    assert n.medidas_em_cm(bruto, ordem, unidade) == (None, None, None)


def test_medidas_conferidas_no_texto_com_x_ou_vezes():
    assert n.medidas_no_texto("180 x 95 x 80 cm", "JAT-01 Sofá 2 lugares 180 × 95 × 80 9.870,00")
    assert not n.medidas_no_texto("180 × 96 × 80", "JAT-01 Sofá 2 lugares 180 × 95 × 80 9.870,00")


# legenda -------------------------------------------------------------------
def test_codigo_da_legenda_na_variacao():
    grades = [("Grade 1", "Linho misto e algodão"), ("Grade 2", "Bouclé e chenille"), ("Couro", "Couro natural")]
    assert n.trocar_codigos("2 lugares, Grade 1", grades) == ("2 lugares, Linho misto e algodão", ["Grade 1"])
    assert n.trocar_codigos("Freijó, tecido grade 2", grades) == ("Freijó, tecido Bouclé e chenille", ["grade 2"])
    assert n.trocar_codigos("Freijó, couro", grades) == ("Freijó, Couro natural", ["couro"])
    assert n.trocar_codigos("3 lugares, Grade 10", grades) is None  # não é a Grade 1
    assert n.trocar_codigos("Assento a 65 cm", [("A", "Algodão")]) is None  # código curto demais


def test_dois_codigos_na_mesma_variacao():
    legendas = [("AC01", "Freijó natural"), ("Grade 2", "Bouclé")]
    assert n.trocar_codigos("AC01, Grade 2", legendas) == ("Freijó natural, Bouclé", ["AC01", "Grade 2"])


@pytest.mark.parametrize("medidas, pagina", [
    ("Ø 50 cm", "Pufe redondo Ø 50 cm 1.240,00 e Mesa 180 × 90 × 76 cm"),
    ("180x95x80cm", "JAT-01 Sofá 180 × 95 × 80 cm 9.870,00"),
    ("⌀ 45 × 55", "Mesa lateral Ø 45 × 55 cm"),
    ("L 180 × P 95 × A 80", "Sofá L 180 x P 95 x A 80 cm"),
    ("220 × 95 × 80", "SF-02: 220 × 95 × 80. SF-03: 250 × 95 × 80."),
])
def test_medidas_no_texto_com_grafias_diferentes(medidas, pagina):
    assert n.medidas_no_texto(medidas, pagina)


def test_medidas_no_texto_nao_aceita_numero_diferente():
    assert not n.medidas_no_texto("Ø 55 cm", "Pufe redondo Ø 50 cm 1.240,00")
    assert not n.medidas_no_texto("180 × 95", "Sofá 180 × 95 × 80")  # "180x95" está em "180x95x80"? não vale pedaço
    assert not n.medidas_no_texto("80 × 95", "Sofá 180 × 95 × 80")


@pytest.mark.parametrize("bruto, ordem, esperado", [
    ("180 × 95 × 80 cm", "LxPxA", cm(180, 95, 80)),
    ("L=180 P=95 A=80 cm", None, cm(180, 95, 80)),
])
def test_medidas_em_cm_ordem_colada_e_rotulo_com_igual(bruto, ordem, esperado):
    assert n.medidas_em_cm(bruto, ordem) == esperado


# revisão: entradas que derrubavam o arquivo ou davam número errado em silêncio
@pytest.mark.parametrize("bruto, ordem, unidade", [
    ("1.800,5 x 950 x 800 mm", "L x P x A", None),
    ("180 x 95 x 80 cm - ref 1.2.3", "L x P x A", None),
    ("v2.0.1 180x95x80 cm", "L x P x A", None),
    ("180 × 95 × 80", "L × P × A", "in meters"),  # "in meters" é metro, não polegada
])
def test_medidas_que_nao_da_para_ler_nao_derrubam_nem_chutam(bruto, ordem, unidade):
    resultado = n.medidas_em_cm(bruto, ordem, unidade)
    assert resultado == (None, None, None) or resultado == cm(18000, 9500, 8000)


@pytest.mark.parametrize("bruto, ordem, esperado", [
    ("1,800 x 950 x 800 mm", "W x D x H", cm(180, 95, 80)),  # milhar americano em mm
    ("D 120 x A 75 cm", None, cm(120, 120, 75)),  # D em português é diâmetro
    ("W 72 x D 36 x H 30 in", None, cm("182.88", "91.44", "76.2")),  # D em inglês é profundidade
    ("∅ 50 cm", None, cm(50, 50, None)),
    ("180 × 95 × 80 cm", "Medidas (cm) L × P × A", cm(180, 95, 80)),
    ("180 × 95 × 80 cm", "L × P × A (cm)", cm(180, 95, 80)),
    ("180 × 95 × 80 cm", "Largura/Profundidade/Altura", cm(180, 95, 80)),
])
def test_medidas_rotulos_e_ordens_da_revisao(bruto, ordem, esperado):
    assert n.medidas_em_cm(bruto, ordem) == esperado


def test_ordem_e_unidade_so_valem_se_o_documento_declarar():
    doc = "Medidas em centímetros (largura × profundidade × altura). Sofá 180 × 95 × 80"
    assert n.unidade_e_ordem_no_texto("L × P × A", "cm", doc) == ("L × P × A", "cm")
    assert n.unidade_e_ordem_no_texto("L × P × A", "mm", doc) == ("L × P × A", None)
    assert n.unidade_e_ordem_no_texto("L × P × A", "cm", "Sofá Lyon 180 x 95 x 80 R$ 5.000,00") == (None, None)


def test_medidas_no_texto_revisao():
    assert not n.medidas_no_texto("80 × 95 × 80", "Sofá 180 × 95 × 80 9.870,00")
    assert not n.medidas_no_texto("180 × 95 × 8", "Sofá 180 × 95 × 80 9.870,00")
    assert n.medidas_no_texto("180 x 95 x 80", "Sofá | 180 | 95 | 80 | 9.870,00".replace("|", ""))  # colunas
    assert n.medidas_no_texto("1800 x 950 mm", "Painel 1.800 x 950 mm")


def test_unidade_das_medidas_tem_de_estar_no_documento():
    assert n.unidade_no_texto("180 × 95 × 80 cm", "Medidas em cm\n...\nSofá 180 × 95 × 80")
    assert n.unidade_no_texto("180 × 95 × 80", "Sofá 180 × 95 × 80")
    assert not n.unidade_no_texto("1800 × 950 cm", "Painel 1800 × 950 mm")


def test_codigo_que_e_palavra_comum_nao_troca_no_meio_e_troca_todas_as_vezes():
    legenda = [("Couro", "Couro bovino legítimo"), ("Grade 1", "Linho")]
    assert n.trocar_codigos("Couro sintético", legenda) is None
    assert n.trocar_codigos("Grade 1 / Grade 1", legenda) == ("Linho / Linho", ["Grade 1"])


def test_medidas_em_polegada_com_fracao():
    assert n.medidas_em_cm("29 1/2 × 32 × 31", "W × D × H", "in") == cm("74.93", "81.28", "78.74")
    assert n.medidas_em_cm("54 × 18 × 17 1/4", "W × D × H", "in")[2] == Decimal("43.82")


def test_ordem_em_colunas_sem_x_e_cabecalho_quebrado():
    colunas = "Peça                     Larg.     Prof.     Alt.                 R$\nMedidas em cm."
    assert n.unidade_e_ordem_no_texto("Larg. Prof. Alt.", "cm", colunas) == ("Larg. Prof. Alt.", "cm")
    assert n.medidas_em_cm("170 × 85 × 75", "Larg. Prof. Alt.", "cm") == cm(170, 85, 75)
    quebrado = "Medidas em cm (A × L          Preço\nCódigo Produto   Detalhe   Acab.\n× P)    (R$)"
    assert n.unidade_e_ordem_no_texto("A × L × P", "cm", quebrado) == ("A × L × P", "cm")
    assert n.medidas_em_cm("76 × 180 × 90", "A × L × P", "cm") == cm(180, 90, 76)
    # só "L × P" declarado não vale para três números
    assert n.unidade_e_ordem_no_texto("L × P × A", "cm", "Medidas em cm (L × P) da peça") == (None, "cm")

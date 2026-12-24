import pytest
from pydantic import ValidationError

from extrator.ia import LinhaIA
from extrator.mapa import Mapa, Quebra, aplicar, mesmas_linhas, reconhece
from extrator.modelos import Pagina

CAB = ["Código", "Produto", "Variação", "Unidade", "Preço"]
MAPA = Mapa(id="m1", fornecedor="Madeiras Silva", cnpj="12.345.678/0001-95", estrategia="linhas",
            cabecalho=CAB, modo="linhas", col_produto="Produto", col_preco="Preço", col_codigo="Código",
            col_variacao="Variação", col_unidade="Unidade")


def _pagina(linhas, numero=1, topo="Madeiras Silva Ltda CNPJ 12.345.678/0001-95"):
    tabela = [CAB] + linhas
    texto = topo + "\n" + "\n".join("  ".join(linha) for linha in tabela)
    return Pagina(numero=numero, texto=texto, tabelas_linhas=[tabela])


PAINEL = ["MS-1", "Painel", "15 mm", "chapa", "R$ 189,90"]


def test_aplicar_modo_linhas():
    linhas = aplicar(MAPA, [_pagina([PAINEL])])
    assert [(l.codigo, l.produto, l.variacao, l.unidade, l.preco_texto, l.pagina) for l in linhas] == [
        ("MS-1", "Painel", "15 mm", "chapa", "R$ 189,90", 1)]


def test_ignora_linha_sem_preco_e_cabecalho_repetido():
    p1 = _pagina([["", "Seção Painéis", "", "", ""], PAINEL])
    p2 = _pagina([["MS-2", "Painel", "18 mm", "chapa", "R$ 214,50"]], numero=2)
    assert len(aplicar(MAPA, [p1, p2])) == 2


def test_continua_tabela_sem_cabecalho_na_pagina_seguinte():
    p2 = Pagina(numero=2, texto="x" * 30, tabelas_linhas=[[["MS-2", "Painel", "18 mm", "chapa", "R$ 214,50"]]])
    assert len(aplicar(MAPA, [_pagina([PAINEL]), p2])) == 2


def test_modo_matriz():
    cab = ["Produto", "15 mm", "18 mm"]
    pagina = Pagina(numero=1, texto="x" * 30, tabelas_linhas=[[cab, ["Painel", "R$ 189,90", "R$ 214,50"]]])
    mapa = Mapa(id="m2", fornecedor="F", estrategia="linhas", cabecalho=cab, modo="matriz",
                col_produto="Produto", colunas_preco=["15 mm", "18 mm"])
    assert [(l.variacao, l.preco_texto) for l in aplicar(mapa, [pagina])] == [
        ("15 mm", "R$ 189,90"), ("18 mm", "R$ 214,50")]


def test_herdar_produto():
    cab = ["Produto", "Acabamento", "Preço"]
    tabela = [cab, ["Porta Lisa", "", ""], ["", "Branca", "R$ 450,00"], ["", "Imbuia", "R$ 520,00"]]
    mapa = Mapa(id="m3", fornecedor="F", estrategia="linhas", cabecalho=cab, modo="linhas", col_produto="Produto",
                col_variacao="Acabamento", col_preco="Preço", herdar_produto=True)
    linhas = aplicar(mapa, [Pagina(numero=1, texto="x" * 30, tabelas_linhas=[tabela])])
    assert [(l.produto, l.variacao) for l in linhas] == [("Porta Lisa", "Branca"), ("Porta Lisa", "Imbuia")]


def test_sem_cabecalho_quebra():
    with pytest.raises(Quebra):
        aplicar(MAPA, [Pagina(numero=1, texto="x" * 30, tabelas_linhas=[[["a", "b"]]])])


def test_reconhece_por_cnpj_e_cabecalho():
    assert reconhece(MAPA, [_pagina([PAINEL])])
    assert not reconhece(MAPA, [_pagina([PAINEL], topo="Outro Fornecedor CNPJ 99.999.999/0001-99")])


def test_mesmas_linhas_compara_normalizado():
    a = [LinhaIA(produto="Painel", variacao="15 mm", preco_texto="R$ 189,90", pagina=1)]
    b = [LinhaIA(produto="painel", variacao="15mm", preco_texto="189,90", pagina=1, codigo="X")]
    assert mesmas_linhas(a, b, "br")
    assert not mesmas_linhas(a, [], "br")


def test_mapa_rejeita_campo_desconhecido():
    with pytest.raises(ValidationError):
        Mapa.model_validate({**MAPA.model_dump(), "comando": "rm -rf /"})


def test_descricao_do_estado():
    assert MAPA.descricao_estado() == "experiência 0/3"
    assert MAPA.model_copy(update={"estado": "promovido"}).descricao_estado() == "promovido"


def test_mapa_com_cnpj_nao_informado_nao_reconhece_outro_fornecedor():
    sem_cnpj = MAPA.model_copy(update={"cnpj": "não informado"})
    assert not reconhece(sem_cnpj, [_pagina([PAINEL], topo="Outro Fornecedor CNPJ 99.999.999/0001-99")])
    assert reconhece(sem_cnpj, [_pagina([PAINEL])])


def test_cnpj_incompleto_cai_para_o_nome():
    curto = MAPA.model_copy(update={"cnpj": "12.345"})
    assert not reconhece(curto, [_pagina([PAINEL], topo="Outro Fornecedor 12.345")])
    assert reconhece(curto, [_pagina([PAINEL])])


def test_nao_le_tabela_de_frete_abaixo_da_de_precos_mas_continua_na_pagina_seguinte():
    frete = [["SP", "Capital", "2 dias", "un", "R$ 50,00"]]
    p1 = Pagina(numero=1, texto="x" * 30, tabelas_linhas=[[CAB, PAINEL], frete])
    p2 = Pagina(numero=2, texto="x" * 30, tabelas_linhas=[[["MS-2", "Painel", "18 mm", "chapa", "R$ 214,50"]], frete])
    assert [l.codigo for l in aplicar(MAPA, [p1, p2])] == ["MS-1", "MS-2"]


def test_mesmas_linhas_compara_as_medidas():
    a = [LinhaIA(produto="Sofá", variacao="2 lugares", medidas="180 × 95 × 80", preco_texto="R$ 9.870,00", pagina=1)]
    igual = [a[0].model_copy(update={"medidas": "180x95x80 cm"})]
    outra = [a[0].model_copy(update={"medidas": "220 × 95 × 80"})]
    assert mesmas_linhas(a, igual, "br") and not mesmas_linhas(a, outra, "br")

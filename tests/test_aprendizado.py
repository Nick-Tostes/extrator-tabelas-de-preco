from extrator.aprendizado import MapaStore, inferir
from extrator.ia import LinhaIA
from extrator.leitura import ler_paginas
from extrator.mapa import Mapa
from extrator.portao import validar
from fabrica.pdfs import AGRUPADO, CNPJ, FORNECEDOR, ITENS, MATRIZ, pdf_agrupado, pdf_linhas, pdf_matriz
from falsos import linhas_ia, linhas_ia_agrupado, linhas_ia_matriz


def _paginas(dados):
    return ler_paginas(validar("a.pdf", dados))


def test_deduz_mapa_de_tabela_em_linhas():
    m = inferir(_paginas(pdf_linhas()), linhas_ia(ITENS), FORNECEDOR, CNPJ, "br")
    assert m is not None
    assert (m.modo, m.col_produto, m.col_preco, m.col_codigo) == ("linhas", "Produto", "Preço", "Código")


def test_deduz_mapa_de_matriz():
    m = inferir(_paginas(pdf_matriz()), linhas_ia_matriz(MATRIZ), FORNECEDOR, CNPJ, "br")
    assert m is not None
    assert m.modo == "matriz"
    assert m.colunas_preco == ["15 mm", "18 mm", "25 mm"]


def test_deduz_mapa_com_produto_agrupado():
    m = inferir(_paginas(pdf_agrupado()), linhas_ia_agrupado(AGRUPADO), FORNECEDOR, CNPJ, "br")
    assert m is not None and m.herdar_produto


def test_nao_deduz_quando_nenhum_candidato_reproduz_a_ia():
    inventadas = [LinhaIA(produto="Produto que não existe", preco_texto="R$ 1,00", pagina=1)]
    assert inferir(_paginas(pdf_linhas()), inventadas, FORNECEDOR, CNPJ, "br") is None


def _mapa():
    return Mapa(id="m1", fornecedor="F", estrategia="linhas", cabecalho=["Produto", "Preço"], modo="linhas",
                col_produto="Produto", col_preco="Preço")


def test_store_guarda_e_ignora_mapa_invalido(tmp_path):
    store = MapaStore(tmp_path)
    store.salvar(_mapa())
    (tmp_path / "envenenado.json").write_text('{"id": "x", "comando": "rm -rf /"}', encoding="utf-8")
    (tmp_path / "quebrado.json").write_text("{nao e json", encoding="utf-8")
    assert [m.id for m in store.listar()] == ["m1"]


def test_ciclo_de_experiencia_promove_na_terceira_aprovacao(tmp_path):
    store = MapaStore(tmp_path)
    store.salvar(_mapa())
    for i, sha in enumerate(["a", "b", "c"], start=1):
        m = store.listar()[0]
        m.pendentes[sha] = 4
        store.salvar(m)
        store.aprovar(sha)
        m = store.listar()[0]
        assert m.concordancias == i
    assert m.estado == "promovido"
    assert m.linhas_por_arquivo == [4, 4, 4]


def test_aprovar_o_mesmo_arquivo_duas_vezes_conta_uma(tmp_path):
    store = MapaStore(tmp_path)
    m = _mapa()
    m.pendentes["a"] = 4
    store.salvar(m)
    store.aprovar("a")
    m = store.listar()[0]
    m.pendentes["a"] = 4
    store.salvar(m)
    store.aprovar("a")
    assert store.listar()[0].concordancias == 1

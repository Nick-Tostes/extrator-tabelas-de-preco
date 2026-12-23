import gravacao
from extrator.ia import ExtratorIA, LinhaIA, RespostaIA
from extrator.modelos import Pagina

PAGINAS = [Pagina(numero=1, texto="Painel MDF 15 mm   R$ 189,90 " + "x" * 20),
           Pagina(numero=2, imagem_png_b64="iVBORw0KGgo=")]


def test_grava_o_pedido_sem_resposta(tmp_path):
    r = ExtratorIA(gravacao.ClienteGravador(tmp_path), "claude-sonnet-5-6").extrair(PAGINAS)
    assert r.linhas == [] and r.paginas_falhas == []
    pedidos = list(tmp_path.glob("*.md"))
    assert len(pedidos) == 1
    texto = pedidos[0].read_text(encoding="utf-8")
    assert "Prompt de sistema" in texto and "R$ 189,90" in texto and "[imagem da página:" in texto
    assert len(list(tmp_path.glob("*.png"))) == 1
    assert len(list(tmp_path.glob("*.esquema.json"))) == 1


def test_repete_a_resposta_gravada(tmp_path):
    ExtratorIA(gravacao.ClienteGravador(tmp_path)).extrair(PAGINAS)
    k = next(tmp_path.glob("*.md")).stem
    resposta = RespostaIA.model_validate({**gravacao._vazio(RespostaIA).model_dump(), "fornecedor": "F",
                                          "linhas": [LinhaIA(produto="Painel MDF", variacao="15 mm",
                                                             preco_texto="R$ 189,90", pagina=1).model_dump()]})
    (tmp_path / f"{k}.json").write_text(resposta.model_dump_json(), encoding="utf-8")
    cliente = gravacao.ClienteGravado(tmp_path)
    r = ExtratorIA(cliente, "claude-sonnet-5-6").extrair(PAGINAS)
    assert [l.produto for l in r.linhas] == ["Painel MDF"] and r.fornecedor == "F"
    assert r.tokens_entrada > 0 and cliente.faltando == []


def test_sem_resposta_gravada_vira_pagina_falha(tmp_path):
    cliente = gravacao.ClienteGravado(tmp_path)
    r = ExtratorIA(cliente).extrair(PAGINAS[:1])
    assert r.paginas_falhas == [1] and cliente.faltando


def test_grava_a_resposta_da_api_para_repetir_depois(tmp_path):
    from falsos import ClienteFalso, Resposta
    resposta = RespostaIA.model_validate({**gravacao._vazio(RespostaIA).model_dump(), "fornecedor": "F"})
    ExtratorIA(gravacao.ClienteQueGrava(ClienteFalso([Resposta(resposta)]), tmp_path)).extrair(PAGINAS)
    r = ExtratorIA(gravacao.ClienteGravado(tmp_path)).extrair(PAGINAS)
    assert r.fornecedor == "F" and r.paginas_falhas == []

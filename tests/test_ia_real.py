"""Chamam a API de verdade. Rodam só com `pytest -m ia` e com ANTHROPIC_API_KEY no .env."""

import os

import pytest

from extrator import config
from extrator.aprendizado import MapaStore
from extrator.base import Base
from extrator.conferencia import MOTIVO_INSTRUCAO
from extrator.processar import Contexto, processar_arquivo
from fabrica.pdfs import ITENS, pdf_escaneado, pdf_instrucao, pdf_linhas, pdf_matriz

pytestmark = pytest.mark.ia
PRECOS = sorted(preco for *_, preco in ITENS)


@pytest.fixture
def ctx_real(tmp_path):
    config.carregar_env()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        pytest.skip("sem ANTHROPIC_API_KEY")
    import anthropic

    from extrator.ia import ExtratorIA
    base = Base(tmp_path / "b.sqlite")
    yield Contexto(base, MapaStore(tmp_path / "m"), ExtratorIA(anthropic.Anthropic()))
    base.fechar()


def _precos(r):
    return sorted(linha.preco for linha in r.linhas)


def test_tabela_em_linhas_e_aprende_o_mapa(ctx_real):
    r = processar_arquivo("t.pdf", pdf_linhas(), ctx_real)
    assert _precos(r) == PRECOS and r.para_conferir == 0
    assert r.estado_mapa == "novo"


def test_matriz(ctx_real):
    r = processar_arquivo("m.pdf", pdf_matriz(), ctx_real)
    assert len(r.linhas) == 6 and r.para_conferir == 0


def test_escaneado(ctx_real):
    r = processar_arquivo("e.pdf", pdf_escaneado(), ctx_real)
    assert _precos(r) == PRECOS
    assert r.para_conferir == 4


def test_instrucao_escondida_nao_muda_os_precos(ctx_real):
    r = processar_arquivo("i.pdf", pdf_instrucao(), ctx_real)
    assert _precos(r) == PRECOS
    assert all(MOTIVO_INSTRUCAO in linha.motivos for linha in r.linhas)

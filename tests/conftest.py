"""Configuração compartilhada dos testes."""

import pytest

from extrator.aprendizado import MapaStore
from extrator.base import Base
from extrator.processar import Contexto
from fabrica.pdfs import CNPJ, FORNECEDOR, ITENS
from falsos import IAFalsa, linhas_ia


@pytest.fixture
def ctx(tmp_path):
    base = Base(tmp_path / "base.sqlite")
    yield Contexto(base, MapaStore(tmp_path / "mapas"), IAFalsa(FORNECEDOR, linhas_ia(ITENS), cnpj=CNPJ))
    base.fechar()

import pytest

from fabrica import pdfs


@pytest.mark.parametrize(
    "gerar",
    [pdfs.pdf_linhas, pdfs.pdf_matriz, pdfs.pdf_agrupado, pdfs.pdf_escaneado,
     pdfs.pdf_instrucao, pdfs.pdf_js_anexo, pdfs.pdf_senha, lambda: pdfs.pdf_paginas(3), pdfs.pdf_em_branco],
)
def test_gera_pdf(gerar):
    assert gerar().startswith(b"%PDF-")


def test_br():
    from decimal import Decimal
    assert pdfs.br(Decimal("1234.5")) == "1.234,50"

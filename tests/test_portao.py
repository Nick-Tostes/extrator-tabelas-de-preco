import pytest

from extrator import config
from extrator.portao import Recusado, nome_seguro, validar
from fabrica.pdfs import EXE_RENOMEADO, pdf_linhas


def test_aceita_pdf():
    arquivo = validar("Tabela Dez.pdf", pdf_linhas())
    assert arquivo.nome == "Tabela Dez.pdf"
    assert len(arquivo.sha256) == 64


def test_recusa_vazio():
    with pytest.raises(Recusado, match="O arquivo está vazio"):
        validar("a.pdf", b"")


def test_recusa_exe_renomeado():
    with pytest.raises(Recusado, match="não é um PDF válido"):
        validar("tabela.pdf", EXE_RENOMEADO)


def test_recusa_acima_do_limite(monkeypatch):
    monkeypatch.setattr(config, "LIMITE_BYTES", 1000)
    with pytest.raises(Recusado, match="passa de .* MB, o limite deste sistema"):
        validar("a.pdf", b"%PDF-1.4" + bytes(2000))


def test_nome_seguro():
    assert nome_seguro("../../etc/pas<s>wd.pdf") == "pas_s_wd.pdf"
    assert nome_seguro("") == "arquivo.pdf"

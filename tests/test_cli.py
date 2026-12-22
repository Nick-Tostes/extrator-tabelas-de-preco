from extrator import cli
from extrator.aprendizado import MapaStore
from extrator.base import Base
from extrator.processar import Contexto
from fabrica.pdfs import CNPJ, FORNECEDOR, ITENS, pdf_linhas
from falsos import IAFalsa, linhas_ia


def test_processar_aprovar_e_exportar(tmp_path, monkeypatch, capsys):
    pdf = tmp_path / "tabela.pdf"
    pdf.write_bytes(pdf_linhas())
    base = Base(tmp_path / "b.sqlite")
    ctx = Contexto(base, MapaStore(tmp_path / "m"), IAFalsa(FORNECEDOR, linhas_ia(ITENS), cnpj=CNPJ))
    monkeypatch.setattr(cli, "_contexto", lambda com_ia=True: ctx)
    monkeypatch.chdir(tmp_path)  # o .env do projeto não entra no teste

    saida = tmp_path / "saida" / "p.xlsx"
    cli.main(["processar", str(pdf), "--saida", str(saida)])
    assert saida.exists()
    assert "tabela.pdf: 4 linhas, 0 para conferir" in capsys.readouterr().out

    cli.main(["aprovar", str(pdf)])
    assert "tabela.pdf: aprovado (4 novos" in capsys.readouterr().out

    cli.main(["exportar-base", "--saida", str(tmp_path / "base.xlsx")])
    assert "base: 4 itens" in capsys.readouterr().out
    base.fechar()

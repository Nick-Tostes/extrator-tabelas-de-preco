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
    assert "base: 4 preços" in capsys.readouterr().out
    base.fechar()


def test_aprovar_pela_planilha_revisada(tmp_path, monkeypatch, capsys):
    from openpyxl import load_workbook
    pdf, outro = tmp_path / "tabela.pdf", tmp_path / "outra.pdf"
    pdf.write_bytes(pdf_linhas())
    outro.write_bytes(pdf_linhas(vigencia="02/12/2026"))
    base = Base(tmp_path / "b.sqlite")
    ctx = Contexto(base, MapaStore(tmp_path / "m"), IAFalsa(FORNECEDOR, linhas_ia(ITENS), cnpj=CNPJ))
    monkeypatch.setattr(cli, "_contexto", lambda com_ia=True: ctx)
    monkeypatch.chdir(tmp_path)

    saida = tmp_path / "p.xlsx"
    cli.main(["processar", str(pdf), "--saida", str(saida)])
    cli.main(["processar", str(outro), "--saida", str(tmp_path / "o.xlsx")])
    wb = load_workbook(saida)
    ws = wb["Preços"]
    status = [c.value for c in ws[1]].index("Status") + 1
    ws.cell(row=2, column=status).value = "CONFERIR"  # a pessoa tirou a 1ª linha
    wb.save(saida)
    capsys.readouterr()

    cli.main(["aprovar", str(pdf), str(outro), "--planilha", str(saida)])
    out = capsys.readouterr().out
    assert "tabela.pdf: aprovado" in out
    assert "outra.pdf: não está na planilha revisada; nada gravado" in out
    assert len(base.vigentes()) == 3
    base.fechar()


def test_aprovar_sem_moeda_avisa_e_nao_grava(tmp_path, monkeypatch, capsys):
    from openpyxl import load_workbook
    pdf = tmp_path / "tabela.pdf"
    pdf.write_bytes(pdf_linhas(simbolo=""))
    base = Base(tmp_path / "b.sqlite")
    ctx = Contexto(base, MapaStore(tmp_path / "m"), IAFalsa(FORNECEDOR, linhas_ia(ITENS), cnpj=CNPJ, moeda=None))
    monkeypatch.setattr(cli, "_contexto", lambda com_ia=True: ctx)
    monkeypatch.chdir(tmp_path)
    saida = tmp_path / "p.xlsx"
    cli.main(["processar", str(pdf), "--saida", str(saida)])
    wb = load_workbook(saida)
    ws = wb["Preços"]
    status = [c.value for c in ws[1]].index("Status") + 1
    for linha in range(2, ws.max_row + 1):
        ws.cell(row=linha, column=status).value = "OK"  # a pessoa aprovou sem preencher a moeda
    wb.save(saida)
    capsys.readouterr()
    cli.main(["aprovar", str(pdf), "--planilha", str(saida)])
    assert "preencha a coluna Moeda" in capsys.readouterr().out
    assert base.vigentes() == []
    base.fechar()

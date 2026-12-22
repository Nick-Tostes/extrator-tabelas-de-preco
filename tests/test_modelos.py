from datetime import date, datetime
from decimal import Decimal

from extrator.modelos import Linha, Mudanca, Pagina, ResultadoArquivo


def _linha(**kw):
    base = dict(fornecedor="F", produto="P", preco=Decimal("1"), preco_texto="1,00", pagina=1, arquivo="a.pdf")
    return Linha(**{**base, **kw})


def test_marcar_muda_status_sem_repetir_motivo():
    linha = _linha()
    linha.marcar("x")
    linha.marcar("x")
    assert linha.status == "CONFERIR"
    assert linha.motivos == ["x"]


def test_variacao_pct():
    m = Mudanca(classificacao="alterado", fornecedor="F", produto="P",
                preco_anterior=Decimal("100"), preco_novo=Decimal("110"))
    assert m.variacao_pct == Decimal("10")
    assert Mudanca(classificacao="novo", fornecedor="F", produto="P", preco_novo=Decimal("1")).variacao_pct is None


def test_pagina_tem_texto():
    assert not Pagina(numero=1, texto="  abc ").tem_texto
    assert Pagina(numero=1, texto="x" * 20).tem_texto


def test_resultado_ida_e_volta_em_json():
    r = ResultadoArquivo(arquivo="a.pdf", sha256="s", caminho="ia-texto",
                         processado_em=datetime(2026, 12, 22, 10, 0),
                         linhas=[_linha(vigencia=date(2026, 12, 1))])
    volta = ResultadoArquivo.model_validate_json(r.model_dump_json())
    assert volta == r
    assert volta.linhas[0].preco == Decimal("1")


def test_contagens():
    r = ResultadoArquivo(arquivo="a.pdf", sha256="s", caminho="ia-texto",
                         processado_em=datetime(2026, 12, 22),
                         linhas=[_linha(), _linha(status="CONFERIR")],
                         mudancas=[Mudanca(classificacao="novo", fornecedor="F", produto="P")])
    assert r.para_conferir == 1
    assert r.contagem("novo") == 1
    assert r.contagem("igual") == 0

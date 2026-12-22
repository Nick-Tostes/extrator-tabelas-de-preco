from collections import Counter
from datetime import date
from decimal import Decimal

from extrator.aprendizado import MapaStore
from extrator.base import Base
from extrator.processar import MOTIVO_DISCORDA, Contexto, aprovar, processar_arquivo
from fabrica.pdfs import EXE_RENOMEADO, FORNECEDOR, ITENS, pdf_escaneado, pdf_instrucao, pdf_linhas
from falsos import AGORA, linhas_ia

EXTRA = ("MS-4001", "Lixa", "grão 120", "folha", Decimal("2.50"))


def _variar(itens, delta):
    return [(c, p, v, u, preco + delta) for c, p, v, u, preco in itens]


def _rodar(ctx, itens, nome, vigencia="01/12/2026", aprovar_depois=False):
    ctx.ia.linhas = linhas_ia(itens)
    r = processar_arquivo(nome, pdf_linhas(itens, vigencia=vigencia), ctx, AGORA)
    if aprovar_depois:
        aprovar(r.sha256, ctx, AGORA)
    return r


def _promover(ctx):
    """1º arquivo cria o mapa; 2º a 4º são as três concordâncias aprovadas."""
    for i in range(4):
        _rodar(ctx, _variar(ITENS, Decimal(i)), f"v{i}.pdf", vigencia=f"0{i + 1}/01/2027", aprovar_depois=True)
    assert ctx.mapas.listar()[0].estado == "promovido"


def test_fluxo_basico(ctx):
    r = _rodar(ctx, ITENS, "t.pdf")
    assert r.caminho == "ia-texto"
    assert len(r.linhas) == 4 and r.para_conferir == 0
    assert [m.classificacao for m in r.mudancas] == ["novo"] * 4
    assert r.estado_mapa == "novo"
    assert r.linhas[0].vigencia == date(2026, 12, 1)
    assert r.custo_usd > 0


def test_mesmo_arquivo_nao_roda_de_novo(ctx):
    dados = pdf_linhas()
    processar_arquivo("a.pdf", dados, ctx, AGORA)
    r = processar_arquivo("renomeado.pdf", dados, ctx, AGORA)
    assert r.repetido and ctx.ia.chamadas == 1


def test_mesmo_conteudo_em_outro_arquivo_nao_roda_de_novo(ctx):
    processar_arquivo("a.pdf", pdf_linhas(titulo="versão A"), ctx, AGORA)
    r = processar_arquivo("b.pdf", pdf_linhas(titulo="versão B"), ctx, AGORA)
    assert r.repetido and ctx.ia.chamadas == 1


def test_arquivos_diferentes_com_os_mesmos_itens_nao_duplicam_a_base(ctx):
    _rodar(ctx, ITENS, "a.pdf", aprovar_depois=True)
    r = _rodar(ctx, ITENS + [EXTRA], "b.pdf", aprovar_depois=True)
    assert Counter(m.classificacao for m in r.mudancas) == {"igual": 4, "novo": 1}
    assert len(ctx.base.vigentes()) == 5


def test_nada_entra_na_base_sem_aprovar(ctx):
    _rodar(ctx, ITENS, "a.pdf")
    assert ctx.base.vigentes() == []


def test_mapa_promovido_dispensa_a_ia(ctx):
    _promover(ctx)
    antes = ctx.ia.chamadas
    r = _rodar(ctx, _variar(ITENS, Decimal(9)), "v9.pdf", vigencia="10/01/2027")
    assert r.caminho == "mapa" and ctx.ia.chamadas == antes
    assert r.custo_usd == 0 and r.para_conferir == 0 and len(r.linhas) == 4
    assert r.fornecedor == FORNECEDOR


def test_mapa_promovido_que_quebra_volta_para_a_ia(ctx):
    _promover(ctx)
    r = _rodar(ctx, ITENS[:1], "pequeno.pdf", vigencia="10/01/2027")
    assert r.caminho == "ia-texto"
    assert any("mapa deixou de servir" in a for a in r.alertas)


def test_mapa_promovido_com_muitas_linhas_para_conferir_volta_para_a_ia(ctx):
    _promover(ctx)
    ctx.ia.linhas = linhas_ia(ITENS)
    r = processar_arquivo("i.pdf", pdf_instrucao(), ctx, AGORA)
    assert r.caminho == "ia-texto"
    assert any("muitas linhas para conferir" in a for a in r.alertas)


def test_mapa_em_experiencia_que_discorda_e_descartado(ctx):
    _rodar(ctx, ITENS, "a.pdf", aprovar_depois=True)
    errado = linhas_ia(ITENS)
    errado[0] = errado[0].model_copy(update={"preco_texto": "R$ 198,90"})
    ctx.ia.linhas = errado
    r = processar_arquivo("b.pdf", pdf_linhas(vigencia="02/12/2026"), ctx, AGORA)
    assert any("discordou" in a for a in r.alertas)
    assert MOTIVO_DISCORDA in r.linhas[0].motivos
    assert r.estado_mapa == "não aprendido"
    assert ctx.mapas.listar() == []


def test_arquivo_recusado_nao_e_registrado(ctx):
    r = processar_arquivo("tabela.pdf", EXE_RENOMEADO, ctx, AGORA)
    assert r.caminho == "recusado" and r.recusa == "não é um PDF"
    assert ctx.base.buscar(sha=r.sha256) is None


def test_sem_chave_de_ia(tmp_path):
    base = Base(tmp_path / "b.sqlite")
    r = processar_arquivo("a.pdf", pdf_linhas(), Contexto(base, MapaStore(tmp_path / "m"), None), AGORA)
    base.fechar()
    assert r.caminho == "recusado" and "chave" in r.recusa


def test_escaneado_vai_inteiro_para_conferencia(ctx):
    r = processar_arquivo("e.pdf", pdf_escaneado(), ctx, AGORA)
    assert r.caminho == "ia-imagem" and r.para_conferir == 4

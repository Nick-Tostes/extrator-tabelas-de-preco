from datetime import date, datetime
from decimal import Decimal

import pytest

from extrator.base import MOTIVO_SEM_VIGENCIA, Base
from extrator.modelos import Linha, ResultadoArquivo, Revisada

FORN = "madeiras silva"
HOJE = date(2026, 12, 22)
QUANDO = datetime(2026, 12, 22, 11, 0)


@pytest.fixture
def base(tmp_path):
    b = Base(tmp_path / "base.sqlite")
    yield b
    b.fechar()


def _linha(produto="Painel", variacao="15 mm", preco="189.90", vigencia=date(2026, 12, 1), codigo=None):
    return Linha(fornecedor="Madeiras Silva", produto=produto, variacao=variacao, codigo=codigo,
                 preco=Decimal(preco), preco_texto=preco, vigencia=vigencia, pagina=1, arquivo="a.pdf")


def _resultado(linhas, sha="s1", hash_conteudo=None):
    return ResultadoArquivo(arquivo="a.pdf", sha256=sha, hash_conteudo=hash_conteudo, fornecedor="Madeiras Silva",
                            caminho="ia-texto", linhas=linhas, processado_em=datetime(2026, 12, 22, 10, 0))


def _aprovado(base, linhas, sha):
    r = _resultado(linhas, sha)
    r.mudancas = base.classificar(linhas, FORN, HOJE)
    base.registrar(r)
    base.aprovar(sha, QUANDO)
    return r


def _versoes(base):
    return base.con.execute("SELECT COUNT(*) FROM versoes").fetchone()[0]


def test_busca_por_arquivo_e_por_conteudo(base):
    base.registrar(_resultado([], "s1", "h1"))
    assert base.buscar(sha="s1").repetido
    assert base.buscar(hash_conteudo="h1").sha256 == "s1"
    assert base.buscar(sha="outro") is None


def test_nada_e_gravado_antes_de_aprovar(base):
    base.registrar(_resultado([_linha()]))
    assert base.vigentes() == []


def test_item_novo_entra_ao_aprovar(base):
    r = _aprovado(base, [_linha()], "s1")
    assert [m.classificacao for m in r.mudancas] == ["novo"]
    assert len(base.vigentes()) == 1


def test_mesmo_item_mesmo_preco_e_igual_e_nao_duplica(base):
    _aprovado(base, [_linha()], "s1")
    r = _aprovado(base, [_linha()], "s2")
    assert [m.classificacao for m in r.mudancas] == ["igual"]
    assert len(base.vigentes()) == 1 and _versoes(base) == 1


def test_preco_novo_com_vigencia_mais_nova_e_alterado(base):
    _aprovado(base, [_linha()], "s1")
    r = _aprovado(base, [_linha(preco="199.90", vigencia=date(2027, 1, 1))], "s2")
    assert r.mudancas[0].classificacao == "alterado"
    assert r.mudancas[0].preco_anterior == Decimal("189.90")
    assert base.vigentes(date(2027, 1, 1))[0].preco == Decimal("199.90")
    assert _versoes(base) == 2


def test_preco_diferente_mesma_vigencia_e_conflito_e_nao_grava(base):
    _aprovado(base, [_linha()], "s1")
    linha = _linha(preco="199.90")
    r = _aprovado(base, [linha], "s2")
    assert r.mudancas[0].classificacao == "conflito"
    assert linha.status == "CONFERIR"
    assert base.vigentes()[0].preco == Decimal("189.90")


def test_mudanca_leva_o_status_da_linha_e_sumiu_fica_sem(base):
    _aprovado(base, [_linha(), _linha(variacao="18 mm", preco="214.50")], "s1")
    mudancas = {m.classificacao: m for m in base.classificar([_linha(preco="199.90"), _linha(produto="Cola")], FORN, HOJE)}
    assert mudancas["conflito"].status == "CONFERIR"  # marcada pela própria comparação
    assert mudancas["novo"].status == "OK"
    assert mudancas["sumiu"].status is None


def test_item_que_sumiu(base):
    _aprovado(base, [_linha(), _linha(variacao="18 mm", preco="214.50")], "s1")
    mudancas = base.classificar([_linha()], FORN, HOJE)
    assert sorted(m.classificacao for m in mudancas) == ["igual", "sumiu"]


def test_codigo_identifica_o_item_mesmo_com_nome_diferente(base):
    _aprovado(base, [_linha(codigo="MS-1")], "s1")
    assert base.classificar([_linha(codigo="MS-1", produto="Painel MDF")], FORN, HOJE)[0].classificacao == "igual"


def test_aprovar_duas_vezes_nao_duplica(base):
    _aprovado(base, [_linha()], "s1")
    base.aprovar("s1", QUANDO)
    assert _versoes(base) == 1


def test_aprovar_arquivo_desconhecido(base):
    with pytest.raises(KeyError):
        base.aprovar("nao-existe", QUANDO)


def test_contar_itens(base):
    _aprovado(base, [_linha(), _linha(variacao="18 mm")], "s1")
    assert base.contar_itens(FORN) == 2


def test_aprovar_nao_grava_linha_para_conferir(base):
    conferir = _linha(produto="Duvidoso")
    conferir.marcar("preço não bate com o texto")
    _aprovado(base, [_linha(), conferir], "s1")
    assert [l.produto for l in base.vigentes()] == ["Painel"]


def test_resolver_fornecedor_une_cnpj_e_nome(base):
    _aprovado(base, [_linha()], "s1")
    assert base.resolver_fornecedor("Madeiras Silva Ltda", "12.345.678/0001-95") == FORN
    assert base.resolver_fornecedor("Outra Ltda", None) == "outra"
    assert base.resolver_fornecedor("Outra Ltda", "11.222.333/0001-81") == "11222333000181"


def test_aprovar_resolve_o_fornecedor_na_hora_da_aprovacao(base):
    """B foi processado (só com o nome) antes de A (com CNPJ) ser aprovado: não pode duplicar."""
    b = _resultado([_linha()], "sb")
    b.fornecedor_chave = FORN
    base.registrar(b)
    a = _resultado([_linha()], "sa")
    a.cnpj, a.fornecedor_chave = "12.345.678/0001-95", "12345678000195"
    base.registrar(a)
    base.aprovar("sa", QUANDO)
    base.aprovar("sb", QUANDO)
    assert len(base.vigentes()) == 1


def _com_revisao(base, revisao):
    conferir = _linha(produto="Cola", variacao=None, preco="32.00")
    conferir.marcar("preço não encontrado no texto da página 1")
    base.registrar(_resultado([_linha(), conferir], "s1"))
    return base.aprovar("s1", QUANDO, revisao=revisao)


def test_aprovar_com_revisao_grava_o_que_a_pessoa_deixou_ok(base):
    r = _com_revisao(base, {1: Revisada(Decimal("189.90"), "BRL"), 2: Revisada(Decimal("35"), "BRL")})
    assert {l.produto: l.preco for l in base.vigentes()} == {"Painel": Decimal("189.90"), "Cola": Decimal("35")}
    cola = base.buscar(sha="s1").linhas[1]
    assert cola.status == "OK" and cola.preco == Decimal("35") and "conferido pela pessoa" in cola.motivos
    assert r.linhas[1].preco == Decimal("35")
    assert base.buscar(sha="s1").linhas[0].motivos == []


def test_aprovar_com_revisao_pula_o_que_a_pessoa_tirou_de_ok(base):
    _com_revisao(base, {})
    assert base.vigentes() == []


def test_moeda_vai_para_a_base(base):
    linha = _linha()
    linha.moeda = "EUR"
    _aprovado(base, [linha], "s1")
    assert base.vigentes()[0].moeda == "EUR"


def test_base_antiga_ganha_as_colunas_novas(tmp_path):
    import sqlite3
    con = sqlite3.connect(str(tmp_path / "velha.sqlite"))
    con.executescript("""
        CREATE TABLE arquivos (sha256 TEXT PRIMARY KEY, hash_conteudo TEXT, resultado TEXT NOT NULL, aprovado_em TEXT);
        CREATE TABLE versoes (id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL, preco TEXT NOT NULL,
            vigencia TEXT NOT NULL, arquivo_sha TEXT NOT NULL, gravado_em TEXT NOT NULL);""")
    con.close()
    b = Base(tmp_path / "velha.sqlite")
    _aprovado(b, [_linha()], "s1")
    assert b.vigentes()[0].moeda == "BRL"
    b.fechar()


def test_aprovar_com_revisao_aplica_a_moeda_da_pessoa(base):
    from extrator.modelos import Revisada
    linha = _linha()
    linha.moeda = None
    linha.marcar("moeda não identificada no documento")
    base.registrar(_resultado([linha], "s1"))
    base.aprovar("s1", QUANDO, revisao={1: Revisada(Decimal("189.90"), "EUR")})
    assert base.vigentes()[0].moeda == "EUR"
    assert "conferido pela pessoa" in base.buscar(sha="s1").linhas[0].motivos


def test_aprovar_recusa_linha_ok_sem_moeda_e_nao_grava_nada(base):
    from extrator.modelos import Revisada
    sem = _linha()
    sem.moeda = None
    base.registrar(_resultado([_linha(produto="Cola"), sem], "s1"))
    with pytest.raises(ValueError, match="Moeda"):
        base.aprovar("s1", QUANDO, revisao={1: Revisada(Decimal("189.90"), "BRL"), 2: Revisada(Decimal("189.90"), None)})
    assert base.vigentes() == [] and base.buscar(sha="s1").aprovado_em is None


def test_codigo_unico_casa_mesmo_com_a_variacao_escrita_de_outro_jeito(base):
    _aprovado(base, [_linha(codigo="LS-01", variacao="210 × 90 × 80")], "s1")
    novo = _linha(codigo="LS-01", variacao="Tecido 210 × 90 × 80", preco="199.90", vigencia=date(2027, 1, 1))
    r = _aprovado(base, [novo], "s2")
    assert [m.classificacao for m in r.mudancas] == ["alterado"]
    em_janeiro = base.vigentes(date(2027, 1, 1))
    assert len(em_janeiro) == 1 and em_janeiro[0].preco == Decimal("199.90") and _versoes(base) == 2


def test_codigo_com_varias_variacoes_nao_casa_so_pelo_codigo(base):
    _aprovado(base, [_linha(codigo="A1", variacao="Branco"), _linha(codigo="A1", variacao="Preto", preco="199.90")], "s1")
    r = _aprovado(base, [_linha(codigo="A1", variacao="Cinza", preco="209.90", vigencia=date(2027, 1, 1))], "s2")
    assert sorted(m.classificacao for m in r.mudancas) == ["novo", "sumiu", "sumiu"]


def test_medida_no_nome_nao_muda_a_comparacao_por_codigo(base):
    _aprovado(base, [_linha(codigo="AT-10", produto="Sofá Atalaia", variacao="Tecido"),
                     _linha(codigo="AT-10", produto="Sofá Atalaia", variacao="Couro", preco="299.90")], "s1")
    novas = [_linha(codigo="AT-10", produto="Sofá Atalaia 210x90x80 cm", variacao="Tecido", preco="199.90",
                    vigencia=date(2027, 1, 1)),
             _linha(codigo="AT-10", produto="Sofá Atalaia 210x90x80 cm", variacao="Couro", preco="299.90",
                    vigencia=date(2027, 1, 1))]
    assert [m.classificacao for m in base.classificar(novas, FORN, HOJE)] == ["alterado", "igual"]


def test_preco_diferente_sem_vigencia_nao_e_conflito(base):
    _aprovado(base, [_linha(vigencia=date(2027, 1, 1))], "s1")
    sem_data = _linha(preco="199.90", vigencia=None)
    mudancas = base.classificar([sem_data], FORN, HOJE)
    assert [m.classificacao for m in mudancas] == ["alterado"]
    assert sem_data.status == "CONFERIR" and sem_data.motivos == [MOTIVO_SEM_VIGENCIA]


def test_sem_vigencia_aprovado_pela_pessoa_vale(base):
    _aprovado(base, [_linha(vigencia=date(2027, 1, 1))], "s1")
    sem_data = _linha(preco="199.90", vigencia=None)
    r = _resultado([sem_data], "s2")
    r.mudancas = base.classificar(r.linhas, FORN, HOJE)
    base.registrar(r)
    base.aprovar("s2", QUANDO, {1: Revisada(Decimal("199.90"), "BRL")})
    assert base.vigentes(date(2027, 1, 1))[0].preco == Decimal("199.90") and _versoes(base) == 2


def test_vigentes_mostra_o_preco_em_vigor_e_os_futuros_com_inicio_e_fim(base):
    promo = _linha(preco="189.90", vigencia=date(2027, 1, 4))
    promo.vigencia_fim = date(2027, 1, 31)
    depois = _linha(preco="210.00", vigencia=date(2027, 2, 1))
    _aprovado(base, [promo, depois], "s1")
    em = lambda dia: [(l.preco, l.vigencia, l.vigencia_fim) for l in base.vigentes(dia)]
    assert em(date(2026, 12, 24)) == [(Decimal("189.90"), date(2027, 1, 4), date(2027, 1, 31)),
                                     (Decimal("210.00"), date(2027, 2, 1), None)]
    assert em(date(2027, 2, 2)) == [(Decimal("210.00"), date(2027, 2, 1), None)]


def test_vigentes_fecha_o_preco_no_dia_anterior_ao_proximo(base):
    _aprovado(base, [_linha(preco="189.90", vigencia=date(2026, 12, 1))], "s1")
    _aprovado(base, [_linha(preco="199.90", vigencia=date(2027, 1, 1))], "s2")
    assert [(l.preco, l.vigencia_fim) for l in base.vigentes(HOJE)] == [
        (Decimal("189.90"), date(2026, 12, 31)), (Decimal("199.90"), None)]


def test_item_que_saiu_de_linha_some_dos_vigentes_depois_da_data(base):
    saindo = _linha(preco="189.90", vigencia=date(2026, 12, 1))
    saindo.vigencia_fim = date(2027, 3, 31)
    _aprovado(base, [saindo, _linha(produto="Cola", variacao=None, preco="35")], "s1")
    assert [l.produto for l in base.vigentes(date(2027, 3, 31))] == ["Cola", "Painel"]
    assert [l.produto for l in base.vigentes(date(2027, 4, 1))] == ["Cola"]


def test_edicao_sem_medida_nem_material_nao_apaga_o_que_a_base_sabia(base):
    primeira = _linha()
    primeira.medidas, primeira.largura, primeira.variacao_material, primeira.grade = "275 × 184", Decimal(275), \
        "Branco TX", "BR"
    _aprovado(base, [primeira], "s1")
    _aprovado(base, [_linha(preco="199.90", vigencia=date(2027, 1, 1))], "s2")
    [vigente] = [l for l in base.vigentes(date(2027, 1, 2))]
    assert (vigente.medidas, vigente.largura, vigente.variacao_material, vigente.grade) == (
        "275 × 184", Decimal(275), "Branco TX", "BR")

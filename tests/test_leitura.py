import pytest

from extrator import config, leitura
from extrator.leitura import ler_paginas
from extrator.portao import Recusado, validar
from fabrica.pdfs import CABECALHO, pdf_em_branco, pdf_escaneado, pdf_linhas, pdf_paginas, pdf_senha, pdf_sobreposto


def _ler(dados):
    return ler_paginas(validar("a.pdf", dados))


def test_le_texto_e_tabelas():
    pagina = _ler(pdf_linhas())[0]
    assert pagina.tem_texto
    assert "Painel MDF Branco" in pagina.texto
    assert pagina.imagem_png_b64 is None
    assert any(tabela and tabela[0] == CABECALHO for tabela in pagina.tabelas_linhas)


def test_escaneado_vira_imagem():
    pagina = _ler(pdf_escaneado())[0]
    assert not pagina.tem_texto
    assert pagina.imagem_png_b64


def test_pouco_texto_com_figura_grande_vira_imagem():
    pagina = _ler(pdf_escaneado(legenda="MESAS PAG. 244 119 - tabela de bases"))[0]
    assert pagina.imagem_png_b64
    assert not pagina.tem_texto  # o texto solto não serve para conferir o que a IA leu na imagem


def test_pouco_texto_com_figura_pequena_fica_texto():
    pagina = _ler(pdf_escaneado(legenda="MESAS PAG. 244 119 - tabela de bases", escala=0.25))[0]
    assert pagina.imagem_png_b64 is None
    assert pagina.tem_texto


def test_pagina_em_branco_e_marcada():
    assert [p.em_branco for p in _ler(pdf_em_branco(2))] == [True, True]
    assert not _ler(pdf_escaneado())[0].em_branco
    assert not _ler(pdf_linhas())[0].em_branco


def test_recusa_senha():
    with pytest.raises(Recusado, match="protegido por senha. Envie uma versão sem senha"):
        _ler(pdf_senha())


def test_recusa_paginas_demais(monkeypatch):
    monkeypatch.setattr(config, "LIMITE_PAGINAS", 2)
    with pytest.raises(Recusado, match="O PDF tem mais de 2 páginas, o limite deste sistema"):
        _ler(pdf_paginas(3))


def test_tempo_limite(monkeypatch):
    monkeypatch.setattr(config, "TEMPO_LEITURA_S", 0.01)
    monkeypatch.setattr(config, "TEMPO_POR_PAGINA_S", 0)
    with pytest.raises(Recusado, match="passou do tempo limite. Envie uma versão mais leve"):
        _ler(pdf_linhas())


def test_corrompido():
    with pytest.raises(Recusado, match="O arquivo está danificado. Envie de novo"):
        _ler(b"%PDF-1.4\nisto nao e um pdf de verdade")


def test_saida_corrompida_do_filho_e_recusada(monkeypatch):
    class Saida:
        returncode, stdout = 0, b"{nao e json"

    monkeypatch.setattr("extrator.leitura.subprocess.run", lambda *a, **k: Saida())
    with pytest.raises(Recusado, match="O arquivo está danificado. Envie de novo"):
        _ler(pdf_linhas())


def test_teto_de_leitura_cobre_o_limite_de_paginas(monkeypatch):
    from extrator.leitura import teto_leitura
    monkeypatch.setattr(config, "TEMPO_LEITURA_S", 60)
    monkeypatch.setattr(config, "TEMPO_POR_PAGINA_S", 2)
    monkeypatch.setattr(config, "LIMITE_PAGINAS", 300)
    assert teto_leitura() == 660


def test_prazo_por_pagina_estoura_dentro_do_processo_de_leitura(monkeypatch):
    monkeypatch.setattr(config, "TEMPO_LEITURA_S", 60)
    monkeypatch.setattr(config, "TEMPO_POR_PAGINA_S", -0.29995)  # 200 páginas: prazo total ~0,01 s
    monkeypatch.setattr(leitura, "teto_leitura", lambda: 60)  # o pai espera: quem encerra é o filho
    with pytest.raises(Recusado, match="passou do tempo limite"):
        _ler(pdf_paginas(200))


def test_texto_desenhado_duas_vezes_sai_uma_vez():
    pagina = _ler(pdf_sobreposto(dobrado=True))[0]
    assert "LC-01" in pagina.texto and "168,90" in pagina.texto and "LLCC" not in pagina.texto
    assert pagina.imagem_png_b64 is None and not pagina.texto_sobreposto


def test_numeros_sobrepostos_mandam_a_pagina_como_imagem():
    pagina = _ler(pdf_sobreposto())[0]
    assert pagina.texto_sobreposto and pagina.imagem_png_b64

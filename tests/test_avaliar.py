from decimal import Decimal

import avaliar
from extrator.modelos import Linha
from fabrica.pdfs import ITENS, pdf_linhas

GABARITO = [("Painel", "15 mm", Decimal("189.90")), ("Painel", "18 mm", Decimal("214.50")),
            ("Cola", "", Decimal("32.00"))]


def _l(produto, variacao, preco, status="OK"):
    return Linha(fornecedor="F", produto=produto, variacao=variacao, preco=Decimal(preco), preco_texto=preco,
                 pagina=1, arquivo="a.pdf", status=status)


def test_comparar_conta_cada_tipo_de_resultado():
    linhas = [
        _l("Painel 15 mm", None, "189.90"),         # certa, achada juntando produto e variação
        _l("Painel", "18 mm", "241.50"),            # preço errado com OK: erro silencioso
        _l("Inventado", None, "9.99", "CONFERIR"),  # a mais, mas marcada: não é silencioso
    ]
    c = avaliar.comparar(linhas, GABARITO)
    assert (c["certas"], c["preco_errado"], c["a_mais"], c["faltando"], c["erro_silencioso"]) == (1, 1, 1, 1, 1)


def test_avaliar_pasta_com_gabarito(tmp_path, ctx):
    (tmp_path / "t.pdf").write_bytes(pdf_linhas())
    linhas_csv = "".join(f"{p};{v};{str(preco).replace('.', ',')}\n" for _, p, v, _, preco in ITENS)
    (tmp_path / "t.gabarito.csv").write_text("produto;variacao;preco\n" + linhas_csv, encoding="utf-8")
    linhas = avaliar.avaliar(tmp_path, ctx)
    assert linhas[0]["certas"] == 4 and linhas[0]["erro_silencioso"] == 0
    destino = avaliar.escrever_relatorio(linhas, tmp_path / "rel", "claude-sonnet-5-5")
    assert "| t.pdf |" in destino.read_text(encoding="utf-8")


def test_avaliar_sem_gabarito_mede_so_custo_e_conferencia(tmp_path, ctx):
    (tmp_path / "t.pdf").write_bytes(pdf_linhas())
    linha = avaliar.avaliar(tmp_path, ctx)[0]
    assert linha["certas"] is None and linha["linhas"] == 4

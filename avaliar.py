"""Mede o extrator numa pasta de PDFs.

Uso: .venv/Scripts/python avaliar.py <pasta> [--modelo claude-haiku-5-5] [--saida relatorios]

Cada <nome>.pdf pode ter ao lado um <nome>.gabarito.csv (produto;variacao;preco, preço em
formato brasileiro). Roda numa base e numa pasta de mapas temporárias, então a medição não
mexe na base real.
"""

import argparse
import csv
import tempfile
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

from extrator import config
from extrator.aprendizado import MapaStore
from extrator.base import Base
from extrator.modelos import Linha
from extrator.normalizar import converter_preco, texto
from extrator.processar import Contexto, processar_arquivo

METRICAS = ["esperadas", "certas", "preco_errado", "faltando", "a_mais", "erro_silencioso"]
CAMPOS = ["arquivo", "caminho", *METRICAS, "linhas", "para_conferir", "pct_conferir",
          "tokens_entrada", "tokens_saida", "custo_usd", "segundos", "alertas"]


def ler_gabarito(caminho: Path) -> list[tuple[str, str, Decimal]]:
    with caminho.open(encoding="utf-8-sig", newline="") as f:
        return [(l["produto"], l.get("variacao") or "", converter_preco(l["preco"], "br"))
                for l in csv.DictReader(f, delimiter=";")]


def comparar(linhas: list[Linha], gabarito: list[tuple[str, str, Decimal]]) -> Counter:
    esperado = {(texto(p), texto(v)): preco for p, v, preco in gabarito}
    por_junto = {texto(f"{p} {v}"): (texto(p), texto(v)) for p, v, _ in gabarito}
    achados, c = set(), Counter()
    for linha in linhas:
        k = (texto(linha.produto), texto(linha.variacao))
        if k not in esperado:
            k = por_junto.get(texto(f"{linha.produto} {linha.variacao or ''}"), k)
        if k in esperado and k not in achados:
            achados.add(k)
            if linha.preco == esperado[k]:
                c["certas"] += 1
            else:
                c["preco_errado"] += 1
                c["erro_silencioso"] += linha.status == "OK"
        else:
            c["a_mais"] += 1
            c["erro_silencioso"] += linha.status == "OK"
    c["faltando"] = len(esperado) - len(achados)
    c["esperadas"] = len(esperado)
    return c


def avaliar(pasta: Path, ctx: Contexto) -> list[dict]:
    saida = []
    for pdf in sorted(Path(pasta).glob("*.pdf")):
        inicio = time.perf_counter()
        r = processar_arquivo(pdf.name, pdf.read_bytes(), ctx)
        segundos = time.perf_counter() - inicio
        gabarito = pdf.with_name(pdf.stem + ".gabarito.csv")
        c = comparar(r.linhas, ler_gabarito(gabarito)) if gabarito.exists() else None
        saida.append({
            "arquivo": pdf.name,
            "caminho": r.caminho if r.caminho != "recusado" else f"recusado: {r.recusa}",
            **{m: (c[m] if c is not None else None) for m in METRICAS},
            "linhas": len(r.linhas),
            "para_conferir": r.para_conferir,
            "pct_conferir": round(100 * r.para_conferir / len(r.linhas), 1) if r.linhas else 0.0,
            "tokens_entrada": r.tokens_entrada,
            "tokens_saida": r.tokens_saida,
            "custo_usd": r.custo_usd,
            "segundos": round(segundos, 1),
            "alertas": "; ".join(r.alertas),
        })
    return saida


def _fmt(valor) -> str:
    return "-" if valor is None else str(valor)


def escrever_relatorio(linhas: list[dict], pasta_saida: Path, modelo: str) -> Path:
    pasta_saida = Path(pasta_saida)
    pasta_saida.mkdir(parents=True, exist_ok=True)
    with (pasta_saida / "relatorio.csv").open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=CAMPOS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(linhas)

    total = {k: sum(l[k] or 0 for l in linhas) for k in [*METRICAS, "linhas", "para_conferir"]}
    custo = sum((l["custo_usd"] or Decimal(0) for l in linhas), Decimal(0))
    pct = round(100 * total["para_conferir"] / total["linhas"], 1) if total["linhas"] else 0.0
    md = [
        f"# Medição do extrator ({modelo})", "",
        "| Arquivo | Caminho | Esperadas | Certas | Preço errado | Faltando | A mais | Erro silencioso | "
        "% conferir | Custo US$ | Tempo s |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for l in linhas:
        custo_linha = round(l["custo_usd"], 4) if l["custo_usd"] is not None else None
        md.append(f"| {l['arquivo']} | {l['caminho']} | {_fmt(l['esperadas'])} | {_fmt(l['certas'])} | "
                  f"{_fmt(l['preco_errado'])} | {_fmt(l['faltando'])} | {_fmt(l['a_mais'])} | "
                  f"{_fmt(l['erro_silencioso'])} | {l['pct_conferir']} | {_fmt(custo_linha)} | {l['segundos']} |")
    md.append(f"| **Total** | | {total['esperadas']} | {total['certas']} | {total['preco_errado']} | "
              f"{total['faltando']} | {total['a_mais']} | {total['erro_silencioso']} | {pct} | "
              f"{round(custo, 4)} | |")
    destino = pasta_saida / "relatorio.md"
    destino.write_text("\n".join(md) + "\n", encoding="utf-8")
    return destino


def main(argv: list[str] | None = None) -> None:
    config.carregar_env()
    parser = argparse.ArgumentParser(description="Mede o extrator numa pasta de PDFs.")
    parser.add_argument("pasta", type=Path)
    parser.add_argument("--modelo", default=None)
    parser.add_argument("--saida", type=Path, default=Path("relatorios"))
    args = parser.parse_args(argv)

    import anthropic

    from extrator.ia import ExtratorIA
    ia = ExtratorIA(anthropic.Anthropic(), args.modelo)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = Base(Path(tmp) / "base.sqlite")
        try:
            linhas = avaliar(args.pasta, Contexto(base, MapaStore(Path(tmp) / "mapas"), ia))
        finally:
            base.fechar()
    destino = escrever_relatorio(linhas, args.saida / f"{args.pasta.name}-{ia.modelo}", ia.modelo)
    print(f"relatório: {destino}")


if __name__ == "__main__":
    main()

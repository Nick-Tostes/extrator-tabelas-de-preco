"""Demonstração do mapa aprendido: 5 versões do mesmo layout, com a API real.

A 1ª versão cria o mapa, da 2ª à 4ª o mapa roda junto com a IA e cada concordância aprovada
conta; com 3 concordâncias ele é promovido e a 5ª versão sai pelo mapa, sem IA e sem custo.

Rodar da raiz do projeto: .venv/Scripts/python apresentacao/demo_mapa.py
Base e mapas ficam numa pasta temporária: nada da demonstração fica no projeto.
"""

import sys
import tempfile
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import anthropic

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))  # a fábrica de PDFs dos testes

from extrator import config  # noqa: E402
from extrator.aprendizado import MapaStore  # noqa: E402
from extrator.base import Base  # noqa: E402
from extrator.ia import ExtratorIA  # noqa: E402
from extrator.processar import Contexto, aprovar, processar_arquivo  # noqa: E402
from fabrica.pdfs import ITENS, pdf_linhas  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    config.carregar_env(RAIZ / ".env")
    with tempfile.TemporaryDirectory() as pasta:
        base = Base(Path(pasta) / "base.sqlite")
        ctx = Contexto(base, MapaStore(Path(pasta) / "mapas"), ExtratorIA(anthropic.Anthropic()))
        total = Decimal("0")
        agora = datetime.now().replace(microsecond=0)
        print("versão | caminho  | mapa, antes de aprovar | linhas | conferir | custo (US$)")
        for i in range(5):
            itens = [(c, p, v, u, preco + i) for c, p, v, u, preco in ITENS]
            r = processar_arquivo(f"tabela-v{i + 1}.pdf", pdf_linhas(itens, vigencia=f"0{i + 1}/01/2027"), ctx,
                                  agora + timedelta(minutes=i))
            aprovar(r.sha256, ctx, agora + timedelta(minutes=i))
            custo = r.custo_usd or Decimal("0")
            total += custo
            print(f"{i + 1:>6} | {r.caminho:<8} | {r.estado_mapa or '-':<22} | {len(r.linhas):>6} | "
                  f"{r.para_conferir:>8} | {custo:.4f}")
            for alerta in r.alertas:
                print(f"         alerta: {alerta}")
        print(f"custo total: US$ {total:.4f}")
        base.fechar()


if __name__ == "__main__":
    main()

"""Linha de comando: processar, aprovar, exportar-base."""

import argparse
import hashlib
import os
import sys
from pathlib import Path

from extrator import config
from extrator.aprendizado import MapaStore
from extrator.base import Base
from extrator.modelos import ResultadoArquivo
from extrator.planilha import aviso_repetido, escrever_base, escrever_planilha, ler_revisao
from extrator.processar import Contexto, aprovar, processar_arquivo


def _contexto(com_ia: bool = True) -> Contexto:
    ia = None
    if com_ia and os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic

        from extrator.ia import ExtratorIA
        ia = ExtratorIA(anthropic.Anthropic())
    base = Base(Path(os.environ.get("EXTRATOR_BASE", "base")) / "precos.sqlite")
    return Contexto(base, MapaStore(Path(os.environ.get("EXTRATOR_MAPAS", "mapas"))), ia)


def resumo(r: ResultadoArquivo) -> str:
    if r.caminho == "recusado":
        return f"{r.arquivo}: recusado ({r.recusa})"
    custo = f"US$ {r.custo_usd:.4f}" if r.custo_usd is not None else "custo não estimado"
    if r.repetido:
        return f"{r.arquivo}: {aviso_repetido(r)}"
    return (f"{r.arquivo}: {len(r.linhas)} linhas, {r.para_conferir} para conferir, "
            f"caminho {r.caminho}, {custo}, mapa {r.estado_mapa or '-'}")


def _processar(args) -> None:
    ctx = _contexto()
    resultados = []
    for caminho in args.pdfs:
        r = processar_arquivo(caminho.name, caminho.read_bytes(), ctx)
        resultados.append(r)
        print(resumo(r))
        for alerta in r.alertas:
            print(f"  alerta: {alerta}")
    escrever_planilha(args.saida, resultados)
    print(f"planilha: {args.saida}")


def _aprovar(args) -> None:
    ctx = _contexto(com_ia=False)
    revisada = ler_revisao(args.planilha) if args.planilha else None
    for caminho in args.pdfs:
        sha = hashlib.sha256(caminho.read_bytes()).hexdigest()
        guardado = ctx.base.buscar(sha=sha)
        if guardado is None:
            print(f"{caminho.name}: não encontrado; processe antes de aprovar")
            continue
        revisao = None
        if revisada is not None:
            revisao = revisada.get(guardado.arquivo)
            if revisao is None:
                print(f"{caminho.name}: não está na planilha revisada; nada gravado")
                continue
        try:
            r = aprovar(sha, ctx, revisao=revisao)
        except ValueError as erro:
            print(f"{caminho.name}: {erro}")
            continue
        print(f"{caminho.name}: aprovado ({r.contagem('novo')} novos, {r.contagem('alterado')} alterados, "
              f"{r.contagem('conflito')} conflitos não gravados)")


def _exportar(args) -> None:
    ctx = _contexto(com_ia=False)
    linhas = ctx.base.vigentes()
    escrever_base(args.saida, linhas)
    print(f"base: {len(linhas)} preços em {args.saida}")


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    config.carregar_env()
    parser = argparse.ArgumentParser(prog="extrator", description="Lê tabelas de preço em PDF e gera planilha.")
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("processar", help="lê os PDFs e gera a planilha")
    p.add_argument("pdfs", nargs="+", type=Path)
    p.add_argument("--saida", type=Path, default=Path("saida/planilha.xlsx"))
    p.set_defaults(func=_processar)

    a = sub.add_parser("aprovar", help="grava na base os PDFs já conferidos")
    a.add_argument("pdfs", nargs="+", type=Path)
    a.add_argument("--planilha", type=Path, help="planilha revisada: vale o Status e o Preço que a pessoa deixou")
    a.set_defaults(func=_aprovar)

    e = sub.add_parser("exportar-base", help="planilha com os preços vigentes da base")
    e.add_argument("--saida", type=Path, default=Path("saida/base.xlsx"))
    e.set_defaults(func=_exportar)

    args = parser.parse_args(argv)
    args.func(args)

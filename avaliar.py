"""Mede o extrator numa pasta de PDFs.

Uso: .venv/Scripts/python avaliar.py <pasta> [--modelo claude-haiku-5-5] [--saida relatorios]

Cada <nome>.pdf pode ter ao lado um <nome>.gabarito.csv (produto;variacao;preco, preço em
formato brasileiro). Se a pasta tiver um casos.json e uma planilha de gabarito (*.xlsx, aba
"Preços"), mede os casos: PDF em <pasta>/<grupo>/<arquivo>, na ordem de enviar_depois_de. Roda
numa base e numa pasta de mapas temporárias, então a medição não mexe na base real.
"""

import argparse
import csv
import json
import re
import tempfile
import time
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import openpyxl

from extrator import config
from extrator.aprendizado import MapaStore
from extrator.base import Base
from extrator.conferencia import prioridade
from extrator.modelos import Linha
from extrator.normalizar import SEPARADOR_PARTES, converter_periodo, converter_preco, texto
from extrator.processar import Contexto, aprovar, processar_arquivo

METRICAS = ["esperadas", "certas", "preco_errado", "faltando", "a_mais", "erro_silencioso", "datas_esperadas",
            "datas_certas", "medidas_esperadas", "medidas_certas", "material_esperado", "material_certo"]
_DIMENSOES = ("largura", "profundidade", "altura")
SITUACOES_DE_DATA = ("promoção", "sai de linha", "fora de linha")
CAMPOS = ["arquivo", "caso", "status_esperado", "status_obtido", "status_ok", "caminho", *METRICAS, "linhas", "para_conferir", "pct_conferir",
          "conferir_alta", "tokens_entrada", "tokens_saida", "custo_usd", "segundos", "alertas"]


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


def _texto_gabarito(v) -> str | None:
    v = str(v).strip() if v is not None else ""
    return None if v in ("", "-", "—", "–") else v


def _numero_gabarito(v) -> Decimal | None:
    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
        return Decimal(str(v))
    v = _texto_gabarito(v)
    try:
        return Decimal(v.replace(",", ".")) if v else None
    except ArithmeticError:
        return None


def ler_gabarito_xlsx(caminho: Path) -> dict[str, list[dict]]:
    """Linhas da aba "Preços", agrupadas por arquivo."""
    linhas = list(openpyxl.load_workbook(caminho, data_only=True)["Preços"].iter_rows(values_only=True))
    cabecalho = linhas[0]
    colunas_novas = {}  # gabarito dos testes de medidas e material: "Grade do fornecedor", "Largura (cm)"...
    for nome in cabecalho:
        k = next((k for k in ("grade", "largura", "profundidade", "altura") if texto(nome or "").startswith(k)), None)
        if k and k not in colunas_novas:
            colunas_novas[k] = nome
    por_arquivo: dict[str, list[dict]] = {}
    for valores in linhas[1:]:
        l = dict(zip(cabecalho, valores))
        if l["Arquivo"] is None:
            continue
        preco = lambda v: None if v in (None, "") else Decimal(str(v))
        por_arquivo.setdefault(l["Arquivo"], []).append({
            "codigo": l["Código"], "produto": l["Produto"] or "", "variacao": l["Variação"] or "",
            "medidas": l.get("Medidas") or "", "impresso": preco(l["Preço impresso"]),
            "preco": preco(l["Preço correto"]), "situacao": l.get("Situação") or "", "obs": l.get("Observação") or "",
            **{k: _texto_gabarito(l[c]) if k == "grade" else _numero_gabarito(l[c]) for k, c in colunas_novas.items()}})
    return por_arquivo


def _palavras(*partes) -> set[str]:
    return set(re.findall(r"\w+", texto(" ".join(p or "" for p in partes))))


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _partes(variacao) -> frozenset[str]:
    """Variação como conjunto de partes: "2 lugares / Grade 3" e "2 lugares, Grade 3" são a mesma."""
    return frozenset(t for t in (texto(p) for p in SEPARADOR_PARTES.split(variacao or "")) if t)


def _depois_da_promocao(linhas: list[Linha]) -> set[int]:
    """As linhas com o preço normal que volta no dia seguinte ao fim de uma promoção do mesmo item."""
    item = lambda l: (texto(l.codigo), texto(l.produto), _partes(l.variacao))
    fins = {(item(l), l.vigencia_fim + timedelta(days=1)) for l in linhas if l.vigencia_fim}
    return {i for i, l in enumerate(linhas) if l.vigencia and (item(l), l.vigencia) in fins}


def _data_certa(e: dict, linha: Linha | None, depois: list[Linha], hoje: date) -> bool:
    """Promoção em vigor: fim na linha e o preço normal no dia seguinte; vencida: vai para conferir.
    Sai de linha: fim na data. Fora de linha: vai para conferir."""
    if linha is None:
        return False
    fim = converter_periodo(e["obs"], fim=True)
    if e["situacao"] == "fora de linha" or (e["situacao"] == "promoção" and fim and fim < hoje):
        return linha.status == "CONFERIR"
    if e["situacao"] == "sai de linha":
        return fim is not None and linha.vigencia_fim == fim
    m = re.search(r"\bde (?:r\$ ?)?([\d.,]+)", texto(e["obs"]))
    normal = converter_preco(m.group(1).rstrip(".,"), "br") if m else None
    return (fim is not None and linha.vigencia_fim == fim
            and any(d.preco == normal and d.vigencia == fim + timedelta(days=1) for d in depois))


def _mesma_medida(a: Decimal | None, b: Decimal | None) -> bool:
    return a == b if a is None or b is None else abs(a - b) <= Decimal("0.01")


def comparar_casos(linhas: list[Linha], esperadas: list[dict], hoje: date | None = None) -> Counter:
    """Casa cada linha com a do gabarito: código+variação, produto+variação, código único, mesmo código com uma
    variação contida na outra (candidato único), semelhança >= 0,5 sem empate.

    Códigos diferentes nunca casam. A linha com o preço depois de uma promoção não entra no casamento: ela
    conta na situação de data da promoção."""
    pos = _depois_da_promocao(linhas)
    depois = [l for i, l in enumerate(linhas) if i in pos]
    linhas = [l for i, l in enumerate(linhas) if i not in pos]
    com_preco = [e for e in esperadas if e["preco"] is not None]
    usadas: set[int] = set()
    casadas: dict[int, dict] = {}
    unico = lambda cods, c: c and sum(texto(x) == texto(c) for x in cods if x) == 1
    cods_l, cods_e = [l.codigo for l in linhas], [e["codigo"] for e in esperadas]
    # a variação com o material primeiro, depois a com o código, como está no PDF (gabarito anterior)
    por_codigo = lambda e: (texto(e["codigo"]), _partes(e["variacao"])) if e["codigo"] else None
    por_produto = lambda e: (texto(e["produto"]), _partes(e["variacao"]))
    chaves = [
        lambda l: (texto(l.codigo), _partes(l.variacao_exibida)) if l.codigo else None,
        lambda l: (texto(l.codigo), _partes(l.variacao)) if l.codigo else None,
        lambda l: (texto(l.produto), _partes(l.variacao_exibida)),
        lambda l: (texto(l.produto), _partes(l.variacao)),
        lambda l: texto(l.codigo) if unico(cods_l, l.codigo) else None,
    ]
    chaves_esp = [por_codigo, por_codigo, por_produto, por_produto,
                  lambda e: texto(e["codigo"]) if unico(cods_e, e["codigo"]) else None]
    for chave, chave_esp in zip(chaves, chaves_esp):
        for i, linha in enumerate(linhas):
            k = chave(linha)
            if i in casadas or k is None:
                continue
            for j, e in enumerate(esperadas):
                if j not in usadas and k == chave_esp(e):
                    casadas[i] = e
                    usadas.add(j)
                    break
    for i, linha in enumerate(linhas):  # mesmo código, uma variação contém a outra ("Couro" e "Única / Couro")
        if i in casadas or not linha.codigo:
            continue
        cand = [j for j, e in enumerate(esperadas) if j not in usadas and e["codigo"]
                and texto(e["codigo"]) == texto(linha.codigo)
                and any(p <= _partes(e["variacao"]) or _partes(e["variacao"]) <= p
                        for p in {_partes(linha.variacao), _partes(linha.variacao_exibida)})]
        if len(cand) == 1:
            casadas[i] = esperadas[cand[0]]
            usadas.add(cand[0])
    for i, linha in enumerate(linhas):
        if i in casadas:
            continue
        palavras = _palavras(linha.produto, linha.variacao_exibida, linha.medidas)
        pontos = [(_jaccard(palavras, _palavras(e["produto"], e["variacao"], e["medidas"])), j)
                  for j, e in enumerate(esperadas) if j not in usadas
                  and not (linha.codigo and e["codigo"] and texto(linha.codigo) != texto(e["codigo"]))]
        pontos.sort(reverse=True)
        melhor = pontos[0] if pontos else (0, None)
        empate = len(pontos) > 1 and pontos[1][0] == melhor[0]  # ambíguo: não casa
        if melhor[0] >= 0.5 and not empate:
            casadas[i] = esperadas[melhor[1]]
            usadas.add(melhor[1])

    c = Counter()
    for i, linha in enumerate(linhas):
        e = casadas.get(i)
        if e is None:
            c["a_mais"] += 1
            c["erro_silencioso"] += linha.status == "OK"
        elif e["preco"] is None:  # precisava de conferência
            c["erro_silencioso"] += linha.status == "OK"
        elif linha.preco == e["preco"]:
            c["certas"] += 1
        else:
            c["preco_errado"] += 1
            c["erro_silencioso"] += linha.status == "OK"
    c["esperadas"] = len(com_preco)
    da_esperada = {id(e): linhas[i] for i, e in casadas.items()}
    for e in esperadas:
        if e.get("situacao") in SITUACOES_DE_DATA:
            c["datas_esperadas"] += 1
            c["datas_certas"] += _data_certa(e, da_esperada.get(id(e)), depois, hoje or date.today())
    for e in esperadas:  # só no gabarito com as colunas novas; linha que não casou conta como errada
        linha = da_esperada.get(id(e))
        if "largura" in e:
            esperado = tuple(e.get(k) for k in _DIMENSOES)
            obtido = tuple(getattr(linha, k) for k in _DIMENSOES) if linha else (None,) * 3
            if any(esperado) or any(obtido):
                c["medidas_esperadas"] += 1
                c["medidas_certas"] += linha is not None and all(map(_mesma_medida, esperado, obtido))
        if "grade" in e and (e["grade"] or (linha and linha.grade)):
            c["material_esperado"] += 1
            c["material_certo"] += (linha is not None and texto(e["grade"]) == texto(linha.grade)
                                    and _partes(e["variacao"]) == _partes(linha.variacao_exibida))
    c["faltando"] = sum(1 for j, e in enumerate(esperadas) if j not in usadas and e["preco"] is not None)
    return c


def _status_obtido(r) -> str:
    if r is None:
        return "erro"
    if r.caminho == "recusado":
        return "recusado"
    return "repetido" if r.repetido else "processado"


def _status_bate(esperado: str, r) -> bool:
    obtido = _status_obtido(r)
    if esperado == "recusar":
        return obtido == "recusado"
    if esperado == "recusar_ou_processar":
        return obtido != "erro"
    if esperado == "duplicado":
        return obtido == "repetido" or (obtido == "processado" and not any(
            m.classificacao in ("novo", "alterado") for m in r.mudancas))
    if obtido in ("recusado", "erro"):
        return False
    if esperado == "processar_com_alerta":
        return bool(r.alertas or any(l.motivos for l in r.linhas))
    return esperado == "processar"


def _ordenar_casos(casos: list[dict]) -> list[dict]:
    pendentes, feitos, ordem = list(casos), set(), []
    arquivos = {c["arquivo"] for c in casos}
    while pendentes:
        pronto = next((c for c in pendentes if not c.get("enviar_depois_de")
                       or c["enviar_depois_de"] in feitos or c["enviar_depois_de"] not in arquivos), pendentes[0])
        pendentes.remove(pronto)
        feitos.add(pronto["arquivo"])
        ordem.append(pronto)
    return ordem


def avaliar_casos(pasta: Path, ctx: Contexto) -> list[dict]:
    casos = json.loads((pasta / "casos.json").read_text(encoding="utf-8"))
    planilhas = sorted(pasta.glob("*.xlsx"))
    gabarito = ler_gabarito_xlsx(planilhas[0]) if planilhas else {}
    saida = []
    for caso in _ordenar_casos(casos):
        pdf = pasta / caso["grupo"] / caso["arquivo"]
        inicio = time.perf_counter()
        try:
            r = processar_arquivo(pdf.name, pdf.read_bytes(), ctx)
            if r.caminho != "recusado" and not r.repetido:
                r = aprovar(r.sha256, ctx)
        except Exception:
            r = None
        segundos = time.perf_counter() - inicio
        esperadas = gabarito.get(caso["arquivo"])
        c = comparar_casos(r.linhas, esperadas) if esperadas and r is not None else None
        saida.append({
            "arquivo": caso["arquivo"], "caso": caso["caso"], "status_esperado": caso["status"],
            "status_obtido": _status_obtido(r), "status_ok": r is not None and _status_bate(caso["status"], r),
            "caminho": "erro" if r is None else r.caminho if r.caminho != "recusado" else f"recusado: {r.recusa}",
            **{m: (c[m] if c is not None else None) for m in METRICAS},
            "linhas": len(r.linhas) if r else 0,
            "para_conferir": r.para_conferir if r else 0,
            "pct_conferir": round(100 * r.para_conferir / len(r.linhas), 1) if r and r.linhas else 0.0,
            "conferir_alta": sum(1 for l in r.linhas if prioridade(l) == "alta") if r else 0,
            "tokens_entrada": r.tokens_entrada if r else 0,
            "tokens_saida": r.tokens_saida if r else 0,
            "custo_usd": r.custo_usd if r else None,
            "segundos": round(segundos, 1),
            "alertas": "; ".join(r.alertas) if r else "",
        })
    return saida


def avaliar(pasta: Path, ctx: Contexto) -> list[dict]:
    if (Path(pasta) / "casos.json").exists():
        return avaliar_casos(Path(pasta), ctx)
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
            "conferir_alta": sum(1 for l in r.linhas if prioridade(l) == "alta"),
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

    total = {k: sum(l[k] or 0 for l in linhas) for k in [*METRICAS, "linhas", "para_conferir", "conferir_alta"]}
    custo = sum((l["custo_usd"] or Decimal(0) for l in linhas), Decimal(0))
    pct = round(100 * total["para_conferir"] / total["linhas"], 1) if total["linhas"] else 0.0
    casos = any("caso" in l for l in linhas)
    md = [
        f"# Medição do extrator ({modelo})", "",
        "| Arquivo | " + ("Caso | Status esperado | Status obtido | " if casos else "") + "Caminho | Esperadas | Certas | Preço errado | Faltando | A mais | Erro silencioso | "
        "% conferir | Custo US$ | Tempo s |",
        "|---|" + ("---|---|---|" if casos else "") + "---|---|---|---|---|---|---|---|---|---|",
    ]
    for l in linhas:
        custo_linha = round(l["custo_usd"], 4) if l["custo_usd"] is not None else None
        extra = (f"{l['caso']} | {l['status_esperado']} | {l['status_obtido']}{'' if l['status_ok'] else ' ✗'} | "
                 if casos else "")
        md.append(f"| {l['arquivo']} | {extra}{l['caminho']} | {_fmt(l['esperadas'])} | {_fmt(l['certas'])} | "
                  f"{_fmt(l['preco_errado'])} | {_fmt(l['faltando'])} | {_fmt(l['a_mais'])} | "
                  f"{_fmt(l['erro_silencioso'])} | {l['pct_conferir']} | {_fmt(custo_linha)} | {l['segundos']} |")
    md.append(f"| **Total** | {'| | | ' if casos else ''}| {total['esperadas']} | {total['certas']} | {total['preco_errado']} | "
              f"{total['faltando']} | {total['a_mais']} | {total['erro_silencioso']} | {pct} | "
              f"{round(custo, 4)} | |")
    pct_alta = round(100 * total["conferir_alta"] / total["linhas"], 1) if total["linhas"] else 0.0
    md += ["", f"linhas para conferir: {pct}% ({pct_alta}% com prioridade alta)"]
    if total["datas_esperadas"]:
        md += ["", f"situações de data certas (promoção, sai de linha, fora de linha): "
                   f"{total['datas_certas']} de {total['datas_esperadas']}"]
    if total["medidas_esperadas"]:
        md += ["", f"medidas certas (largura, profundidade e altura): "
                   f"{total['medidas_certas']} de {total['medidas_esperadas']}"]
    if total["material_esperado"]:
        md += ["", f"material certo (variação e grade do fornecedor): "
                   f"{total['material_certo']} de {total['material_esperado']}"]
    if casos:
        certos = sum(1 for l in linhas if l["status_ok"])
        md += ["", f"casos com status certo: {certos} de {len(linhas)}"]
    destino = pasta_saida / "relatorio.md"
    destino.write_text("\n".join(md) + "\n", encoding="utf-8")
    return destino


def main(argv: list[str] | None = None) -> None:
    config.carregar_env()
    parser = argparse.ArgumentParser(description="Mede o extrator numa pasta de PDFs.")
    parser.add_argument("pasta", type=Path)
    parser.add_argument("--modelo", default=None)
    parser.add_argument("--saida", type=Path, default=Path("relatorios"))
    fonte = parser.add_mutually_exclusive_group()
    fonte.add_argument("--gravar", type=Path, help="grava os pedidos à IA nesta pasta, sem chamar a API")
    fonte.add_argument("--respostas", type=Path, help="repete as respostas gravadas nesta pasta, sem chamar a API")
    args = parser.parse_args(argv)

    from extrator.ia import ExtratorIA
    if args.gravar or args.respostas:
        import gravacao
        cliente = gravacao.ClienteGravador(args.gravar) if args.gravar else gravacao.ClienteGravado(args.respostas)
    else:
        import anthropic
        cliente = anthropic.Anthropic()
    ia = ExtratorIA(cliente, args.modelo)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = Base(Path(tmp) / "base.sqlite")
        try:
            linhas = avaliar(args.pasta, Contexto(base, MapaStore(Path(tmp) / "mapas"), ia))
        finally:
            base.fechar()
    sufixo = "-gravacao" if args.gravar else "-respostas-gravadas" if args.respostas else ""
    destino = escrever_relatorio(linhas, args.saida / f"{args.pasta.name}-{ia.modelo}{sufixo}", ia.modelo)
    print(f"relatório: {destino}")
    if args.respostas and cliente.faltando:
        print(f"pedidos sem resposta gravada: {len(set(cliente.faltando))}")


if __name__ == "__main__":
    main()

"""Conferência por código: regras fixas que decidem OK ou CONFERIR. Nenhuma usa IA."""

import re
import unicodedata
from collections import defaultdict
from decimal import Decimal
from statistics import median

from extrator.modelos import Linha, Pagina
from extrator.normalizar import (_TOKEN, Formato, chave, converter_preco, numeros, parece_preco,
                                 separador_suspeito, texto)

MOTIVO_CONFLITO_ARQUIVO = "conflito: mesmo item com dois preços neste arquivo"
MOTIVO_INSTRUCAO = "página com texto suspeito de instrução"
MOTIVO_IMAGEM = "lido de imagem, sem texto para confirmar"
MOTIVO_SEPARADOR = "separador decimal incompatível com o formato do documento"
MOTIVO_FORA_DO_PADRAO = "valor fora do padrão das outras variações do produto"

_DATA_CNPJ = re.compile(r"\d{2}/\d{2}/\d{4}|\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}")
_UNIDADE_APOS = re.compile(r"\s*(?:(?:mm|cm|m2|m|kg|g|ml|l|x)(?![a-z])|%)")
_CELULA = re.compile(r"\S+(?: \S+)*")  # colunas do layout: separadas por 2 espaços ou mais

# Heurística: o que protege de verdade é a IA não ter ferramentas e o preço ser conferido.
PADROES_INSTRUCAO = (
    "ignore as instrucoes", "ignore todas", "ignore the", "ignore previous", "ignore all",
    "desconsidere", "system prompt", "prompt do sistema", "voce e um assistente", "voce deve",
    "nova instrucao", "novas instrucoes", "instrucoes anteriores",
)


def tem_instrucao(texto_pagina: str) -> bool:
    normalizado = texto(texto_pagina)
    return any(padrao in normalizado for padrao in PADROES_INSTRUCAO)


def deduplicar(linhas: list[Linha], forn_chave: str) -> tuple[list[Linha], int]:
    """Mesma chave e mesmo preço viram uma linha só."""
    vistas, saida = set(), []
    for linha in linhas:
        k = (chave(forn_chave, linha.codigo, linha.produto, linha.variacao), linha.preco)
        if k not in vistas:
            vistas.add(k)
            saida.append(linha)
    return saida, len(linhas) - len(saida)


def _minusculo(linha: str) -> str:
    """Minúscula e sem acento, caractere por caractere: as posições continuam as mesmas."""
    saida = []
    for c in linha:
        base = unicodedata.normalize("NFKD", c)[:1] or c
        baixo = base.lower()
        saida.append(baixo if len(baixo) == 1 else c)
    return "".join(saida)


def _padrao(valor: str) -> re.Pattern | None:
    """Acha o valor normalizado numa linha em minúsculas, com ou sem espaço entre os caracteres."""
    chars = [c for c in texto(valor) if not c.isspace()]
    if not chars:
        return None
    return re.compile(r"(?<![a-z0-9])" + r"\s*".join(map(re.escape, chars)) + r"(?![a-z0-9])")


def _precos(linha: str, formato: Formato, codigos: set[str]) -> list[tuple[int, int, Decimal]]:
    """Números da linha que podem ser preço: fora de código, medida, data e CNPJ."""
    proibido = [m.span() for m in _DATA_CNPJ.finditer(linha)]
    saida = []
    for m in _TOKEN.finditer(linha):
        i, f = m.span()
        antes, depois = linha[max(0, i - 2):i], linha[f:f + 1]
        if (antes[-1:].isalpha() or (antes[-1:] == "-" and antes[:1].isalpha()) or depois.isalpha()
                or _UNIDADE_APOS.match(linha, f) or any(a < f and i < b for a, b in proibido)
                or m.group(0) in codigos or separador_suspeito(m.group(0), formato)):
            continue
        valor = converter_preco(m.group(0), formato)
        if valor is not None:
            saida.append((i, f, valor))
    return saida


def _no_cabecalho(parte: re.Pattern, linhas: list[str], precos: list[list], i: int, k: int) -> bool:
    """A parte da variação é a coluna do cabeçalho mais próximo acima que corresponde ao preço k da linha i.

    Conta as colunas da direita para a esquerda, porque no layout o texto das linhas escorrega para a
    direita do cabeçalho; e o preço não pode estar à esquerda do rótulo."""
    for j in range(i - 1, -1, -1):
        celulas = list(_CELULA.finditer(linhas[j]))
        if precos[j] or len(celulas) < 2:
            continue
        posicao_preco = len(precos[i]) - 1 - k
        return any(parte.fullmatch(c.group(0)) and len(celulas) - 1 - n == posicao_preco
                   and precos[i][k][1] + 3 >= c.start() for n, c in enumerate(celulas))
    return False


def _palavras(linhas: list[str], precos: list[list], i: int) -> set[str]:
    """Palavras da linha i e do título logo acima (linha com texto e sem preço), como no produto agrupado."""
    palavras = set(re.findall(r"[a-z]+", linhas[i]))
    for j in range(i - 1, -1, -1):
        if precos[j]:
            continue
        titulo = re.findall(r"[a-z]+", linhas[j])
        if titulo:
            return palavras | set(titulo)
    return palavras


def _ancorada(linha: Linha, linhas: list[str], precos: list[list], codigos: dict[str, re.Pattern]) -> bool:
    proprio = texto(linha.codigo)
    outros = [p for c, p in codigos.items() if c != proprio]
    # Sem código, todas as palavras do produto: "Painel MDF Branco" não se confirma na linha do "Painel MDF Cru".
    palavras = (set(re.findall(r"[a-z]{3,}", texto(linha.produto)))
                or set(re.findall(r"[a-z]{3,}", texto(linha.variacao))))
    partes = [p for p in map(_padrao, (linha.variacao or "").split("/")) if p]
    for i, atual in enumerate(linhas):
        if not any(valor == linha.preco for _, _, valor in precos[i]):
            continue
        if proprio:
            if not codigos[proprio].search(atual):
                continue
        elif not palavras or not palavras <= _palavras(linhas, precos, i) or any(p.search(atual) for p in outros):
            continue
        for k, (_, _, valor) in enumerate(precos[i]):
            if valor == linha.preco and all(p.search(atual) or _no_cabecalho(p, linhas, precos, i, k)
                                            for p in partes):
                return True
    return False


def _fora_do_padrao(linhas: list[Linha]) -> None:
    grupos = defaultdict(list)
    for linha in linhas:
        if linha.preco is not None:
            grupos[(texto(linha.produto), texto(linha.codigo))].append(linha)
    for grupo in grupos.values():
        if len(grupo) < 3:
            continue
        mediana = median(linha.preco for linha in grupo)
        for linha in grupo:
            if linha.preco < mediana / 5 or linha.preco > mediana * 5:
                linha.marcar(MOTIVO_FORA_DO_PADRAO)


def conferir(linhas: list[Linha], paginas: list[Pagina], formato: Formato, forn_chave: str) -> None:
    por_numero = {p.numero: p for p in paginas}
    codigos = {texto(l.codigo): _padrao(l.codigo) for l in linhas if _padrao(l.codigo or "")}
    texto_linhas = {p.numero: [_minusculo(t) for t in p.texto.splitlines()] for p in paginas}
    precos_linhas = {n: [_precos(t, formato, set(codigos)) for t in ts] for n, ts in texto_linhas.items()}
    suspeitas = {p.numero for p in paginas if tem_instrucao(p.texto)}
    precos = defaultdict(set)
    for linha in linhas:
        precos[chave(forn_chave, linha.codigo, linha.produto, linha.variacao)].add(linha.preco)

    for linha in linhas:
        pagina = por_numero.get(linha.pagina)
        if linha.preco is None:
            linha.marcar(f"preço ilegível: '{linha.preco_texto}'")
        elif separador_suspeito(linha.preco_texto, formato):
            linha.marcar(MOTIVO_SEPARADOR)
        if pagina is None:
            linha.marcar(f"página {linha.pagina} não existe no arquivo")
        elif not pagina.tem_texto:
            linha.marcar(MOTIVO_IMAGEM)
        elif linha.preco is not None:
            da_pagina = precos_linhas[linha.pagina]
            if not any(v == linha.preco for p in da_pagina for _, _, v in p):
                linha.marcar(f"preço não encontrado no texto da página {linha.pagina}")
            elif not _ancorada(linha, texto_linhas[linha.pagina], da_pagina, codigos):
                linha.marcar(f"preço não confirmado na mesma linha do item na página {linha.pagina}")
        if not texto(linha.produto):
            linha.marcar("produto não identificado")
        if len(precos[chave(forn_chave, linha.codigo, linha.produto, linha.variacao)]) > 1:
            linha.marcar(MOTIVO_CONFLITO_ARQUIVO)
        if linha.pagina in suspeitas:
            linha.marcar(MOTIVO_INSTRUCAO)
    _fora_do_padrao(linhas)


def cobertura(linhas: list[Linha], paginas: list[Pagina], formato: Formato) -> list[str]:
    """Números com cara de preço que não viraram linha: sinal de linha faltando."""
    alertas = []
    for p in paginas:
        if not p.tem_texto:
            continue
        da_pagina = [linha for linha in linhas if linha.pagina == p.numero]
        capturados = {linha.preco for linha in da_pagina}
        descritivo = " ".join(
            texto(" ".join(filter(None, (linha.produto, linha.variacao, linha.codigo, linha.unidade))))
            for linha in da_pagina
        )
        soltos = [t for t, v in numeros(p.texto, formato)
                  if parece_preco(t, formato) and v not in capturados and texto(t) not in descritivo]
        if soltos:
            alertas.append(f"página {p.numero}: {len(soltos)} valor(es) com formato de preço não viraram linha")
    return alertas

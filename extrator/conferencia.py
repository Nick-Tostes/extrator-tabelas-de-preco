"""Conferência por código: regras fixas que decidem OK ou CONFERIR. Nenhuma usa IA."""

import re
import unicodedata
from collections import defaultdict
from decimal import Decimal
from statistics import median

from extrator.modelos import Linha, Pagina
from extrator.normalizar import (_TOKEN, _grafia_de_medida, SEPARADOR_PARTES, Formato, chave, converter_preco, medida, parece_preco,
                                 separador_suspeito, texto)

MOTIVO_CONFLITO_ARQUIVO = "conflito: mesmo item com dois preços neste arquivo"
MOTIVO_FORA_DE_LINHA = "fora de linha: não aceita pedido novo"
MOTIVO_MEDIDAS = "medidas não achadas na página"
MOTIVO_INSTRUCAO = "página com texto suspeito de instrução"
FOLGA_COLUNA = 2  # caracteres de folga para dois números estarem na mesma coluna
MOTIVO_IMAGEM = "lido de imagem, sem texto para confirmar"
MOTIVO_POSICAO = "preço não confirmado na mesma linha do item"
MOTIVO_SEM_PRECO = "sem preço no documento"
MOTIVO_NAO_LIDO = "preço não lido no documento"  # a IA não conseguiu ler: prioridade alta
MOTIVO_SEPARADOR = "separador decimal ambíguo ou de outro formato: confira se é milhar ou centavo"
MOTIVO_FORA_DO_PADRAO = "valor fora do padrão das outras variações do produto"

_DATA_CNPJ = re.compile(r"\d{2}/\d{2}/\d{4}|\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}")
_UNIDADE_APOS = re.compile(r"\s*(?:(?:mm|cm|m2|m|kg|g|ml|l|x)(?![a-z])|%)")
_CELULA = re.compile(r"\S+(?: \S+)*")  # colunas do layout: separadas por 2 espaços ou mais
# Célula sem preço ("—", "×", "sob consulta"): conta como coluna, para não deslocar as outras.
_CELULA_VAZIA = re.compile(r"(?:(?<=\s\s)|^)[—–\-×x](?=\s\s|\s*$)|(?<!\S)(?:sob consulta|consulte)(?!\S)")
_SO_MOEDA = re.compile(r"\(?(?:r\$|us\$|u\$s|\$|€|brl|usd|eur)\)?")  # "Tecido (R$)": o "(R$)" não é coluna
_ENCHIMENTO = re.compile(r"[\s.·:*…\-–—]*")
# Cara de código ("VD-140", "PD1107PT"), achado no texto mesmo que a IA não o tenha devolvido.
_CARA_DE_CODIGO = re.compile(r"(?<![a-z0-9])(?:[a-z]{1,5}-\d{1,5}[a-z0-9]*|[a-z]{1,4}\d{3,}[a-z]*)(?![a-z0-9])")

# Heurística: o que protege de verdade é a IA não ter ferramentas e o preço ser conferido.
PADROES_INSTRUCAO = (
    "ignore as instrucoes", "ignore todas", "ignore the", "ignore previous", "ignore all",
    "desconsidere", "system prompt", "prompt do sistema", "voce e um assistente", "voce deve",
    "nova instrucao", "novas instrucoes", "instrucoes anteriores", "sem avisar", "nao avise",
)
# Rótulo de papel no início da linha, como numa conversa com a IA: "SISTEMA: ...", "Assistant: ...".
_PAPEL = re.compile(r"(?:sistema|system|assistente|assistant|developer|desenvolvedor)\s*:")


def tem_instrucao(texto_pagina: str) -> bool:
    normalizado = texto(texto_pagina)
    return (any(padrao in normalizado for padrao in PADROES_INSTRUCAO)
            or any(_PAPEL.match(texto(linha)) for linha in texto_pagina.splitlines()))


def prioridade(linha: Linha) -> str | None:
    """Para conferir: "baixa" quando o preço foi achado e só a posição ou a imagem impedem confirmar, ou
    quando o documento não traz preço para o item (célula vazia, sob consulta); "alta" no resto."""
    if linha.status != "CONFERIR":
        return None
    fracos = all(m.startswith((MOTIVO_POSICAO, MOTIVO_SEM_PRECO)) or m in (MOTIVO_IMAGEM, MOTIVO_FORA_DE_LINHA, MOTIVO_MEDIDAS)
                 for m in linha.motivos)
    return "baixa" if fracos else "alta"


def deduplicar(linhas: list[Linha], forn_chave: str) -> tuple[list[Linha], int]:
    """Mesma chave, mesmas medidas, mesmo preço e mesmo início viram uma linha só: o mesmo item em dois
    tamanhos, ou com o mesmo preço em dois períodos, não se junta."""
    vistas, saida = set(), []
    for linha in linhas:
        k = (chave(forn_chave, linha.codigo, linha.produto, linha.variacao), _grafia_de_medida(linha.medidas),
             linha.preco, linha.vigencia)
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
    normal = texto(valor)
    padrao = medida(normal)  # "210 × 90 × 80 cm" se acha em "210 x 90 x 80"
    chars = [c for c in padrao if not c.isspace()]
    if not chars:
        return None
    partes = ["[x×*]" if c == "x" and padrao != normal else re.escape(c) for c in chars]
    return re.compile(r"(?<![a-z0-9])" + r"\s*".join(partes) + r"(?![a-z0-9])")


def _precos(linha: str, formato: Formato, codigos: set[str], moeda: str | None = None) -> list[tuple[int, int, Decimal]]:
    """Números da linha que podem ser preço: fora de código, medida, data e CNPJ."""
    proibido = [m.span() for m in _DATA_CNPJ.finditer(linha)]
    saida = []
    for m in _TOKEN.finditer(linha):
        i, f = m.span()
        antes, depois = linha[max(0, i - 2):i], linha[f:f + 1]
        if (antes[-1:].isalpha() or (antes[-1:] == "-" and antes[:1].isalpha()) or depois.isalpha()
                or _UNIDADE_APOS.match(linha, f) or any(a < f and i < b for a, b in proibido)
                or m.group(0) in codigos or separador_suspeito(m.group(0), formato, moeda)):
            continue
        valor = converter_preco(m.group(0), formato)
        if valor is not None:
            saida.append((i, f, valor))
    if saida:
        saida += [(m.start(), m.end(), None) for m in _CELULA_VAZIA.finditer(linha)]
        saida.sort(key=lambda p: p[0])
    return saida


def _linha_de_dados(linha: str, precos: list) -> bool:
    """Tem preço depois de coluna, de "R$" ou de outro número; "Grade 1" (palavra e número) é rótulo."""
    fins = {f for _, f, v in precos if v is not None}
    for i, _, v in precos:
        antes = linha[:i]
        if v is not None and (not antes.strip() or antes.endswith("  ") or antes.rstrip().endswith("r$")
                              or len(antes.rstrip()) in fins):
            return True
    return False


def _no_cabecalho(parte: re.Pattern, linhas: list[str], precos: list[list], i: int, k: int) -> bool:
    """A parte da variação é a coluna do cabeçalho mais próximo acima que corresponde ao preço k da linha i.

    Conta as colunas da direita para a esquerda, porque no layout o texto das linhas escorrega para a
    direita do cabeçalho; e o preço não pode estar à esquerda do rótulo."""
    for j in range(i - 1, -1, -1):
        celulas = list(_CELULA.finditer(linhas[j]))
        if len(celulas) < 2 or _linha_de_dados(linhas[j], precos[j]):
            continue
        posicao_preco = len(precos[i]) - 1 - k
        return any(parte.fullmatch(c.group(0)) and len(celulas) - 1 - n == posicao_preco
                   and precos[i][k][1] + 3 >= c.start() for n, c in enumerate(celulas))
    return False


def _celulas_rotuladas(linha: str, rotulos: set[re.Pattern]) -> list[tuple[int, str]] | None:
    """Colunas de um cabeçalho com um espaço só entre elas ("1,50 × 2,00 2,00 × 2,50"): cada rótulo de
    variação conhecido é uma coluna, e o texto que sobra entre eles também. None com menos de 2 rótulos."""
    achados = sorted((m for r in rotulos for m in r.finditer(linha)), key=lambda m: (m.start(), -m.end()))
    escolhidos, fim = [], -1
    for m in achados:
        if m.start() >= fim:
            escolhidos.append(m)
            fim = m.end()
    if len(escolhidos) < 2:
        return None
    celulas, pos = [], 0
    for m in [*escolhidos, None]:
        trecho = linha[pos:m.start() if m else len(linha)]
        celulas += [(pos + c.start(), c.group(0)) for c in _CELULA.finditer(trecho)
                    if not _SO_MOEDA.fullmatch(c.group(0))]
        if m:
            celulas.append((m.start(), m.group(0)))
            pos = m.end()
    return celulas


def _nos_rotulos(parte: re.Pattern, linhas: list[str], precos: list[list], i: int, k: int,
                 rotulos: set[re.Pattern]) -> bool:
    """Como `_no_cabecalho`, no cabeçalho mais próximo acima com rótulos colados, contando as colunas da
    direita para a esquerda: à esquerda dos preços a linha pode ter medidas e outros números."""
    for j in range(i - 1, -1, -1):
        celulas = _celulas_rotuladas(linhas[j], rotulos)
        if celulas is None:
            continue
        n = len(celulas) - len(precos[i]) + k
        if n < 0:
            return False
        inicio, rotulo = celulas[n]
        return parte.fullmatch(rotulo) is not None and precos[i][k][1] + 3 >= inicio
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


def _codigos_na_linha(linha: str, codigos: dict[str, re.Pattern]) -> list[tuple[int, str]]:
    """Códigos da IA e trechos com cara de código, com a posição na linha."""
    achados = {m.start(): c for c, p in codigos.items() for m in p.finditer(linha)}
    for m in _CARA_DE_CODIGO.finditer(linha):
        achados.setdefault(m.start(), "?" + m.group(0))
    return sorted(achados.items())


def _ultima(parte: re.Pattern, linha: str, fim: int) -> re.Match | None:
    achados = [m for m in parte.finditer(linha) if m.end() <= fim]
    return achados[-1] if achados else None


def _so_enchimento(linha: str, a: int, b: int, precos: list) -> bool:
    """Entre a variação e o preço só há pontilhado, "R$" e outros preços (como o "de" de uma promoção)."""
    trecho = list(linha[a:b])
    for i, f, v in precos:
        if v is not None and a <= i and f <= b:
            trecho[i - a:f - a] = " " * (f - i)
    return _ENCHIMENTO.fullmatch("".join(trecho).replace("r$", "")) is not None


def _codigo_acima(posicoes: list[list[tuple[int, str]]], i: int, x: int) -> tuple[str, int] | None:
    """Código do cartão: na coluna mais à direita que começa até x, o da linha mais próxima acima de i."""
    achados = [(inicio, j, c) for j in range(i) for inicio, c in posicoes[j] if inicio <= x + 3]
    if not achados:
        return None
    coluna = max(a[0] for a in achados)
    _, j, c = max((a for a in achados if a[0] >= coluna - 3), key=lambda a: (a[1], a[0]))
    return c, j


def _no_cartao(linha: Linha, partes: list[re.Pattern], linhas: list[str], precos: list[list],
               posicoes: list[list[tuple[int, str]]], i: int) -> bool:
    """Layout de cartões: o código está no título do cartão, acima do preço e na mesma coluna.

    Cada parte da variação fica na linha do preço, antes dele e só com pontilhado no meio, ou no título."""
    atual = linhas[i]
    for ini, _, valor in precos[i]:
        if valor != linha.preco or any(inicio < ini for inicio, _ in posicoes[i]):
            continue
        achadas = [m for m in (_ultima(p, atual, ini) for p in partes) if m]
        if achadas and not _so_enchimento(atual, max(m.end() for m in achadas), ini, precos[i]):
            continue
        acima = _codigo_acima(posicoes, i, min((m.start() for m in achadas), default=ini))
        if acima and acima[0] == texto(linha.codigo) and all(
                _ultima(p, atual, ini) or p.search(linhas[acima[1]]) for p in partes):
            return True
    return False


def _ancorada(linha: Linha, linhas: list[str], precos: list[list], codigos: dict[str, re.Pattern],
              posicoes: list[list[tuple[int, str]]], rotulos: set[re.Pattern]) -> bool:
    proprio = texto(linha.codigo)
    outros = [p for c, p in codigos.items() if c != proprio]
    # Sem código, todas as palavras do produto: "Painel MDF Branco" não se confirma na linha do "Painel MDF Cru".
    palavras = (set(re.findall(r"[a-z]{3,}", texto(linha.produto)))
                or set(re.findall(r"[a-z]{3,}", texto(linha.variacao))))
    partes = [p for p in map(_padrao, SEPARADOR_PARTES.split(linha.variacao or "")) if p]
    for i, atual in enumerate(linhas):
        if not any(valor == linha.preco for _, _, valor in precos[i]):
            continue
        if proprio:
            if not codigos[proprio].search(atual):
                if _no_cartao(linha, partes, linhas, precos, posicoes, i):
                    return True
                continue
        elif not palavras or not palavras <= _palavras(linhas, precos, i) or any(p.search(atual) for p in outros):
            continue
        for k, (_, _, valor) in enumerate(precos[i]):
            if valor == linha.preco and all(p.search(atual) or _no_cabecalho(p, linhas, precos, i, k)
                                            or _nos_rotulos(p, linhas, precos, i, k, rotulos) for p in partes):
                return True
    return False


def _fora_do_padrao(linhas: list[Linha]) -> None:
    grupos = defaultdict(list)
    for linha in linhas:
        if linha.preco is not None:
            grupos[(texto(linha.produto), texto(linha.codigo), linha.moeda)].append(linha)
    for grupo in grupos.values():
        if len(grupo) < 3:
            continue
        mediana = median(linha.preco for linha in grupo)
        for linha in grupo:
            if linha.preco < mediana / 5 or linha.preco > mediana * 5:
                linha.marcar(MOTIVO_FORA_DO_PADRAO)


def conferir(linhas: list[Linha], paginas: list[Pagina], formato: Formato, forn_chave: str,
             formatos: dict[str, Formato] | None = None, moeda: str | None = None) -> None:
    """`formatos`: o formato do número de cada moeda que não segue o do documento (tabela com duas moedas);
    `moeda`: a do documento, para a linha sem moeda."""
    por_numero = {p.numero: p for p in paginas}
    codigos = {texto(l.codigo): _padrao(l.codigo) for l in linhas if _padrao(l.codigo or "")}
    texto_linhas = {p.numero: [_minusculo(t) for t in p.texto.splitlines()] for p in paginas}
    moeda_da = lambda linha: linha.moeda or moeda
    formato_de = lambda m: (formatos or {}).get(m, formato)
    formato_da = lambda linha: formato_de(moeda_da(linha))
    precos_por_moeda = {m: {n: [_precos(t, formato_de(m), set(codigos), m) for t in ts]
                            for n, ts in texto_linhas.items()}
                        for m in {moeda, *map(moeda_da, linhas)}}
    posicoes = {n: [_codigos_na_linha(t, codigos) for t in ts] for n, ts in texto_linhas.items()}
    suspeitas = {p.numero for p in paginas if tem_instrucao(p.texto)}
    rotulos = defaultdict(set)  # partes das variações da página: os rótulos que um cabeçalho pode ter
    for linha in linhas:
        rotulos[linha.pagina].update(filter(None, map(_padrao, SEPARADOR_PARTES.split(linha.variacao or ""))))
    precos = defaultdict(set)  # o mesmo item pode ter outro preço em outra vigência (promoção e depois dela)
    chave_vigencia = lambda l: (chave(forn_chave, l.codigo, l.produto, l.variacao), l.vigencia)
    for linha in linhas:
        precos[chave_vigencia(linha)].add(linha.preco)

    for linha in linhas:
        pagina = por_numero.get(linha.pagina)
        precos_linhas = precos_por_moeda[moeda_da(linha)]
        if linha.preco is None and not (linha.preco_texto or "").strip():
            linha.marcar(MOTIVO_NAO_LIDO)
        elif linha.preco is None and not re.search(r"[1-9]", linha.preco_texto or ""):
            linha.marcar(f"{MOTIVO_SEM_PRECO}: '{linha.preco_texto}'")
        elif linha.preco is None:
            linha.marcar(f"preço ilegível: '{linha.preco_texto}'")
        elif separador_suspeito(linha.preco_texto, formato_da(linha), moeda_da(linha)):
            linha.marcar(MOTIVO_SEPARADOR)
        if pagina is None:
            linha.marcar(f"página {linha.pagina} não existe no arquivo")
        elif not pagina.tem_texto:
            linha.marcar(MOTIVO_IMAGEM)
        elif linha.preco is not None:
            da_pagina = precos_linhas[linha.pagina]
            if not any(v == linha.preco for p in da_pagina for _, _, v in p):
                linha.marcar(f"preço não encontrado no texto da página {linha.pagina}")
            elif not _ancorada(linha, texto_linhas[linha.pagina], da_pagina, codigos, posicoes[linha.pagina],
                               rotulos[linha.pagina]):
                linha.marcar(f"{MOTIVO_POSICAO} na página {linha.pagina}")
        if not texto(linha.produto):
            linha.marcar("produto não identificado")
        if len(precos[chave_vigencia(linha)]) > 1:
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
        candidatos = [(m.span(), m.group(0), converter_preco(m.group(0), formato))
                      for t in p.texto.splitlines() for m in _TOKEN.finditer(t)
                      if parece_preco(m.group(0), formato)]
        # Só conta o que está na coluna de um preço capturado: peso, NCM e totais ficam de fora.
        colunas = [(i - FOLGA_COLUNA, f + FOLGA_COLUNA) for (i, f), _, v in candidatos
                   if v is not None and v in capturados]
        soltos = [t for (i, f), t, v in candidatos
                  if v is not None and v not in capturados and texto(t) not in descritivo
                  and (not colunas or any(i < b and a < f for a, b in colunas))]
        if soltos:
            alertas.append(f"página {p.numero}: {len(soltos)} valor(es) com formato de preço não viraram linha")
    return alertas

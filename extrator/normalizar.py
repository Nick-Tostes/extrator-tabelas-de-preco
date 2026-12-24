"""Normalização de texto, preço e data. Só regras fixas, sem IA."""

import calendar
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

Formato = Literal["br", "us"]
Moeda = Literal["BRL", "USD", "EUR"]
_MOEDAS = {  # em texto normalizado; "US$" antes do "$" sozinho
    "BRL": re.compile(r"r\$|\breais\b"),
    "USD": re.compile(r"us\$|\busd\b|(?<![a-z])\$|\bdolar(?:es)?\b|\bdollars?\b"),
    "EUR": re.compile(r"€|\beur\b|\beuros?\b"),
}

_TOKEN = re.compile(r"\d[\d.,]*\d|\d")
_UNIDADE = re.compile(r"(\d) (mm|cm|m|m2|m3|kg|g|l|ml|un|pc)\b")
_SUFIXOS = {"ltda", "me", "epp", "eireli", "sa"}
_MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"]
_NUMERO_DO_MES = {nome: i for nomes in (_MESES, _MONTHS) for i, n in enumerate(nomes, 1) for nome in (n, n[:3])}
_NUMERO_DO_MES["sept"] = 9
_MES = "|".join(sorted(_NUMERO_DO_MES, key=len, reverse=True))
_ANO = r"(?P<a>(?:19|20)\d{2})(?!\d)"
_SEP = r"(?:\s*[/,-]\s*|\s+de\s+|\s+)"  # "janeiro/2027", "July, 2026", "fev 2027", "março de 2027"


def _nome_mes(grupo: str) -> str:
    return rf"(?<![a-z0-9])(?P<{grupo}>{_MES})(?![a-z])\.?"


# Em texto normalizado (sem acento, "1º" vira "1o"). A ordem vale: no mesmo ponto, ganha a primeira forma.
_DATAS = {
    "dma": r"(?<!\d)(?<!\d\.)(?P<d>\d{1,2})(?P<s>[/.])(?P<m>\d{1,2})(?P=s)(?P<a>(?:19|20)\d{2}|\d{2})(?!\d|\.\d)",  # 08/11/2026, 15.02.27, 1/3/2027
    "amd": r"(?<![\d.])(?P<a>(?:19|20)\d{2})(?P<s>[.-])(?P<m>\d{2})(?P=s)(?P<d>\d{2})(?![\d.])",  # 2026.11.08
    "d_mes_a": r"(?<!\d)(?P<d>\d{1,2})(?:\s+de\s+|[\s-]+)" + _nome_mes("m") + r"(?:\s+de\s+|[\s,-]+)" + _ANO,
    "mes_d_a": _nome_mes("m") + r"\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?,?\s+" + _ANO,                 # Jan 15, 2027
}
_PERIODOS = {
    "mm_a": r"(?<![\d/.,])(?P<m>0[1-9]|1[0-2])/" + _ANO,                                       # 01/2027
    "faixa": _nome_mes("i") + r"\s*[/-]\s*" + _nome_mes("f") + _SEP + _ANO,                   # jan/fev 2027
    "mes_a": _nome_mes("m") + _SEP + _ANO,
    # "1º semestre de 2027", "2º bimestre/2027", "3o trimestre 2027"
    "parte": r"(?<![a-z0-9])(?P<n>[1-6])\s*[o°]?\s*(?P<t>bimestre|trimestre|semestre)\s*(?:/|de\b)?\s*" + _ANO,
}


def _juntar(formas: dict[str, str]) -> str:
    """Cada forma num grupo com o nome dela (é o `lastgroup` do achado); os grupos de dentro levam o nome
    como prefixo, para não repetir nome entre formas."""
    return "|".join(f"(?P<{k}>" + re.sub(r"\(\?P([<=])", rf"(?P\1{k}_", p) + ")" for k, p in formas.items())


_PERIODO = re.compile(_juntar(_PERIODOS))
_QUANDO_TXT = _juntar(_DATAS | _PERIODOS)
_QUANDO = re.compile(_QUANDO_TXT)
_INICIO = re.compile(r"(a partir de|vigencia|vigente desde|em vigor|as of|effective|valid from)"
                     r"(?:(?!\bate\b)\D){0,30}?(?P<quando>" + _QUANDO_TXT + ")")
_FIM = re.compile(r"(valid[ao]s? ate|validade|vence em|valid until|valid through|expires)\D{0,30}?(?P<quando>"
                  + _QUANDO_TXT + ")")
_ROTULO_FIM = re.compile(r"\b(ate|validade|vence|until|through|expires)\b")
LINHAS_DO_TOPO = 8
_MESES_DA_PARTE = {"bimestre": 2, "trimestre": 3, "semestre": 6}
_ROTULO_EMISSAO = re.compile(r"\b(emitid|emissao|gerad|impress)")


def texto(valor: str | None) -> str:
    """Minúsculas, sem acento, espaços colapsados, número colado na unidade."""
    if not valor:
        return ""
    s = unicodedata.normalize("NFKD", valor)
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    s = re.sub(r"\s+", " ", s).strip()
    return _UNIDADE.sub(r"\1\2", s)


def fornecedor(nome: str | None, cnpj: str | None = None) -> str:
    """Identidade do fornecedor: CNPJ quando existe, senão o nome sem sufixo societário."""
    if cnpj:
        digitos = re.sub(r"\D", "", cnpj)
        if len(digitos) == 14:
            return digitos
    palavras = re.sub(r"[^\w\s]", "", texto(nome)).split()
    while palavras and palavras[-1] in _SUFIXOS:
        palavras.pop()
    return " ".join(palavras)


def _cnpj_valido(digitos: str) -> bool:
    """Dígitos verificadores do CNPJ (módulo 11). Pega "00.000.000/0001-00" e CNPJ de exemplo."""
    def dv(base: str) -> str:
        pesos = range(len(base) - 7, 1, -1)
        soma = sum(int(d) * p for d, p in zip(base, [*pesos, *range(9, 1, -1)]))
        resto = soma % 11
        return "0" if resto < 2 else str(11 - resto)
    return len(set(digitos)) > 1 and digitos[12] == dv(digitos[:12]) and digitos[13] == dv(digitos[:13])


def cnpj_confirmado(cnpj: str | None, paginas) -> str | None:
    """Os 14 dígitos do CNPJ, só se forem válidos e aparecerem no texto das páginas. Senão, None."""
    digitos = re.sub(r"\D", "", cnpj or "")
    if len(digitos) != 14 or not _cnpj_valido(digitos):
        return None
    return digitos if digitos in re.sub(r"\D", "", " ".join(p.texto for p in paginas)) else None


# "2 lugares, Grade 1", "2 lugares · Grade 1", "2 lugares - Grade 1"... O hífen só com espaço: "D-33" é uma parte.
SEPARADOR_PARTES = re.compile(r"\s*[/·|;]\s*|,\s+|\s+[-–—]\s+")


_DIMENSAO = re.compile(r"\d\s*(?:cm|mm|m)?\s*[x×*]\s*\d")


def medida(parte: str) -> str:
    """Medida de dois números ou mais sem unidade, espaço nem diferença entre x, × e *:
    "210 × 90 × 80 cm" e "210x90x80" são a mesma. Outro texto fica como está."""
    if not _DIMENSAO.search(parte):
        return parte
    parte = re.sub(r"(?<=\d)\s*(?:cm|mm|m)(?![a-z])", "", parte)
    return re.sub(r"(?<=\d)\s*[x×*]\s*(?=\d)", "x", parte)


def medidas_no_texto(medidas: str, texto_pagina: str) -> bool:
    """As medidas estão na página, com x ou ×, com ou sem a unidade colada."""
    return bool(medida(texto(medidas))) and medida(texto(medidas)) in medida(texto(texto_pagina))


# rótulo de cada medida, em texto normalizado: português, inglês e espanhol
_EIXOS = {"largura": re.compile(r"(?:l|larg\w*|w|wid\w*|an|ancho)\.?"),
          "profundidade": re.compile(r"(?:p|prof\w*|d|dep\w*|f|fondo)\.?"),
          "altura": re.compile(r"(?:a|alt\w*|h|hei\w*|al|alto)\.?"),
          "diametro": re.compile(r"(?:ø|⌀|diam\w*|dia)\.?")}
_UNIDADES_MEDIDA = [("mm", r"mm|milimetros?"), ("cm", r"cm|centimetros?"),
                    ("in", r"in|inch(?:es)?|pol|polegadas?|\""), ("m", r"m|metros?")]
_FATOR_CM = {"mm": Decimal("0.1"), "cm": Decimal(1), "in": Decimal("2.54"), "m": Decimal(100)}
_NUMERO_MEDIDA = re.compile(r"([a-zø⌀]+\.?)?\s*:?\s*(\d+(?:[.,]\d+)*)")
_ORDEM = re.compile(r"([a-zø⌀]+)\.?\s*[x×*]\s*([a-zø⌀]+)\.?(?:\s*[x×*]\s*([a-zø⌀]+)\.?)?")


def _eixo(rotulo: str | None) -> str | None:
    return next((nome for nome, padrao in _EIXOS.items() if rotulo and padrao.fullmatch(rotulo)), None)


def _unidade_medida(s: str) -> str | None:
    for unidade, padrao in _UNIDADES_MEDIDA:
        if re.search(rf"(?<![a-z])(?:{padrao})(?![a-z])", s):
            return unidade
    return None


def _ordem(ordem: str | None) -> list[str] | None:
    """A ordem declarada ("L × P × A", "largura × profundidade × altura") como nomes de medida."""
    s = texto(ordem)
    entre_parenteses = re.search(r"\(([^)]*)\)", s)
    m = _ORDEM.search(entre_parenteses.group(1) if entre_parenteses else s)
    eixos = [_eixo(g) for g in m.groups() if g] if m else []
    return eixos if eixos and all(eixos) and len(set(eixos)) == len(eixos) else None


def _numero_medida(bruto: str) -> Decimal:
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", bruto):  # 1.800 mm
        bruto = bruto.replace(".", "")
    return Decimal(bruto.replace(",", "."))


def _em_cm(valor: Decimal | None, fator: Decimal) -> Decimal | None:
    if valor is None:
        return None
    q = (valor * fator).quantize(Decimal("0.01"))
    return q.quantize(Decimal(1)) if q == q.to_integral_value() else q.normalize()


def medidas_em_cm(bruto: str | None, ordem: str | None = None,
                  unidade: str | None = None) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    """Largura, profundidade e altura em cm, pelo rótulo de cada número ou pela ordem declarada no documento.
    Ø vale para largura e profundidade. Sem unidade, sem ordem nem rótulo, ou com número sobrando: nada."""
    vazio = (None, None, None)
    s = texto(bruto)
    fator = _FATOR_CM.get(_unidade_medida(s) or _unidade_medida(texto(unidade)) or "")
    pares = [(_eixo(m.group(1)), _numero_medida(m.group(2))) for m in _NUMERO_MEDIDA.finditer(s)]
    if not pares or fator is None:
        return vazio
    eixos = [e for e, _ in pares]
    if all(eixos) and len(set(eixos)) == len(eixos):
        valores = dict((e, v) for e, v in pares)
    elif eixos[0] == "diametro" and len(pares) <= 2 and not any(eixos[1:]):  # Ø 45 × 55: diâmetro e altura
        valores = dict(zip(("diametro", "altura"), (v for _, v in pares)))
    else:
        declarada = _ordem(ordem)
        if any(eixos) or not declarada or len(declarada) != len(pares):
            return vazio
        valores = dict(zip(declarada, (v for _, v in pares)))
    if "diametro" in valores:
        valores.setdefault("largura", valores["diametro"])
        valores.setdefault("profundidade", valores["diametro"])
    return tuple(_em_cm(valores.get(e), fator) for e in ("largura", "profundidade", "altura"))


def trocar_codigos(variacao: str | None, legendas: list[tuple[str, str]]) -> tuple[str, list[str]] | None:
    """A variação com cada código da legenda ("Grade 1") trocado pelo significado, e os códigos como estão
    escritos nela. Código com menos de dois caracteres fica de fora: "A" casaria com qualquer palavra."""
    achados = []  # início, fim, significado, código como escrito
    for codigo, significado in sorted(legendas, key=lambda g: -len(g[0])):
        if len(re.sub(r"\W", "", codigo)) < 2:
            continue
        padrao = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, codigo.split())) + r"(?!\w)", re.IGNORECASE)
        m = padrao.search(variacao or "")
        if m and not any(m.start() < f and i < m.end() for i, f, _, _ in achados):
            achados.append((m.start(), m.end(), significado.strip(), m.group(0)))
    if not achados:
        return None
    achados.sort()
    nova, fim = "", 0
    for i, f, significado, _ in achados:
        nova, fim = nova + variacao[fim:i] + significado, f
    return nova + variacao[fim:], [codigo for *_, codigo in achados]


def _variacao(variacao: str | None) -> str:
    """As partes da variação em ordem fixa: o separador e a ordem que a IA escolheu não mudam o item."""
    return " / ".join(sorted(p for p in (medida(texto(v)) for v in SEPARADOR_PARTES.split(variacao or "")) if p))


def chave(fornecedor_chave: str, codigo: str | None, produto: str, variacao: str | None) -> str:
    """Chave do item: pelo código do fornecedor quando existe, senão por produto e variação."""
    if codigo and texto(codigo):
        return f"{fornecedor_chave}|c|{texto(codigo)}|{_variacao(variacao)}"
    return f"{fornecedor_chave}|p|{texto(produto)}|{_variacao(variacao)}"


def moedas_citadas(textos: list[str]) -> set[str]:
    junto = texto(" ".join(textos))
    return {moeda for moeda, p in _MOEDAS.items() if p.search(junto)}


def detectar_moeda(textos: list[str]) -> Moeda | None:
    """A moeda mais citada no documento, pelo sinal ("R$", "US$", "$", "€") ou pelo nome; None sem nenhuma."""
    junto = texto(" ".join(textos))
    contagem = {moeda: len(p.findall(junto)) for moeda, p in _MOEDAS.items()}
    moeda = max(contagem, key=contagem.get)
    return moeda if contagem[moeda] else None


def converter_preco(bruto: str | None, formato: Formato = "br") -> Decimal | None:
    """Primeiro número do texto, como Decimal positivo. None se não houver."""
    if not bruto:
        return None
    m = _TOKEN.search(bruto)
    if not m:
        return None
    t = m.group(0)
    if re.fullmatch(r"0[.,]\d+", t):  # "0,085": começa com zero, o separador só pode ser decimal
        t = t.replace(",", ".")
    else:
        t = t.replace(".", "").replace(",", ".") if formato == "br" else t.replace(",", "")
    if t.count(".") > 1:
        return None
    try:
        valor = Decimal(t)
    except InvalidOperation:
        return None
    return valor if valor > 0 else None


def numeros(texto_pagina: str, formato: Formato) -> list[tuple[str, Decimal]]:
    """Todos os números do texto, com o valor convertido."""
    saida = []
    for m in _TOKEN.finditer(texto_pagina):
        valor = converter_preco(m.group(0), formato)
        if valor is not None:
            saida.append((m.group(0), valor))
    return saida


def parece_preco(token: str, formato: Formato) -> bool:
    """Número com separador decimal e exatamente duas casas (ex.: 189,90)."""
    separador = "," if formato == "br" else "."
    return bool(re.search(re.escape(separador) + r"\d{2}$", token))


def detectar_formato(textos: list[str], moeda: str | None = None) -> Formato:
    """Conta só evidência forte de preço: moeda com centavos ou milhar com centavos. Medida não conta.
    Sem essa evidência, em reais a vírgula é decimal ("1,250" é 1,25); nas outras moedas vale o milhar."""
    junto = "\n".join(textos)
    br = len(re.findall(r"R\$\s*\d[\d.]*,\d{2}(?!\d)", junto)) + len(
        re.findall(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+,\d{2}(?!\d)", junto)
    )
    us = len(re.findall(r"(?<!R)\$\s*\d[\d,]*\.\d{2}(?!\d)", junto)) + len(
        re.findall(r"(?<![\d.,])\d{1,3}(?:,\d{3})+\.\d{2}(?!\d)", junto)
    )
    if br == us == 0:  # sem centavos: vale o milhar do documento ("1.260" é br; "$3,370" é us)
        if moeda == "BRL":
            return "br"
        br = len(re.findall(r"(?<![\d.,])[1-9]\d{0,2}(?:\.\d{3})+(?![\d.,])", junto))  # "0,085" não é milhar
        us = len(re.findall(r"(?<![\d.,])[1-9]\d{0,2}(?:,\d{3})+(?![\d.,])", junto))
    return "us" if us > br and us > 0 else "br"


def separador_suspeito(preco_texto: str | None, formato: Formato, moeda: str | None = None) -> bool:
    """O número do preço usa o separador decimal do outro formato (ex.: 189.90 num documento br), ou tem
    3 casas depois do separador decimal do documento (ex.: 3,370 num documento br): pode ser milhar.
    Em reais a vírgula é decimal, e número que começa com zero ("0,085") não é milhar."""
    m = _TOKEN.search(preco_texto or "")
    if not m:
        return False
    t = m.group(0)
    if re.fullmatch(r"0[.,]\d+", t):
        return False
    if formato == "br":
        return ("," not in t and bool(re.search(r"\.\d{1,2}$", t))
                or moeda != "BRL" and "." not in t and bool(re.search(r",\d{3}$", t)))
    return bool(re.search(r",\d{2}$", t)) or "," not in t and bool(re.search(r"\.\d{3}$", t))


def _valor(m: re.Match, fim: bool) -> date | None:
    """Data de um achado de `_QUANDO` ou `_PERIODO`; período vira o primeiro dia, ou o último quando `fim`."""
    forma = m.lastgroup

    def g(nome: str) -> str:
        return m.group(f"{forma}_{nome}")

    try:
        if forma in ("dma", "amd"):
            ano = int(g("a"))
            return date(ano + 2000 if ano < 100 else ano, int(g("m")), int(g("d")))
        if forma in ("d_mes_a", "mes_d_a"):
            return date(int(g("a")), _NUMERO_DO_MES[g("m")], int(g("d")))
        ano = int(g("a"))
        if forma == "parte":
            meses, n = _MESES_DA_PARTE[g("t")], int(g("n"))
            if n * meses > 12:
                return None
            mes = n * meses if fim else (n - 1) * meses + 1
            return date(ano, mes, calendar.monthrange(ano, mes)[1] if fim else 1)
        mes = int(g("m")) if forma == "mm_a" else _NUMERO_DO_MES[g(("f" if fim else "i") if forma == "faixa" else "m")]
        return date(ano, mes, calendar.monthrange(ano, mes)[1] if fim else 1)
    except ValueError:
        return None


def converter_periodo(bruto: str | None, fim: bool = False) -> date | None:
    """Data (dd/mm/aaaa, aaaa.mm.dd, "15 de janeiro de 2027", "Jan 15, 2027") ou período (mês, mm/aaaa,
    intervalo de meses, semestre): o primeiro dia, ou o último quando `fim`."""
    m = _QUANDO.search(texto(bruto))
    return _valor(m, fim) if m else None


def encontrar_vigencia(texto_documento: str) -> date | None:
    """Início da vigência: data ou período depois de 'a partir de', 'vigência', 'em vigor', 'as of'...;
    senão, data ou período sozinho no topo da primeira página ("Tabela de preços - janeiro/2027",
    "Seating: 902 October 2, 2026"), fora de rótulo de fim ou de emissão."""
    m = _INICIO.search(texto(texto_documento))
    if m:
        return converter_periodo(m.group("quando"))
    topo = [t for t in map(texto, texto_documento.splitlines()) if t][:LINHAS_DO_TOPO]
    for linha in topo:
        for p in _QUANDO.finditer(linha):
            if not _ROTULO_FIM.search(linha[:p.start()]) and not _ROTULO_EMISSAO.search(linha[:p.start()]):
                return _valor(p, False)
    return None


def encontrar_validade(texto_documento: str) -> date | None:
    """Fim da validade: data ou período depois de 'válida até', 'validade', 'vence em', 'valid until'..."""
    m = _FIM.search(texto(texto_documento))
    return converter_periodo(m.group("quando"), fim=True) if m else None


def trecho_de_data(bruto: str | None) -> str | None:
    """O pedaço de `bruto` que é uma data ou um período, como está (sem acento e em minúsculas)."""
    m = _QUANDO.search(texto(bruto))
    return m.group(0) if m else None


def data_confirmada(bruto: str | None, texto_documento: str, fim: bool = False) -> date | None:
    """A data de `bruto`, só se o mesmo valor estiver escrito no documento, em qualquer formato
    ("15/01/2027" se confirma com "Jan 15, 2027"; "Janeiro/2027", com "janeiro de 2027")."""
    valor = converter_periodo(bruto, fim)
    no_texto = {_valor(m, fim) for m in _QUANDO.finditer(texto(texto_documento))}
    return valor if valor is not None and valor in no_texto else None

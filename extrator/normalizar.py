"""Normalização de texto, preço e data. Só regras fixas, sem IA."""

import calendar
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

Formato = Literal["br", "us"]

_TOKEN = re.compile(r"\d[\d.,]*\d|\d")
_UNIDADE = re.compile(r"(\d) (mm|cm|m|m2|m3|kg|g|l|ml|un|pc)\b")
_SUFIXOS = {"ltda", "me", "epp", "eireli", "sa"}
_DATA = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
_MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]
_MES = "|".join(_MESES + [m[:3] for m in _MESES])
# Em texto normalizado: "janeiro/2027", "jan de 2027", "1o semestre de 2027" ("1º" vira "1o").
_PERIODO = re.compile(r"(?<![a-z0-9])(?:(" + _MES + r")\s*(?:/|de)\s*|([12])\s*[o°]?\s*semestre\s*(?:de\s*)?)"
                      r"(\d{4})(?!\d)")
_QUANDO = (r"(\d{2}/\d{2}/\d{4}|(?<![a-z0-9])(?:(?:" + _MES + r")\s*(?:/|de)\s*|[12]\s*[o°]?\s*semestre\s*"
           r"(?:de\s*)?)\d{4}(?!\d))")
_INICIO = re.compile(r"(a partir de|vigencia|vigente desde)(?:(?!\bate\b)\D){0,30}?" + _QUANDO)
_FIM = re.compile(r"(valid[ao]s? ate|validade|vence em)\D{0,30}?" + _QUANDO)
_ROTULO_FIM = re.compile(r"\b(ate|validade|vence)\b")
LINHAS_DO_TOPO = 8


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


def _variacao(variacao: str | None) -> str:
    """As partes da variação em ordem fixa: o separador e a ordem que a IA escolheu não mudam o item."""
    return " / ".join(sorted(p for p in (texto(v) for v in SEPARADOR_PARTES.split(variacao or "")) if p))


def chave(fornecedor_chave: str, codigo: str | None, produto: str, variacao: str | None) -> str:
    """Chave do item: pelo código do fornecedor quando existe, senão por produto e variação."""
    if codigo and texto(codigo):
        return f"{fornecedor_chave}|c|{texto(codigo)}|{_variacao(variacao)}"
    return f"{fornecedor_chave}|p|{texto(produto)}|{_variacao(variacao)}"


def converter_preco(bruto: str | None, formato: Formato = "br") -> Decimal | None:
    """Primeiro número do texto, como Decimal positivo. None se não houver."""
    if not bruto:
        return None
    m = _TOKEN.search(bruto)
    if not m:
        return None
    t = m.group(0)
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


def detectar_formato(textos: list[str]) -> Formato:
    """Conta só evidência forte de preço: moeda com centavos ou milhar com centavos. Medida não conta."""
    junto = "\n".join(textos)
    br = len(re.findall(r"R\$\s*\d[\d.]*,\d{2}(?!\d)", junto)) + len(
        re.findall(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+,\d{2}(?!\d)", junto)
    )
    us = len(re.findall(r"(?<!R)\$\s*\d[\d,]*\.\d{2}(?!\d)", junto)) + len(
        re.findall(r"(?<![\d.,])\d{1,3}(?:,\d{3})+\.\d{2}(?!\d)", junto)
    )
    return "us" if us > br and us > 0 else "br"


def separador_suspeito(preco_texto: str | None, formato: Formato) -> bool:
    """O número do preço usa o separador decimal do outro formato (ex.: 189.90 num documento br)."""
    m = _TOKEN.search(preco_texto or "")
    if not m:
        return False
    t = m.group(0)
    if formato == "br":
        return "," not in t and bool(re.search(r"\.\d{1,2}$", t))
    return bool(re.search(r",\d{2}$", t))


def converter_data(bruto: str | None) -> date | None:
    if not bruto:
        return None
    m = _DATA.search(bruto)
    if not m:
        return None
    dia, mes, ano = map(int, m.groups())
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def converter_periodo(bruto: str | None, fim: bool = False) -> date | None:
    """Data dd/mm/aaaa, ou mês e semestre: o primeiro dia, ou o último quando `fim`."""
    if bruto and _DATA.search(bruto):
        return converter_data(bruto)
    m = _PERIODO.search(texto(bruto))
    if not m:
        return None
    nome, semestre, ano = m.group(1), m.group(2), int(m.group(3))
    if nome:
        mes = next(i for i, n in enumerate(_MESES, 1) if n.startswith(nome))
        return date(ano, mes, calendar.monthrange(ano, mes)[1] if fim else 1)
    if semestre == "1":
        return date(ano, 6, 30) if fim else date(ano, 1, 1)
    return date(ano, 12, 31) if fim else date(ano, 7, 1)


def encontrar_vigencia(texto_documento: str) -> date | None:
    """Início da vigência: data ou período depois de 'a partir de', 'vigência' ou 'vigente desde';
    senão, mês ou semestre sozinho no topo da primeira página ("Tabela de preços - janeiro/2027")."""
    m = _INICIO.search(texto(texto_documento))
    if m:
        return converter_periodo(m.group(2))
    topo = [t for t in map(texto, texto_documento.splitlines()) if t][:LINHAS_DO_TOPO]
    for linha in topo:
        for p in _PERIODO.finditer(linha):
            if not _ROTULO_FIM.search(linha[:p.start()]):
                return converter_periodo(p.group(0))
    return None


def encontrar_validade(texto_documento: str) -> date | None:
    """Fim da validade: data ou período depois de 'válida até', 'validade' ou 'vence em'."""
    m = _FIM.search(texto(texto_documento))
    return converter_periodo(m.group(2), fim=True) if m else None


def data_confirmada(bruto: str | None, texto_documento: str, fim: bool = False) -> date | None:
    """A data de `bruto`, só se ela estiver escrita no texto do documento; mês e semestre valem pelo
    período ("Janeiro/2027" se confirma com "janeiro de 2027")."""
    m = _DATA.search(bruto or "")
    if m:
        return converter_data(m.group(0)) if m.group(0) in texto_documento else None
    valor = converter_periodo(bruto, fim)
    no_texto = {converter_periodo(p.group(0), fim) for p in _PERIODO.finditer(texto(texto_documento))}
    return valor if valor is not None and valor in no_texto else None

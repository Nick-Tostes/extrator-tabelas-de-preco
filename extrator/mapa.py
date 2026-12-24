"""Mapa de layout: configuração declarativa (nunca código) que lê uma tabela sem IA."""

import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from extrator import config
from extrator.ia import LegendaIA, LinhaIA
from extrator.modelos import Pagina
from extrator.normalizar import Formato, _grafia_de_medida, converter_preco, texto


class Quebra(Exception):
    """O mapa não serve para este documento."""


class Mapa(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    fornecedor: str
    cnpj: str | None = None
    estrategia: Literal["linhas", "texto"]
    cabecalho: list[str]
    modo: Literal["linhas", "matriz"]
    col_produto: str
    col_preco: str | None = None
    col_codigo: str | None = None
    col_variacao: str | None = None
    col_unidade: str | None = None
    col_medidas: str | None = None
    # o que só a IA acha no documento: guardado da leitura que criou o mapa
    ordem_medidas: str | None = None
    unidade_medidas: str | None = None
    legendas: list[LegendaIA] = Field(default_factory=list)
    colunas_preco: list[str] = Field(default_factory=list)
    herdar_produto: bool = False
    formato_preco: Literal["br", "us"] = "br"
    estado: Literal["experiencia", "promovido"] = "experiencia"
    concordancias: int = 0
    pendentes: dict[str, int] = Field(default_factory=dict)
    arquivos_contados: list[str] = Field(default_factory=list)
    linhas_por_arquivo: list[int] = Field(default_factory=list)

    def descricao_estado(self) -> str:
        if self.estado == "promovido":
            return "promovido"
        return f"experiência {self.concordancias}/{config.CONCORDANCIAS_PARA_PROMOVER}"


def reconhece(mapa: Mapa, paginas: list[Pagina]) -> bool:
    """O documento é deste fornecedor e tem todos os rótulos do cabeçalho?"""
    bruto = " ".join(p.texto for p in paginas)
    documento = texto(bruto)
    if not documento:
        return False
    digitos = re.sub(r"\D", "", mapa.cnpj or "")
    if len(digitos) == 14:
        if digitos not in re.sub(r"\D", "", bruto):
            return False
    elif texto(mapa.fornecedor) not in documento:
        return False
    return all(texto(rotulo) in documento for rotulo in mapa.cabecalho)


def aplicar(mapa: Mapa, paginas: list[Pagina]) -> list[LinhaIA]:
    cabecalho = [texto(c) for c in mapa.cabecalho]
    ultimo: tuple[dict[str, int], int] | None = None  # último cabeçalho visto: índice e nº de colunas
    achou = False
    ultimo_produto = None
    linhas: list[LinhaIA] = []
    for pagina in paginas:
        tabelas = pagina.tabelas_linhas if mapa.estrategia == "linhas" else pagina.tabelas_texto
        for posicao, tabela in enumerate(tabelas):
            # o índice vale só na tabela do cabeçalho; a 1ª tabela da página seguinte herda (continuação)
            ativo = ultimo if posicao == 0 else None
            for linha in tabela:
                celulas = [texto(c) for c in linha]
                if [c for c in celulas if c] == cabecalho:
                    ativo = ultimo = ({c: i for i, c in enumerate(celulas) if c}, len(linha))
                    achou = True
                    continue
                if ativo is None:
                    continue
                indice, colunas = ativo
                if len(linha) != colunas:
                    continue

                def celula(rotulo):
                    if rotulo is None:
                        return None
                    i = indice.get(texto(rotulo))
                    valor = linha[i].strip() if i is not None else ""
                    return valor or None

                produto = celula(mapa.col_produto)
                if produto:
                    ultimo_produto = produto
                elif mapa.herdar_produto:
                    produto = ultimo_produto
                if not produto:
                    continue
                comum = dict(produto=produto, codigo=celula(mapa.col_codigo), unidade=celula(mapa.col_unidade),
                             medidas=celula(mapa.col_medidas), pagina=pagina.numero)
                if mapa.modo == "linhas":
                    preco = celula(mapa.col_preco)
                    if preco and converter_preco(preco, mapa.formato_preco) is not None:
                        linhas.append(LinhaIA(**comum, variacao=celula(mapa.col_variacao), preco_texto=preco))
                else:
                    for rotulo in mapa.colunas_preco:
                        preco = celula(rotulo)
                        if preco and converter_preco(preco, mapa.formato_preco) is not None:
                            linhas.append(LinhaIA(**comum, variacao=rotulo, preco_texto=preco))
    if not achou:
        raise Quebra("cabeçalho do mapa não encontrado")
    return linhas


def assinatura(linhas: list[LinhaIA], formato: Formato) -> Counter:
    return Counter((texto(l.produto), texto(l.variacao), _grafia_de_medida(l.medidas),
                    converter_preco(l.preco_texto, formato)) for l in linhas)


def mesmas_linhas(a: list[LinhaIA], b: list[LinhaIA], formato: Formato) -> bool:
    return assinatura(a, formato) == assinatura(b, formato)

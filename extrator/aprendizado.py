"""Aprendizado de layout: o código deduz o mapa a partir da resposta da IA.

A IA nunca escreve o mapa. Um candidato só vira mapa se reproduzir exatamente as linhas da IA
no mesmo PDF; depois disso, precisa de 3 concordâncias aprovadas para rodar sozinho.
"""

import uuid
from pathlib import Path

from pydantic import ValidationError

from extrator import config
from extrator.ia import LinhaIA
from extrator.mapa import Mapa, Quebra, aplicar, mesmas_linhas, reconhece
from extrator.modelos import Pagina
from extrator.normalizar import Formato, converter_preco, numeros, parece_preco, texto


class MapaStore:
    """Mapas em arquivos JSON. Um arquivo inválido é ignorado, nunca executado."""

    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)

    def listar(self) -> list[Mapa]:
        mapas = []
        for arquivo in sorted(self.pasta.glob("*.json")):
            try:
                mapas.append(Mapa.model_validate_json(arquivo.read_text(encoding="utf-8")))
            except ValidationError:
                continue
        return mapas

    def salvar(self, mapa: Mapa) -> None:
        (self.pasta / f"{mapa.id}.json").write_text(mapa.model_dump_json(indent=2), encoding="utf-8")

    def remover(self, mapa: Mapa) -> None:
        (self.pasta / f"{mapa.id}.json").unlink(missing_ok=True)

    def reconhecer(self, paginas: list[Pagina]) -> Mapa | None:
        candidatos = [m for m in self.listar() if reconhece(m, paginas)]
        return max(candidatos, key=lambda m: len(m.cabecalho), default=None)

    def aprovar(self, sha: str) -> None:
        """Conta a concordância do arquivo aprovado. O mesmo arquivo nunca conta duas vezes."""
        for mapa in self.listar():
            if sha not in mapa.pendentes:
                continue
            linhas = mapa.pendentes.pop(sha)
            if sha not in mapa.arquivos_contados:
                mapa.arquivos_contados.append(sha)
                mapa.linhas_por_arquivo.append(linhas)
                if mapa.estado == "experiencia":
                    mapa.concordancias += 1
                    if mapa.concordancias >= config.CONCORDANCIAS_PARA_PROMOVER:
                        mapa.estado = "promovido"
            self.salvar(mapa)


def _novo_id() -> str:
    return uuid.uuid4().hex[:12]


def _candidatos(tabela, h, linhas_ia, estrategia, fornecedor, cnpj, formato):
    rotulos = [c.strip() for c in tabela[h]]
    cabecalho = [r for r in rotulos if r]
    if len(cabecalho) < 2 or any(parece_preco(t, formato) for r in cabecalho for t, _ in numeros(r, formato)):
        return
    dados = tabela[h + 1:]

    def preco(valor):
        return converter_preco(valor, formato)

    def pontos(j, conjunto, conversor):
        return sum(1 for linha in dados if j < len(linha) and linha[j].strip() and conversor(linha[j]) in conjunto)

    def melhor(conjunto, conversor=texto, excluir=()):
        opcoes = [(pontos(j, conjunto, conversor), j) for j, r in enumerate(rotulos) if r and j not in excluir]
        opcoes = [o for o in opcoes if o[0] > 0]
        return max(opcoes)[1] if opcoes else None

    def rotulo(j):
        return rotulos[j] if j is not None else None

    produtos = {texto(l.produto) for l in linhas_ia}
    precos = {preco(l.preco_texto) for l in linhas_ia} - {None}
    variacoes = {texto(l.variacao) for l in linhas_ia if l.variacao}
    codigos = {texto(l.codigo) for l in linhas_ia if l.codigo}
    unidades = {texto(l.unidade) for l in linhas_ia if l.unidade}
    medidas = {texto(l.medidas) for l in linhas_ia if l.medidas}

    jp = melhor(produtos)
    if jp is None:
        return
    jc = melhor(codigos, excluir={jp}) if codigos else None
    ju = melhor(unidades, excluir={jp}) if unidades else None
    jm = melhor(medidas, excluir={jp}) if medidas else None
    comum = dict(fornecedor=fornecedor, cnpj=cnpj, estrategia=estrategia, cabecalho=cabecalho,
                 col_produto=rotulos[jp], col_codigo=rotulo(jc), col_unidade=rotulo(ju), col_medidas=rotulo(jm),
                 formato_preco=formato)

    jpr = melhor(precos, preco, excluir={jp})
    if jpr is not None:
        jv = melhor(variacoes, excluir={jp, jpr}) if variacoes else None
        herdar = any(max(jp, jpr) < len(l) and preco(l[jpr]) is not None and not l[jp].strip() for l in dados)
        yield Mapa(id=_novo_id(), **comum, modo="linhas", col_preco=rotulos[jpr], col_variacao=rotulo(jv),
                   herdar_produto=herdar)

    matriz = [rotulos[j] for j, r in enumerate(rotulos)
              if r and j != jp and texto(r) in variacoes and pontos(j, precos, preco) > 0]
    if matriz:
        yield Mapa(id=_novo_id(), **comum, modo="matriz", colunas_preco=matriz)


def inferir(paginas: list[Pagina], linhas_ia: list[LinhaIA], fornecedor: str, cnpj: str | None,
            formato: Formato) -> Mapa | None:
    """Primeiro candidato que reproduz exatamente as linhas da IA, ou None."""
    if not linhas_ia or not fornecedor:
        return None
    for estrategia in ("linhas", "texto"):
        for pagina in paginas:
            tabelas = pagina.tabelas_linhas if estrategia == "linhas" else pagina.tabelas_texto
            for tabela in tabelas:
                for h in range(min(3, len(tabela))):
                    for candidato in _candidatos(tabela, h, linhas_ia, estrategia, fornecedor, cnpj, formato):
                        try:
                            if mesmas_linhas(aplicar(candidato, paginas), linhas_ia, formato):
                                return candidato
                        except Quebra:
                            continue
    return None

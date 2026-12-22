"""Conferência por código: regras fixas que decidem OK ou CONFERIR. Nenhuma usa IA."""

from collections import defaultdict

from extrator.modelos import Linha, Pagina
from extrator.normalizar import Formato, chave, numeros, parece_preco, texto

MOTIVO_CONFLITO_ARQUIVO = "conflito: mesmo item com dois preços neste arquivo"
MOTIVO_INSTRUCAO = "página com texto suspeito de instrução"
MOTIVO_IMAGEM = "lido de imagem, sem texto para confirmar"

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


def conferir(linhas: list[Linha], paginas: list[Pagina], formato: Formato, forn_chave: str) -> None:
    por_numero = {p.numero: p for p in paginas}
    valores = {p.numero: {v for _, v in numeros(p.texto, formato)} for p in paginas}
    suspeitas = {p.numero for p in paginas if tem_instrucao(p.texto)}
    precos = defaultdict(set)
    for linha in linhas:
        precos[chave(forn_chave, linha.codigo, linha.produto, linha.variacao)].add(linha.preco)

    for linha in linhas:
        pagina = por_numero.get(linha.pagina)
        if linha.preco is None:
            linha.marcar(f"preço ilegível: '{linha.preco_texto}'")
        if pagina is None:
            linha.marcar(f"página {linha.pagina} não existe no arquivo")
        elif not pagina.tem_texto:
            linha.marcar(MOTIVO_IMAGEM)
        elif linha.preco is not None and linha.preco not in valores[linha.pagina]:
            linha.marcar(f"preço não encontrado no texto da página {linha.pagina}")
        if not texto(linha.produto):
            linha.marcar("produto não identificado")
        if len(precos[chave(forn_chave, linha.codigo, linha.produto, linha.variacao)]) > 1:
            linha.marcar(MOTIVO_CONFLITO_ARQUIVO)
        if linha.pagina in suspeitas:
            linha.marcar(MOTIVO_INSTRUCAO)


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

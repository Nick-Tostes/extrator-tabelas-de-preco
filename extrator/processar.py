"""Orquestra um arquivo do começo ao fim, e a aprovação.

portão → já processado? → leitura → mapa promovido ou IA → conferência → comparação com a base
"""

import hashlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

import anthropic

from extrator import config
from extrator.aprendizado import MapaStore, inferir
from extrator.base import Base
from extrator.conferencia import cobertura, conferir, deduplicar
from extrator.ia import LinhaIA, ResultadoIA, custo_usd
from extrator.leitura import ler_paginas
from extrator.mapa import Mapa, Quebra, aplicar, assinatura, mesmas_linhas
from extrator.modelos import Linha, Pagina, ResultadoArquivo
from extrator.normalizar import (Formato, cnpj_confirmado, converter_data, converter_preco, detectar_formato,
                                 encontrar_vigencia, texto)
from extrator.portao import Recusado, nome_seguro, validar

MOTIVO_DISCORDA = "mapa e IA discordam nesta linha"


@dataclass
class Contexto:
    base: Base
    mapas: MapaStore
    ia: object | None  # ExtratorIA, ou qualquer objeto com .modelo e .extrair(paginas)


@dataclass
class _Extracao:
    fornecedor: str
    cnpj: str | None
    vigencia: str | None
    linhas: list[LinhaIA]
    discordantes: Counter = field(default_factory=Counter)
    mapa_promovido: Mapa | None = None
    parcial: bool = False


def _agora() -> datetime:
    return datetime.now().replace(microsecond=0)


def _recusado(nome: str, sha: str, motivo: str, agora: datetime) -> ResultadoArquivo:
    return ResultadoArquivo(arquivo=nome, sha256=sha, caminho="recusado", recusa=motivo, processado_em=agora)


def _hash_conteudo(paginas: list[Pagina]) -> str | None:
    if not paginas or not all(p.tem_texto for p in paginas):
        return None
    return hashlib.sha256(texto(" ".join(p.texto for p in paginas)).encode("utf-8")).hexdigest()


def _caminho_ia(paginas: list[Pagina]) -> str:
    com_imagem = sum(1 for p in paginas if p.imagem_png_b64)
    if com_imagem == 0:
        return "ia-texto"
    return "ia-imagem" if com_imagem == len(paginas) else "misto"


def _fora_da_media(mapa: Mapa, quantidade: int) -> bool:
    if not mapa.linhas_por_arquivo:
        return False
    media = Decimal(sum(mapa.linhas_por_arquivo)) / len(mapa.linhas_por_arquivo)
    if media == 0:
        return False
    return abs(Decimal(quantidade) - media) / media > config.DESVIO_LINHAS_QUEBRA


def _limpo(valor: str | None) -> str | None:
    return (valor.strip() or None) if valor else None


def _usar_ia(paginas: list[Pagina], ctx: Contexto, r: ResultadoArquivo) -> ResultadoIA:
    if ctx.ia is None:
        raise Recusado("este arquivo precisa da IA, e nenhuma chave da Anthropic está configurada")
    res = ctx.ia.extrair(paginas)
    r.tokens_entrada += res.tokens_entrada
    r.tokens_saida += res.tokens_saida
    r.custo_usd = custo_usd(ctx.ia.modelo, r.tokens_entrada, r.tokens_saida)
    r.caminho = _caminho_ia(paginas)
    if res.paginas_falhas:
        r.alertas.append("páginas não lidas pela IA: " + ", ".join(map(str, res.paginas_falhas)))
    return res


def _extrair(paginas: list[Pagina], formato: Formato, ctx: Contexto, r: ResultadoArquivo) -> _Extracao:
    mapa = ctx.mapas.reconhecer(paginas)
    promovido_sem_texto = (mapa is not None and mapa.estado == "promovido"
                           and not all(p.tem_texto for p in paginas))
    if mapa is not None and mapa.estado == "promovido" and not promovido_sem_texto:
        try:
            linhas = aplicar(mapa, paginas)
            if not linhas or _fora_da_media(mapa, len(linhas)):
                raise Quebra("número de linhas fora do esperado")
        except Quebra as erro:
            r.alertas.append(f"mapa deixou de servir ({erro}); arquivo lido pela IA")
            ctx.mapas.remover(mapa)
            mapa = None
        else:
            r.caminho, r.mapa_id, r.estado_mapa, r.custo_usd = "mapa", mapa.id, "promovido", Decimal("0")
            return _Extracao(mapa.fornecedor, cnpj_confirmado(mapa.cnpj, paginas), None, linhas,
                             mapa_promovido=mapa)

    res = _usar_ia(paginas, ctx, r)
    cnpj = cnpj_confirmado(res.cnpj, paginas)
    extracao = _Extracao(res.fornecedor, cnpj, res.vigencia, res.linhas, parcial=bool(res.paginas_falhas))
    if promovido_sem_texto:  # o mapa fica intacto: só roda com texto em todas as páginas
        return extracao
    if mapa is not None:  # em experiência: IA e mapa rodam juntos
        try:
            linhas_mapa = aplicar(mapa, paginas)
        except Quebra:
            linhas_mapa = []
        if mesmas_linhas(linhas_mapa, res.linhas, formato):
            mapa.pendentes[r.sha256] = len(res.linhas)
            ctx.mapas.salvar(mapa)
            r.mapa_id, r.estado_mapa = mapa.id, mapa.descricao_estado()
            return extracao
        extracao.discordantes = assinatura(res.linhas, formato) - assinatura(linhas_mapa, formato)
        r.alertas.append("mapa em experiência discordou da IA e foi descartado")
        ctx.mapas.remover(mapa)

    novo = inferir(paginas, res.linhas, res.fornecedor, cnpj, formato)
    if novo is not None:
        ctx.mapas.salvar(novo)
        r.mapa_id, r.estado_mapa = novo.id, "novo"
    else:
        r.estado_mapa = "não aprendido"
    return extracao


def _montar(r: ResultadoArquivo, ext: _Extracao, paginas: list[Pagina], formato: Formato,
            ctx: Contexto, agora: datetime) -> None:
    vigencia = converter_data(ext.vigencia) or encontrar_vigencia("\n".join(p.texto for p in paginas))
    fornecedor = ext.fornecedor.strip()
    forn_chave = ctx.base.resolver_fornecedor(fornecedor, ext.cnpj)
    linhas = [Linha(fornecedor=fornecedor, cnpj=ext.cnpj, codigo=_limpo(l.codigo), produto=l.produto.strip(),
                    variacao=_limpo(l.variacao), unidade=_limpo(l.unidade),
                    preco=converter_preco(l.preco_texto, formato), preco_texto=l.preco_texto,
                    vigencia=vigencia, pagina=l.pagina, arquivo=r.arquivo)
              for l in ext.linhas]
    linhas, r.descartadas = deduplicar(linhas, forn_chave)
    conferir(linhas, paginas, formato, forn_chave)
    for linha in linhas:
        if ext.discordantes[(texto(linha.produto), texto(linha.variacao), linha.preco)] > 0:
            linha.marcar(MOTIVO_DISCORDA)
    r.alertas.extend(cobertura(linhas, paginas, formato))

    na_base = ctx.base.contar_itens(forn_chave)
    r.mudancas = ctx.base.classificar(linhas, forn_chave, agora.date())
    novos, sumidos = r.contagem("novo"), r.contagem("sumiu")
    if (linhas and na_base and Decimal(novos) / len(linhas) > config.LIMITE_NOME_DESALINHADO
            and Decimal(sumidos) / na_base > config.LIMITE_NOME_DESALINHADO):
        r.alertas.append("muitos itens novos e muitos sumidos do mesmo fornecedor: "
                         "os nomes podem ter mudado; confira antes de aprovar")
    r.fornecedor, r.cnpj, r.fornecedor_chave, r.linhas = fornecedor, ext.cnpj, forn_chave, linhas


def processar_arquivo(nome: str, dados: bytes, ctx: Contexto, agora: datetime | None = None) -> ResultadoArquivo:
    agora = agora or _agora()
    try:
        arquivo = validar(nome, dados)
    except Recusado as erro:
        return _recusado(nome_seguro(nome), hashlib.sha256(dados).hexdigest(), erro.motivo, agora)

    anterior = ctx.base.buscar(sha=arquivo.sha256)
    if anterior is not None:
        return anterior
    try:
        paginas = ler_paginas(arquivo)
    except Recusado as erro:
        return _recusado(arquivo.nome, arquivo.sha256, erro.motivo, agora)
    hash_conteudo = _hash_conteudo(paginas)
    if hash_conteudo:
        anterior = ctx.base.buscar(hash_conteudo=hash_conteudo)
        if anterior is not None:
            copia = anterior.model_copy(update=dict(
                arquivo=arquivo.nome, sha256=arquivo.sha256, aprovado_em=None,
                alertas=[*anterior.alertas, f"mesmo conteúdo de {anterior.arquivo}"]))
            ctx.base.registrar(copia)
            return copia

    formato = detectar_formato([p.texto for p in paginas])
    alertas_herdados: list[str] = []
    for _tentativa in range(2):
        r = ResultadoArquivo(arquivo=arquivo.nome, sha256=arquivo.sha256, hash_conteudo=hash_conteudo,
                             paginas=len(paginas), caminho="ia-texto", alertas=list(alertas_herdados),
                             processado_em=agora)
        try:
            ext = _extrair(paginas, formato, ctx, r)
        except Recusado as erro:
            return _recusado(arquivo.nome, arquivo.sha256, erro.motivo, agora)
        except anthropic.APIError as erro:
            return _recusado(arquivo.nome, arquivo.sha256, f"falha ao chamar a IA ({type(erro).__name__})", agora)
        _montar(r, ext, paginas, formato, ctx, agora)
        promovido = ext.mapa_promovido
        if (promovido is not None and r.linhas
                and Decimal(r.para_conferir) / len(r.linhas) > config.LIMITE_CONFERIR_QUEBRA):
            ctx.mapas.remover(promovido)
            alertas_herdados.append("mapa deixou de servir (muitas linhas para conferir); arquivo lido pela IA")
            continue
        if promovido is not None:
            promovido.pendentes[arquivo.sha256] = len(r.linhas)
            ctx.mapas.salvar(promovido)
        break

    if ext.parcial:
        r.alertas.append("páginas não lidas; o arquivo não foi guardado e pode ser reenviado")
        return r
    ctx.base.registrar(r)
    return r


def aprovar(sha: str, ctx: Contexto, agora: datetime | None = None) -> ResultadoArquivo:
    """A pessoa conferiu: grava na base e conta para o aprendizado do mapa."""
    r = ctx.base.aprovar(sha, agora or _agora())
    ctx.mapas.aprovar(sha)
    return r

"""Orquestra um arquivo do começo ao fim, e a aprovação.

portão → já processado? → leitura → mapa promovido ou IA → conferência → comparação com a base
"""

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

import anthropic

from extrator import config
from extrator.aprendizado import MapaStore, inferir
from extrator.base import Base
from extrator.conferencia import (MOTIVO_FORA_DE_LINHA, MOTIVO_INSTRUCAO, MOTIVO_MEDIDAS, cobertura, conferir,
                                  deduplicar, tem_instrucao)
from extrator.ia import LinhaIA, ResultadoIA, custo_usd
from extrator.leitura import ler_paginas
from extrator.mapa import Mapa, Quebra, aplicar, assinatura, mesmas_linhas
from extrator.modelos import Condicao, Linha, Pagina, ResultadoArquivo, Revisada
from extrator.normalizar import fornecedor as chave_fornecedor
from extrator.normalizar import (Formato, _grafia_de_medida, chave, cnpj_confirmado, converter_periodo, converter_preco, data_confirmada,
                                 detectar_formato, detectar_moeda, moedas_citadas, encontrar_validade, encontrar_vigencia,
                                 medidas_em_cm, medidas_no_texto, texto, trecho_de_data, trocar_codigos,
                                 unidade_e_ordem_no_texto, unidade_no_texto)
from extrator.portao import Recusado, nome_seguro, validar

MOTIVO_DISCORDA = "mapa e IA discordam nesta linha"
MOTIVO_ERRATA = "preço corrigido por errata"
MOTIVO_FORA_DE_CONTEXTO = "página marcada como fora de contexto"
MOTIVO_NAO_E_TABELA = "o documento pode não ser uma tabela de preços de fornecedor"
MOTIVO_SEM_MOEDA = "moeda não identificada no documento"
MOTIVO_RISCADO = "item ou preço riscado no documento"
MOTIVO_DATA_NA_VARIACAO = "a variação traz uma data: confira se é o período do preço"
MOTIVO_DATA_NA_OBSERVACAO = "a observação traz uma data que não entrou na vigência: confira"
_RISCADO = re.compile(r"\briscad[oa]s?\b")
# na observação, sem acento: "sai de linha em 31/03/2027"; sem data, ou "fora de linha", não aceita pedido novo
_SAI_DE_LINHA = re.compile(r"\b(sai|saem|saira|sairao|saindo) de linha\b|\bdescontinuad")
_FORA_DE_LINHA = re.compile(r"\bfora de linha\b|\bnao (se )?fabrica(mos)? mais\b|\bsem pedidos? novos?\b"
                            r"|\bnao aceita(mos)? (novos? )?pedidos?\b")
ALERTA_SEM_MOEDA = "moeda não identificada: preencha a coluna Moeda antes de aprovar"
RECUSA_NAO_E_TABELA = "Este arquivo não parece ser uma tabela de preços de fornecedor."
RECUSA_SEM_PRECOS = "Não encontrei preços neste arquivo."
RECUSA_SERVICO = "Este arquivo parece ser uma tabela de frete ou de serviço, não de produtos."
RECUSA_ILEGIVEL = "Não consegui ler o arquivo: a imagem está ilegível. Envie uma versão mais nítida."
RECUSA_EM_BRANCO = "O arquivo está em branco."
RECUSA_FALHA_API = "Não consegui consultar a IA agora. Tente de novo em alguns minutos."


@dataclass
class Contexto:
    base: Base
    mapas: MapaStore
    ia: object | None  # ExtratorIA, ou qualquer objeto com .modelo e .extrair(paginas)


@dataclass
class _Extracao:
    fornecedor: str
    cnpj: str | None
    vigencia_inicio: str | None
    linhas: list[LinhaIA]
    valida_ate: str | None = None
    moeda: str | None = None
    fora_de_contexto: list[int] = field(default_factory=list)
    com_instrucao: list[int] = field(default_factory=list)
    discordantes: Counter = field(default_factory=Counter)
    mapa_promovido: Mapa | None = None
    parcial: bool = False
    e_tabela: bool = True
    condicoes: list = field(default_factory=list)
    ordem_medidas: str | None = None
    unidade_medidas: str | None = None
    legendas: list = field(default_factory=list)


def _agora() -> datetime:
    return datetime.now().replace(microsecond=0)


def _recusado(nome: str, sha: str, motivo: str, agora: datetime) -> ResultadoArquivo:
    return ResultadoArquivo(arquivo=nome, sha256=sha, caminho="recusado", recusa=motivo, processado_em=agora)


def _hash_conteudo(paginas: list[Pagina]) -> str | None:
    if not paginas or not all(p.tem_texto for p in paginas):
        return None
    return hashlib.sha256(texto(" ".join(p.texto for p in paginas)).encode("utf-8")).hexdigest()


def _hash_linhas(linhas: list[Linha], fornecedor: str) -> str | None:
    """Itens e preços extraídos, sem a vigência: o mesmo conteúdo em outro formato (escaneado, outro layout).
    Vale o nome do fornecedor, porque o CNPJ só se confirma com texto, e as palavras de produto e variação
    juntas, sem o código: a IA pode dividir "Alvorada Base box" + "Casal" de outro jeito em cada leitura."""
    itens = sorted(" ".join(sorted(re.findall(r"\w+", texto(f"{l.produto} {l.variacao or ''}")))) + f"|{l.preco}|{l.moeda}"
                   for l in linhas)
    if not itens:
        return None
    return hashlib.sha256("\n".join([chave_fornecedor(fornecedor), *itens]).encode("utf-8")).hexdigest()


def _paginas_uteis(paginas: list[Pagina]) -> tuple[list[Pagina], list[str]]:
    """Tira as páginas em branco e as que repetem o texto de uma anterior: não vão para a IA."""
    uteis, vistas, alertas = [], {}, []
    for p in paginas:
        if p.em_branco:
            continue
        chave_texto = texto(p.texto) if p.tem_texto else None
        if chave_texto in vistas:
            alertas.append(f"página {p.numero} repete a página {vistas[chave_texto]}")
            continue
        if chave_texto:
            vistas[chave_texto] = p.numero
        uteis.append(p)
    return uteis, alertas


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
        raise Recusado("Este arquivo precisa da IA, e nenhuma chave da Anthropic está configurada.")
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
                             mapa_promovido=mapa, ordem_medidas=mapa.ordem_medidas,
                             unidade_medidas=mapa.unidade_medidas, legendas=list(mapa.legendas))

    res = _usar_ia(paginas, ctx, r)
    if not res.e_tabela and res.motivo_se_nao_for_tabela == "servico":
        raise Recusado(RECUSA_SERVICO)
    if not res.linhas and not res.paginas_falhas:
        if res.motivo_se_nao_for_tabela == "ilegivel":
            raise Recusado(RECUSA_ILEGIVEL)
        sem_precos = res.e_tabela or res.motivo_se_nao_for_tabela == "sem_precos"
        raise Recusado(RECUSA_SEM_PRECOS if sem_precos else RECUSA_NAO_E_TABELA)
    cnpj = cnpj_confirmado(res.cnpj, paginas)
    extracao = _Extracao(res.fornecedor, cnpj, res.vigencia_inicio, res.linhas, valida_ate=res.valida_ate, moeda=res.moeda,
                         fora_de_contexto=res.paginas_fora_de_contexto, com_instrucao=res.paginas_com_instrucao,
                         parcial=bool(res.paginas_falhas),
                         e_tabela=res.e_tabela, condicoes=res.condicoes, ordem_medidas=res.ordem_medidas,
                         unidade_medidas=res.unidade_medidas, legendas=res.legendas)
    if promovido_sem_texto:  # o mapa fica intacto: só roda com texto em todas as páginas
        r.estado_mapa = "promovido, não usado: página sem texto"
        return extracao
    if mapa is not None:  # em experiência: IA e mapa rodam juntos
        try:
            linhas_mapa = aplicar(mapa, paginas)
        except Quebra:
            linhas_mapa = []
        if mesmas_linhas(linhas_mapa, res.linhas, formato):
            mapa.pendentes[r.sha256] = len(res.linhas)
            # a edição nova pode mudar a legenda ou a unidade: o mapa guarda as da leitura mais recente
            mapa.ordem_medidas, mapa.unidade_medidas, mapa.legendas = (res.ordem_medidas, res.unidade_medidas,
                                                                       res.legendas)
            ctx.mapas.salvar(mapa)
            r.mapa_id, r.estado_mapa = mapa.id, mapa.descricao_estado()
            return extracao
        extracao.discordantes = assinatura(res.linhas, formato) - assinatura(linhas_mapa, formato)
        r.alertas.append("mapa em experiência discordou da IA e foi descartado")
        ctx.mapas.remover(mapa)

    novo = inferir(paginas, res.linhas, res.fornecedor, cnpj, formato)
    if novo is not None:  # a leitura sem IA não acha a ordem, a unidade nem a legenda: guarda as desta leitura
        novo.ordem_medidas, novo.unidade_medidas, novo.legendas = res.ordem_medidas, res.unidade_medidas, res.legendas
        ctx.mapas.salvar(novo)
        r.mapa_id, r.estado_mapa = novo.id, "novo"
    elif not all(p.tem_texto for p in paginas):
        r.estado_mapa = "não aprendido: página sem texto"
    else:
        r.estado_mapa = "não aprendido: layout não reproduzido"
    return extracao


def _data(bruto: str | None, documento: str, achada, com_imagem: bool, nome: str, alertas: list[str],
          fim: bool = False):
    """A data da IA só vale se estiver escrita no texto; senão, a que o código achar; senão, a lida de imagem."""
    data = data_confirmada(bruto, documento, fim) or achada
    if data is None and com_imagem and (data := converter_periodo(bruto, fim)) is not None:
        alertas.append(f"{nome} lida de imagem ({data:%d/%m/%Y}): confira")
    return data


def _promocao(linha: Linha, l: LinhaIA, documento: str, com_imagem: bool, formato: Formato, hoje):
    """Promoção vencida usa o preço normal; em vigor, a linha vale até o fim, e o fim volta para a linha
    com o preço normal, que vale a partir do dia seguinte."""
    linha.observacao = "; ".join(filter(None, [linha.observacao, f"promoção até {l.promocao_ate.strip()}"]))
    fim = (data_confirmada(l.promocao_ate, documento, fim=True)
           or (converter_periodo(l.promocao_ate, fim=True) if com_imagem else None))
    if fim is None:
        linha.marcar(f"fim da promoção '{l.promocao_ate}' não confirmado no documento")
    elif fim < hoje and l.preco_normal_texto:
        linha.preco_texto = l.preco_normal_texto
        linha.preco = converter_preco(l.preco_normal_texto, formato)
        linha.marcar(f"promoção vencida em {fim:%d/%m/%Y}; usado o preço normal")
    elif fim < hoje:
        linha.marcar(f"promoção vencida em {fim:%d/%m/%Y}")
    else:
        linha.vigencia_fim = fim
        return fim
    return None


def _data_da_linha(bruto: str, documento: str, inicio, com_imagem: bool, fim: bool = False):
    """Data de um preço, se estiver escrita no documento. "1/4", sem ano, vale com o ano da tabela (ou o
    seguinte, se cair antes do início dela)."""
    data = data_confirmada(bruto, documento, fim)
    sem_ano = re.fullmatch(r"(\d{1,2})/(\d{1,2})", bruto.strip())
    if data is None and sem_ano and inicio is not None:
        dia, mes = map(int, sem_ano.groups())
        escritas = {tuple(map(int, m)) for m in re.findall(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d]|/\d)", documento)}
        if (dia, mes) in escritas:
            try:
                data = date(inicio.year, mes, dia)
            except ValueError:
                return None
            if data < inicio:
                data = data.replace(year=inicio.year + 1)
    if data is None and com_imagem:
        data = converter_periodo(bruto, fim)
    return data


def _periodo(linha: Linha, l: LinhaIA, documento: str, inicio, com_imagem: bool) -> bool:
    """Preço com data própria (coluna "a partir de 1/4", reajuste anunciado, promoção que começa depois): a
    linha vale a partir dela e até ela, se a data estiver no documento. Devolve se a linha tem data própria."""
    notas = []
    if _limpo(l.vale_de):
        d = _data_da_linha(l.vale_de, documento, inicio, com_imagem)
        if d is None:
            linha.marcar(f"início do preço '{l.vale_de.strip()}' não confirmado no documento")
        else:
            linha.vigencia = d
            notas.append(f"vale a partir de {d:%d/%m/%Y}")
    if _limpo(l.vale_ate):
        d = _data_da_linha(l.vale_ate, documento, inicio, com_imagem, fim=True)
        if d is None:
            linha.marcar(f"fim do preço '{l.vale_ate.strip()}' não confirmado no documento")
        else:
            linha.vigencia_fim = min(filter(None, [linha.vigencia_fim, d]))
            notas.append(f"vale até {d:%d/%m/%Y}")
    linha.observacao = "; ".join(filter(None, [linha.observacao, *notas])) or None
    return bool(_limpo(l.vale_de) or _limpo(l.vale_ate))


def _encadear(linhas: list[Linha], forn_chave: str, com_data: set[int], fim_tabela) -> None:
    """Preços do mesmo item com inícios diferentes: cada um vale até a véspera do seguinte. O último preço
    com data própria vale até o fim da tabela, quando ela tem fim."""
    por_item = defaultdict(list)
    for l in linhas:
        por_item[chave(forn_chave, l.codigo, l.produto, l.variacao)].append(l)
    for grupo in por_item.values():
        inicios = sorted({l.vigencia for l in grupo if l.vigencia})
        for l in grupo:
            seguinte = next((d for d in inicios if l.vigencia and d > l.vigencia), None)
            if l.vigencia_fim is None and seguinte is not None:
                l.vigencia_fim = seguinte - timedelta(days=1)
            elif l.vigencia_fim is None and id(l) in com_data and fim_tabela is not None:
                l.vigencia_fim = fim_tabela


def _saida_de_linha(linha: Linha, documento: str, com_imagem: bool, hoje) -> None:
    """"Sai de linha em <data>": a linha vale até a data, se ela está no documento. Sem data, ou "fora de
    linha", o item não aceita pedido novo: a pessoa confere."""
    observacao = texto(linha.observacao)
    data = trecho_de_data(observacao) if _SAI_DE_LINHA.search(observacao) else None
    if data is None:
        if _SAI_DE_LINHA.search(observacao) or _FORA_DE_LINHA.search(observacao):
            linha.marcar(MOTIVO_FORA_DE_LINHA)
        return
    fim = data_confirmada(data, documento, fim=True) or (converter_periodo(data, fim=True) if com_imagem else None)
    if fim is None:
        linha.marcar(f"data de saída de linha '{data}' não confirmada no documento")
    elif fim < hoje:
        linha.marcar(f"saiu de linha em {fim:%d/%m/%Y}")
    else:
        linha.vigencia_fim = min(filter(None, [linha.vigencia_fim, fim]))


def _medidas(linha: Linha, l: LinhaIA, ext: _Extracao, confirmadas: tuple[str | None, str | None],
             documento: str, texto_pagina: str, com_imagem: bool) -> None:
    """Medidas como estão no PDF e, se estiverem na página, em cm por coluna. A ordem e a unidade só valem se
    o documento as declarar. Página de imagem não tem texto para conferir: vale o que a IA leu, e a linha já
    vai para conferir pela leitura de imagem."""
    linha.medidas = _limpo(l.medidas)
    if linha.medidas is None:
        return
    if com_imagem:
        ordem, unidade = ext.ordem_medidas, ext.unidade_medidas
    elif not medidas_no_texto(linha.medidas, texto_pagina) or not unidade_no_texto(linha.medidas, documento):
        linha.marcar(MOTIVO_MEDIDAS)
        return
    else:
        ordem, unidade = confirmadas
    linha.largura, linha.profundidade, linha.altura = medidas_em_cm(linha.medidas, ordem, unidade)


def _tamanho_na_variacao(linhas: list[Linha], forn_chave: str) -> None:
    """Linhas do mesmo item que só as medidas diferenciam (puxador de 128 e de 160 mm, a mesma mesa em dois
    tamanhos): as medidas entram na variação. Sem isso, viram conflito e se juntam num item só na base."""
    chaves = [chave(forn_chave, l.codigo, l.produto, l.variacao) for l in linhas]
    medidas = defaultdict(set)
    for k, l in zip(chaves, linhas):
        medidas[k].add(_grafia_de_medida(l.medidas))
    for k, l in zip(chaves, linhas):
        if l.medidas and len(medidas[k]) > 1:
            l.variacao = ", ".join(filter(None, [l.variacao, l.medidas]))
            if l.variacao_material:
                l.variacao_material = f"{l.variacao_material}, {l.medidas}"


def _legendas(ext: _Extracao, paginas: list[Pagina], alertas: list[str]) -> list[tuple[str, str]]:
    """Os pares em que o significado vem logo depois do código em alguma página ("G1 - Linho", "Grade 1: Couro",
    mesmo quebrado em duas linhas). O que não se confirma, ou tem cara de instrução, não troca a variação."""
    corridos = [texto(p.texto) for p in paginas]

    def junto(codigo: str, significado: str) -> bool:
        c, s = (re.escape(texto(x)) for x in (codigo, significado))
        return any(re.search(rf"(?<!\w){c}(?!\w)[\W_]{{0,20}}{s}(?!\w)", t) for t in corridos)
    validas: dict[str, tuple[str, str]] = {}
    vistas = set()  # a mesma legenda pode vir em mais de um lote
    for g in ext.legendas:
        codigo, significado = g.codigo.strip(), g.significado.strip()
        if not codigo or not significado or texto(codigo) == texto(significado) or (texto(codigo), texto(significado)) in vistas:
            continue
        vistas.add((texto(codigo), texto(significado)))
        if texto(codigo) in validas:
            continue
        if not tem_instrucao(significado) and junto(codigo, significado):
            validas[texto(codigo)] = (codigo, significado)
        else:
            alertas.append(f"legenda \"{codigo}: {significado}\" não achada no texto: a variação ficou com o código")
    return list(validas.values())


def _montar(r: ResultadoArquivo, ext: _Extracao, paginas: list[Pagina], formato: Formato,
            ctx: Contexto, agora: datetime) -> None:
    documento = "\n".join(p.texto for p in paginas)
    com_imagem = {p.numero for p in paginas if p.imagem_png_b64}
    inicio = _data(ext.vigencia_inicio, documento, encontrar_vigencia(documento), bool(com_imagem), "vigência",
                   r.alertas)
    if inicio is None:
        r.alertas.append("vigência não encontrada no PDF; coluna Vigência início em branco")
    fim = _data(ext.valida_ate, documento, encontrar_validade(documento), bool(com_imagem), "validade", r.alertas,
                fim=True)
    # o sinal no texto vale mais; sem ele, a moeda que a IA indicar (imagem, país do fornecedor); senão, a pessoa diz
    # a linha pode ter moeda própria (coluna "FOB US$" numa tabela em reais), com o formato de número dela
    textos = [p.texto for p in paginas]
    moeda_doc = detectar_moeda(textos) or ext.moeda
    formato = detectar_formato(textos, moeda_doc)  # a moeda da IA (página de imagem) também decide o formato
    moeda_de = lambda l: l.moeda or moeda_doc
    moedas = {moeda_de(l) for l in ext.linhas}
    formatos = {m: detectar_formato([l.preco_texto for l in ext.linhas if moeda_de(l) == m], m)
                for m in moedas if m and m != moeda_doc}
    formato_de = lambda l: formatos.get(moeda_de(l), formato)
    if None in moedas:
        r.alertas.append(ALERTA_SEM_MOEDA)
    citadas = moedas_citadas(textos)
    for m in sorted(moedas - {None, "BRL"}):
        origem = "" if m in citadas else " (indicada pela IA, sem sinal de moeda no texto)"
        r.alertas.append(f"preços em {m}{origem}: a planilha não converte moeda")
    fornecedor = ext.fornecedor.strip()
    forn_chave = ctx.base.resolver_fornecedor(fornecedor, ext.cnpj)
    legendas = _legendas(ext, paginas, r.alertas)
    texto_da_pagina = {p.numero: p.texto for p in paginas}
    medidas_confirmadas = unidade_e_ordem_no_texto(ext.ordem_medidas, ext.unidade_medidas, documento)
    linhas, com_data = [], set()
    for l in ext.linhas:
        linha = Linha(fornecedor=fornecedor, cnpj=ext.cnpj, codigo=_limpo(l.codigo), produto=l.produto.strip(),
                      variacao=_limpo(l.variacao), unidade=_limpo(l.unidade),
                      preco=converter_preco(l.preco_texto, formato_de(l)), preco_texto=l.preco_texto, moeda=moeda_de(l),
                      vigencia=inicio, pagina=l.pagina, arquivo=r.arquivo,
                      observacao=_limpo(l.observacao))
        _medidas(linha, l, ext, medidas_confirmadas, documento, texto_da_pagina.get(l.pagina, ""),
                 l.pagina in com_imagem)
        trocado = trocar_codigos(linha.variacao, legendas)
        if trocado:
            linha.variacao_material, codigos = trocado
            linha.grade = " / ".join(codigos)
        data_propria = _periodo(linha, l, documento, inicio, l.pagina in com_imagem)
        fim_promocao = None
        if l.promocao_ate:
            fim_promocao = _promocao(linha, l, documento, l.pagina in com_imagem, formato_de(l), agora.date())
        _saida_de_linha(linha, documento, l.pagina in com_imagem, agora.date())
        if l.pagina in ext.com_instrucao:
            linha.marcar(MOTIVO_INSTRUCAO)
        if l.corrigido_por_errata:
            linha.marcar(MOTIVO_ERRATA)
        if _limpo(l.inconsistencia):
            linha.marcar(f"documento inconsistente: {l.inconsistencia.strip()}")
        if l.pagina in ext.fora_de_contexto:
            linha.marcar(MOTIVO_FORA_DE_CONTEXTO)
        if linha.moeda is None:
            linha.marcar(MOTIVO_SEM_MOEDA)
        if l.riscado or _RISCADO.search(texto(l.observacao or "")):  # a IA às vezes só diz na observação
            linha.marcar(MOTIVO_RISCADO)
        if not ext.e_tabela:
            linha.marcar(MOTIVO_NAO_E_TABELA)
        # data que ficou só no texto: quem revisa precisa ver que ela não entrou na vigência
        if trecho_de_data(linha.variacao):
            linha.marcar(MOTIVO_DATA_NA_VARIACAO)
        if (trecho_de_data(l.observacao) and not (data_propria or l.promocao_ate)
                and linha.vigencia_fim is None):
            linha.marcar(MOTIVO_DATA_NA_OBSERVACAO)
        linhas.append(linha)
        if data_propria:
            com_data.add(id(linha))
        if fim_promocao and l.preco_normal_texto and inicio and linha.vigencia and linha.vigencia > inicio:
            linhas.append(linha.model_copy(deep=True, update=dict(  # promoção que começa depois do início
                preco=converter_preco(l.preco_normal_texto, formato_de(l)), preco_texto=l.preco_normal_texto,
                vigencia=inicio, vigencia_fim=linha.vigencia - timedelta(days=1),
                observacao=f"preço antes da promoção de {linha.vigencia:%d/%m/%Y}")))
        if fim_promocao and l.preco_normal_texto:  # uma linha por preço, cada uma com a sua vigência
            linhas.append(linha.model_copy(deep=True, update=dict(
                preco=converter_preco(l.preco_normal_texto, formato_de(l)), preco_texto=l.preco_normal_texto,
                vigencia=fim_promocao + timedelta(days=1), vigencia_fim=None,
                observacao=f"preço depois da promoção até {fim_promocao:%d/%m/%Y}")))
    _tamanho_na_variacao(linhas, forn_chave)
    linhas, r.descartadas = deduplicar(linhas, forn_chave)
    _encadear(linhas, forn_chave, com_data, fim)
    conferir(linhas, paginas, formato, forn_chave, formatos, moeda=moeda_doc)
    if fim is not None and fim < agora.date():
        vencida = f"tabela vencida em {fim:%d/%m/%Y}"
        for linha in linhas:
            linha.marcar(vencida)
        r.alertas.append(vencida)
    numeros = {p.numero for p in paginas}
    r.alertas.extend(f"página {n} não foi lida como tabela de preços: confira se há preços nela"
                     for n in sorted(set(ext.fora_de_contexto)) if n in numeros)
    r.alertas.extend(f"página {p.numero} tem números sobrepostos (preço colado sobre outro): lida pela imagem; confira"
                     for p in paginas if p.texto_sobreposto)
    r.alertas.extend(f"página {n} tem texto com cara de instrução"
                     for n in sorted(set(ext.com_instrucao)) if n in numeros)
    for linha in linhas:
        if ext.discordantes[(texto(linha.produto), texto(linha.variacao), _grafia_de_medida(linha.medidas),
                             linha.preco)] > 0:  # a mesma chave de mapa.assinatura
            linha.marcar(MOTIVO_DISCORDA)
    r.alertas.extend(cobertura(linhas, paginas, formato))
    saem = Counter(l.vigencia_fim for l in linhas if l.vigencia_fim and _SAI_DE_LINHA.search(texto(l.observacao)))
    r.alertas.extend(f"sai de linha em {d:%d/%m/%Y}: {n} {'item' if n == 1 else 'itens'}"
                     for d, n in sorted(saem.items()))
    textos_pagina = {p.numero: texto(p.texto) for p in paginas if p.tem_texto}
    r.condicoes = [Condicao(pagina=c.pagina, texto=c.texto.strip(),
                            confirmada=texto(c.texto) in textos_pagina.get(c.pagina, ""))
                   for c in ext.condicoes if c.texto.strip()]

    na_base = ctx.base.contar_itens(forn_chave)
    r.mudancas = ctx.base.classificar(linhas, forn_chave, agora.date())
    novos, sumidos = r.contagem("novo"), r.contagem("sumiu")
    if (linhas and na_base and Decimal(novos) / len(linhas) > config.LIMITE_NOME_DESALINHADO
            and Decimal(sumidos) / na_base > config.LIMITE_NOME_DESALINHADO):
        r.alertas.append("muitos itens novos e muitos sumidos do mesmo fornecedor: "
                         "os nomes podem ter mudado; confira antes de aprovar")
    r.fornecedor, r.cnpj, r.fornecedor_chave, r.linhas = fornecedor, ext.cnpj, forn_chave, linhas
    r.hash_linhas = _hash_linhas(linhas, fornecedor)


_SEM_CUSTO = dict(tokens_entrada=0, tokens_saida=0, custo_usd=Decimal("0"))  # repetido achado antes da IA


def processar_arquivo(nome: str, dados: bytes, ctx: Contexto, agora: datetime | None = None) -> ResultadoArquivo:
    agora = agora or _agora()
    try:
        arquivo = validar(nome, dados)
    except Recusado as erro:
        return _recusado(nome_seguro(nome), hashlib.sha256(dados).hexdigest(), erro.motivo, agora)

    anterior = ctx.base.buscar(sha=arquivo.sha256)
    if anterior is not None:
        if anterior.arquivo != arquivo.nome:  # o mesmo arquivo, renomeado
            return anterior.model_copy(update=dict(arquivo=arquivo.nome, original=anterior.arquivo, **_SEM_CUSTO))
        return anterior.model_copy(update=_SEM_CUSTO)
    try:
        paginas = ler_paginas(arquivo)
    except Recusado as erro:
        return _recusado(arquivo.nome, arquivo.sha256, erro.motivo, agora)
    if all(p.em_branco for p in paginas):
        return _recusado(arquivo.nome, arquivo.sha256, RECUSA_EM_BRANCO, agora)
    hash_conteudo = _hash_conteudo(paginas)
    if hash_conteudo:
        anterior = ctx.base.buscar(hash_conteudo=hash_conteudo)
        if anterior is not None:
            copia = anterior.model_copy(update=dict(
                arquivo=arquivo.nome, sha256=arquivo.sha256, aprovado_em=None, original=anterior.arquivo, **_SEM_CUSTO))
            ctx.base.registrar(copia)
            return copia

    textos = [p.texto for p in paginas]
    formato = detectar_formato(textos, detectar_moeda(textos))
    uteis, alertas_herdados = _paginas_uteis(paginas)
    for _tentativa in range(2):
        r = ResultadoArquivo(arquivo=arquivo.nome, sha256=arquivo.sha256, hash_conteudo=hash_conteudo,
                             paginas=len(paginas), caminho="ia-texto", alertas=list(alertas_herdados),
                             processado_em=agora)
        try:
            ext = _extrair(uteis, formato, ctx, r)
        except (Recusado, anthropic.APIError) as erro:
            motivo = erro.motivo if isinstance(erro, Recusado) else RECUSA_FALHA_API
            recusa = _recusado(arquivo.nome, arquivo.sha256, motivo, agora)
            # o que a IA já gastou continua contando no custo
            recusa.tokens_entrada, recusa.tokens_saida, recusa.custo_usd = r.tokens_entrada, r.tokens_saida, r.custo_usd
            return recusa
        _montar(r, ext, uteis, formato, ctx, agora)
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
    anterior = ctx.base.buscar(hash_linhas=r.hash_linhas) if r.hash_linhas else None
    if anterior is not None:  # o custo é o desta leitura, que descobriu a repetição
        copia = anterior.model_copy(update=dict(
            arquivo=arquivo.nome, sha256=arquivo.sha256, aprovado_em=None, original=anterior.arquivo,
            tokens_entrada=r.tokens_entrada, tokens_saida=r.tokens_saida, custo_usd=r.custo_usd))
        ctx.base.registrar(copia)
        return copia
    ctx.base.registrar(r)
    return r


def aprovar(sha: str, ctx: Contexto, agora: datetime | None = None,
            revisao: dict[int, Revisada] | None = None) -> ResultadoArquivo:
    """A pessoa conferiu: grava na base e conta para o aprendizado do mapa."""
    r = ctx.base.aprovar(sha, agora or _agora(), revisao)
    ctx.mapas.aprovar(sha)
    return r

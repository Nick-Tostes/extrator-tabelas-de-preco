"""Substitutos da API para os testes: nenhum teste padrão gasta tokens."""

from datetime import datetime

from extrator.ia import LinhaIA, ResultadoIA
from fabrica.pdfs import br

AGORA = datetime(2026, 12, 22, 10, 0)


class Uso:
    def __init__(self, entrada=1000, saida=200):
        self.input_tokens = entrada
        self.output_tokens = saida


class Resposta:
    def __init__(self, parsed, stop_reason="end_turn"):
        self.parsed_output = parsed
        self.stop_reason = stop_reason
        self.usage = Uso()


class ClienteFalso:
    """Imita `client.messages.parse`: cada chamada consome a próxima resposta da fila."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = []
        self.messages = self

    def parse(self, **kwargs):
        self.chamadas.append(kwargs)
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta


class IAFalsa:
    """Imita `ExtratorIA`: devolve as linhas configuradas e conta as chamadas."""

    modelo = "claude-sonnet-5-5"

    def __init__(self, fornecedor, linhas, cnpj=None, vigencia_inicio=None, valida_ate=None, paginas_falhas=None,
                 e_tabela=True, paginas_fora_de_contexto=None, paginas_com_instrucao=None,
                 motivo_se_nao_for_tabela=None, moeda="BRL", condicoes=None,
                 legendas=None, ordem_medidas=None, unidade_medidas=None):
        self.fornecedor, self.linhas, self.cnpj = fornecedor, linhas, cnpj
        self.vigencia_inicio, self.valida_ate, self.e_tabela = vigencia_inicio, valida_ate, e_tabela
        self.paginas_falhas = paginas_falhas or []
        self.paginas_fora_de_contexto = paginas_fora_de_contexto or []
        self.paginas_com_instrucao = paginas_com_instrucao or []
        self.motivo_se_nao_for_tabela = motivo_se_nao_for_tabela
        self.moeda = moeda
        self.condicoes = condicoes or []
        self.legendas, self.ordem_medidas, self.unidade_medidas = legendas or [], ordem_medidas, unidade_medidas
        self.chamadas = 0
        self.paginas_vistas = []

    def extrair(self, paginas):
        self.chamadas += 1
        self.paginas_vistas = list(paginas)
        return ResultadoIA(fornecedor=self.fornecedor, cnpj=self.cnpj, vigencia_inicio=self.vigencia_inicio,
                           valida_ate=self.valida_ate, e_tabela=self.e_tabela,
                           paginas_fora_de_contexto=list(self.paginas_fora_de_contexto),
                           paginas_com_instrucao=list(self.paginas_com_instrucao),
                           motivo_se_nao_for_tabela=self.motivo_se_nao_for_tabela, moeda=self.moeda,
                           condicoes=list(self.condicoes), legendas=list(self.legendas),
                           ordem_medidas=self.ordem_medidas, unidade_medidas=self.unidade_medidas,
                           linhas=list(self.linhas), tokens_entrada=1000, tokens_saida=200, paginas_falhas=list(self.paginas_falhas))


def linhas_ia(itens, pagina=1):
    return [LinhaIA(codigo=c, produto=p, variacao=v, unidade=u, preco_texto=f"R$ {br(preco)}", pagina=pagina)
            for c, p, v, u, preco in itens]


def linhas_ia_matriz(produtos, pagina=1):
    return [LinhaIA(produto=p, variacao=v, preco_texto=f"R$ {br(preco)}", pagina=pagina)
            for p, precos in produtos for v, preco in precos.items()]


def linhas_ia_agrupado(grupos, pagina=1):
    return [LinhaIA(produto=p, variacao=v, preco_texto=f"R$ {br(preco)}", pagina=pagina)
            for p, variacoes in grupos for v, preco in variacoes]

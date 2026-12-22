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

    def __init__(self, fornecedor, linhas, cnpj=None, vigencia=None, paginas_falhas=None):
        self.fornecedor, self.linhas, self.cnpj, self.vigencia = fornecedor, linhas, cnpj, vigencia
        self.paginas_falhas = paginas_falhas or []
        self.chamadas = 0
        self.paginas_vistas = []

    def extrair(self, paginas):
        self.chamadas += 1
        self.paginas_vistas = list(paginas)
        return ResultadoIA(fornecedor=self.fornecedor, cnpj=self.cnpj, vigencia=self.vigencia,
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

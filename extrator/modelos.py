"""Formatos de dados que circulam entre as etapas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, NamedTuple

from pydantic import BaseModel, Field

from extrator import config

Status = Literal["OK", "CONFERIR"]
Classificacao = Literal["novo", "igual", "alterado", "conflito", "sumiu"]
Caminho = Literal["mapa", "ia-texto", "ia-imagem", "misto", "recusado"]
MOEDAS = ("BRL", "USD", "EUR")


class Revisada(NamedTuple):
    """O que a pessoa deixou numa linha OK da planilha revisada."""
    preco: Decimal
    moeda: str | None


class Pagina(BaseModel):
    numero: int
    texto: str = ""
    imagem_png_b64: str | None = None
    em_branco: bool = False
    texto_sobreposto: bool = False  # números diferentes no mesmo lugar (preço colado sobre outro): vai como imagem
    tabelas_linhas: list[list[list[str]]] = Field(default_factory=list)
    tabelas_texto: list[list[list[str]]] = Field(default_factory=list)

    @property
    def tem_texto(self) -> bool:
        """Há texto para conferir o que a IA leu. Página que foi como imagem não tem."""
        return self.imagem_png_b64 is None and len("".join(self.texto.split())) >= config.MIN_CARACTERES_TEXTO


class Linha(BaseModel):
    fornecedor: str
    cnpj: str | None = None
    codigo: str | None = None
    produto: str
    variacao: str | None = None  # como está no PDF: é com ela que o preço é conferido e o item é achado na base
    variacao_material: str | None = None  # a variação com o código da legenda trocado pelo material
    grade: str | None = None  # o código da legenda, como está na variação ("Grade 1")
    medidas: str | None = None  # como estão no PDF
    largura: Decimal | None = None  # em cm
    profundidade: Decimal | None = None
    altura: Decimal | None = None
    unidade: str | None = None
    preco: Decimal | None
    preco_texto: str
    moeda: str | None = "BRL"  # nada: o documento não diz a moeda
    vigencia: date | None = None
    vigencia_fim: date | None = None  # promoção que acaba, item que sai de linha
    pagina: int
    arquivo: str
    status: Status = "OK"
    motivos: list[str] = Field(default_factory=list)
    observacao: str | None = None

    @property
    def variacao_exibida(self) -> str | None:
        return self.variacao_material or self.variacao

    def marcar(self, motivo: str) -> None:
        self.status = "CONFERIR"
        if motivo not in self.motivos:
            self.motivos.append(motivo)


class Mudanca(BaseModel):
    classificacao: Classificacao
    fornecedor: str
    codigo: str | None = None
    produto: str
    variacao: str | None = None
    variacao_material: str | None = None
    preco_anterior: Decimal | None = None
    preco_novo: Decimal | None = None
    moeda: str | None = "BRL"  # nada: o documento não diz a moeda
    vigencia_anterior: date | None = None
    vigencia_nova: date | None = None
    vigencia_fim_nova: date | None = None
    status: str | None = None  # o da linha deste envio (OK ou CONFERIR); sumiu não tem linha

    @property
    def variacao_pct(self) -> Decimal | None:
        if self.preco_anterior and self.preco_novo is not None:
            return (self.preco_novo - self.preco_anterior) / self.preco_anterior * 100
        return None


class Condicao(BaseModel):
    """Condição geral do documento (imposto, frete, pagamento), como está escrita."""
    pagina: int
    texto: str
    confirmada: bool  # o texto está na página


class ResultadoArquivo(BaseModel):
    arquivo: str
    sha256: str
    hash_conteudo: str | None = None
    hash_linhas: str | None = None  # dos itens e preços extraídos: acha o mesmo conteúdo em outro formato
    fornecedor: str | None = None
    cnpj: str | None = None
    fornecedor_chave: str | None = None
    paginas: int = 0
    caminho: Caminho
    linhas: list[Linha] = Field(default_factory=list)
    condicoes: list[Condicao] = Field(default_factory=list)
    mudancas: list[Mudanca] = Field(default_factory=list)
    descartadas: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    custo_usd: Decimal | None = None
    alertas: list[str] = Field(default_factory=list)
    mapa_id: str | None = None
    estado_mapa: str | None = None
    recusa: str | None = None
    processado_em: datetime
    aprovado_em: datetime | None = None
    repetido: bool = False
    original: str | None = None  # arquivo de mesmo conteúdo processado antes

    @property
    def para_conferir(self) -> int:
        return sum(1 for linha in self.linhas if linha.status == "CONFERIR")

    def contagem(self, classificacao: str) -> int:
        return sum(1 for m in self.mudancas if m.classificacao == classificacao)

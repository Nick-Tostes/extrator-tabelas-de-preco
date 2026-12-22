"""Primeira barreira: decide se o arquivo pode ser lido."""

import hashlib
import re
from dataclasses import dataclass

from extrator import config


class Recusado(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True)
class ArquivoAceito:
    nome: str
    dados: bytes
    sha256: str


def nome_seguro(nome: str) -> str:
    base = re.split(r"[\\/]", nome or "")[-1]
    base = re.sub(r"[^\w.\- ]", "_", base).strip(" .")
    return (base or "arquivo.pdf")[:120]


def validar(nome: str, dados: bytes) -> ArquivoAceito:
    if not dados:
        raise Recusado("O arquivo está vazio.")
    if len(dados) > config.LIMITE_BYTES:
        raise Recusado(f"O arquivo passa de {config.LIMITE_BYTES / 1024 / 1024:g} MB, o limite deste sistema.")
    if b"%PDF-" not in dados[:1024]:
        raise Recusado("O arquivo não é um PDF válido.")
    return ArquivoAceito(nome_seguro(nome), dados, hashlib.sha256(dados).hexdigest())

"""Lê o PDF num processo separado, com tempo e memória limitados.

Se o arquivo travar ou estourar a memória, morre só o processo filho.
"""

import json
import subprocess
import sys

from extrator import config
from extrator._leitor import DANIFICADO, TEMPO_ESGOTADO
from extrator.modelos import Pagina
from extrator.portao import ArquivoAceito, Recusado


def teto_leitura() -> float:
    """Último recurso, se o processo filho não conseguir se encerrar no prazo dele."""
    return config.TEMPO_LEITURA_S + config.TEMPO_POR_PAGINA_S * config.LIMITE_PAGINAS


def ler_paginas(arquivo: ArquivoAceito) -> list[Pagina]:
    comando = [
        sys.executable, "-I", "-m", "extrator._leitor",
        str(config.LIMITE_PAGINAS), str(config.MIN_CARACTERES_TEXTO),
        str(config.LADO_MAX_IMAGEM_PX), str(config.MEMORIA_LEITURA_BYTES),
        str(config.TEMPO_LEITURA_S), str(config.TEMPO_POR_PAGINA_S),
        str(config.POUCO_TEXTO), str(config.FIGURA_GRANDE),
    ]
    try:
        r = subprocess.run(comando, input=arquivo.dados, capture_output=True, timeout=teto_leitura())
    except subprocess.TimeoutExpired:
        raise Recusado(TEMPO_ESGOTADO) from None
    if r.returncode != 0 or not r.stdout:
        raise Recusado(DANIFICADO)
    try:
        saida = json.loads(r.stdout)
        if "erro" in saida:
            raise Recusado(saida["erro"])
        return [Pagina(**p) for p in saida["paginas"]]
    except (ValueError, TypeError, KeyError):
        raise Recusado(DANIFICADO) from None

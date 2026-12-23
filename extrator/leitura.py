"""Lê o PDF num processo separado, com tempo e memória limitados.

Se o arquivo travar ou estourar a memória, morre só o processo filho.
"""

import json
import subprocess
import sys

from extrator import config
from extrator._leitor import DANIFICADO
from extrator.modelos import Pagina
from extrator.portao import ArquivoAceito, Recusado


def tempo_leitura(tamanho_bytes: int) -> float:
    return config.TEMPO_LEITURA_S + config.TEMPO_POR_MB_S * tamanho_bytes / (1024 * 1024)


def ler_paginas(arquivo: ArquivoAceito) -> list[Pagina]:
    comando = [
        sys.executable, "-I", "-m", "extrator._leitor",
        str(config.LIMITE_PAGINAS), str(config.MIN_CARACTERES_TEXTO),
        str(config.LADO_MAX_IMAGEM_PX), str(config.MEMORIA_LEITURA_BYTES),
    ]
    try:
        r = subprocess.run(comando, input=arquivo.dados, capture_output=True, timeout=tempo_leitura(len(arquivo.dados)))
    except subprocess.TimeoutExpired:
        raise Recusado("A leitura do PDF passou do tempo limite. Envie uma versão mais leve.") from None
    if r.returncode != 0 or not r.stdout:
        raise Recusado(DANIFICADO)
    try:
        saida = json.loads(r.stdout)
        if "erro" in saida:
            raise Recusado(saida["erro"])
        return [Pagina(**p) for p in saida["paginas"]]
    except (ValueError, TypeError, KeyError):
        raise Recusado(DANIFICADO) from None

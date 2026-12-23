"""Limites e parâmetros do extrator. Tudo que muda o comportamento fica aqui."""

import os
from decimal import Decimal
from pathlib import Path

LIMITE_BYTES = 20 * 1024 * 1024
LIMITE_PAGINAS = 300
TEMPO_LEITURA_S = 60  # base; depois de contar as páginas, a leitura ganha TEMPO_POR_PAGINA_S por página
TEMPO_POR_PAGINA_S = 2  # provisório até a medição das tabelas grandes
MEMORIA_LEITURA_BYTES = 1024 * 1024 * 1024  # só vale no Linux
MIN_CARACTERES_TEXTO = 20
POUCO_TEXTO = 200  # abaixo disso, com uma figura de FIGURA_GRANDE da página ou mais, a página vai como imagem
FIGURA_GRANDE = 0.30
LADO_MAX_IMAGEM_PX = 1568
PAGINAS_POR_LOTE = 5
MAX_TOKENS_RESPOSTA = 16000

# US$ por milhão de tokens (entrada, saída). Conferido com a API e a página de preços em 22/12/2026.
PRECOS_USD_MTOK = {
    "claude-sonnet-5-6": (Decimal("2"), Decimal("10")),
    "claude-sonnet-5-5": (Decimal("2"), Decimal("10")),
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
}

CONCORDANCIAS_PARA_PROMOVER = 3
LIMITE_CONFERIR_QUEBRA = Decimal("0.20")
DESVIO_LINHAS_QUEBRA = Decimal("0.30")
LIMITE_NOME_DESALINHADO = Decimal("0.30")


def modelo_padrao() -> str:
    return os.environ.get("EXTRATOR_MODELO", "claude-sonnet-5-6")


def carregar_env(caminho: Path = Path(".env")) -> None:
    """Lê CHAVE=VALOR de um .env local, sem sobrescrever o que já está no ambiente."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():  # -sig: aceita o BOM do Bloco de Notas
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))

"""Leitura de um PDF não confiável. Roda em processo separado (ver leitura.py).

Só extrai texto, tabelas e, nas páginas sem texto, uma imagem. Não executa JavaScript,
não abre anexos e não preenche formulários.
"""

import base64
import io
import json
import os
import re
import sys
import threading

DANIFICADO = "O arquivo está danificado. Envie de novo."
TEMPO_ESGOTADO = "A leitura do PDF passou do tempo limite. Envie uma versão mais leve."


def _esgotar() -> None:
    sys.stdout.write(json.dumps({"erro": TEMPO_ESGOTADO}))
    sys.stdout.flush()
    os._exit(0)


def _prazo(segundos: float, anterior: threading.Timer | None = None) -> threading.Timer:
    """Encerra este processo quando o prazo acaba, mesmo no meio de uma página."""
    if anterior is not None:
        anterior.cancel()
    relogio = threading.Timer(max(segundos, 0), _esgotar)
    relogio.daemon = True
    relogio.start()
    return relogio


def _limitar_memoria(limite: int) -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (limite, limite))
    except (ImportError, ValueError, OSError):
        pass  # o Windows não tem RLIMIT; no servidor, o container também limita


def _eh_senha(erro: BaseException) -> bool:
    cadeia = [erro, erro.__cause__, erro.__context__]
    return any(e is not None and "Password" in type(e).__name__ for e in cadeia)


def _tabelas(pagina, ajustes=None) -> list:
    try:
        brutas = pagina.extract_tables(ajustes) if ajustes else pagina.extract_tables()
    except Exception:
        return []
    return [[[" ".join((c or "").split()) for c in linha] for linha in tabela] for tabela in brutas]


def ler(dados: bytes, limite_paginas: int, min_caracteres: int, lado_max: int,
        tempo_base: float = 60, tempo_por_pagina: float = 2) -> dict:
    import time

    import pdfplumber

    inicio = time.monotonic()
    relogio = _prazo(tempo_base)  # abrir e contar as páginas cabe no tempo base
    try:
        pdf = pdfplumber.open(io.BytesIO(dados))
        total = len(pdf.pages)
    except Exception as erro:
        return {"erro": "O PDF está protegido por senha. Envie uma versão sem senha." if _eh_senha(erro) else DANIFICADO}
    with pdf:
        if total > limite_paginas:
            return {"erro": f"O PDF tem mais de {limite_paginas} páginas, o limite deste sistema."}
        # Tabela grande leva tempo pelo número de páginas; uma página pesada sozinha estoura logo.
        relogio = _prazo(tempo_base + tempo_por_pagina * total - (time.monotonic() - inicio), relogio)
        paginas = []
        for numero, pagina in enumerate(pdf.pages, start=1):
            texto = pagina.extract_text(layout=True) or ""
            texto = "\n".join(linha.rstrip() for linha in texto.splitlines())
            texto = re.sub(r"\n{3,}", "\n\n", texto).strip("\n")
            imagem, em_branco = None, False
            if len("".join(texto.split())) < min_caracteres:
                resolucao = min(150, lado_max * 72 / max(pagina.width, pagina.height))
                figura = pagina.to_image(resolution=resolucao).original
                menor, maior = figura.convert("L").getextrema()
                em_branco = maior - menor < 10  # imagem quase uniforme: não há o que ler
                if not em_branco:
                    buf = io.BytesIO()
                    figura.save(buf, format="PNG")
                    imagem = base64.b64encode(buf.getvalue()).decode("ascii")
            paginas.append({
                "numero": numero,
                "texto": texto,
                "imagem_png_b64": imagem,
                "em_branco": em_branco,
                "tabelas_linhas": _tabelas(pagina),
                "tabelas_texto": _tabelas(pagina, {"vertical_strategy": "text", "horizontal_strategy": "text"}),
            })
    relogio.cancel()
    return {"paginas": paginas}


def main() -> None:
    limite_paginas, min_caracteres, lado_max, memoria = map(int, sys.argv[1:5])
    tempo_base, tempo_por_pagina = map(float, sys.argv[5:7])
    _limitar_memoria(memoria)
    dados = sys.stdin.buffer.read()
    try:
        saida = ler(dados, limite_paginas, min_caracteres, lado_max, tempo_base, tempo_por_pagina)
    except MemoryError:
        saida = {"erro": "O PDF exige memória demais para ser lido."}
    except Exception:
        saida = {"erro": DANIFICADO}
    sys.stdout.write(json.dumps(saida))


if __name__ == "__main__":
    main()

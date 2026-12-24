"""Desenha um fluxo Mermaid em PNG, com o mermaid oficial (versão fixa) no Edge local.

Uso: python apresentacao/desenhar_fluxo.py apresentacao/fluxo-resumo.mmd apresentacao/fluxo-resumo.png
Precisa do Playwright (pip install playwright) e do Microsoft Edge instalado.
"""
import html
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"

origem, destino = Path(sys.argv[1]), Path(sys.argv[2])
pagina = f"""<!doctype html><meta charset="utf-8"><body style="margin:0;background:#fff">
<pre class="mermaid">{html.escape(origem.read_text(encoding="utf-8"))}</pre>
<script src="{MERMAID}"></script><script>mermaid.initialize({{startOnLoad: true}});</script>"""
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    arquivo = Path(tmp) / "fluxo.html"
    arquivo.write_text(pagina, encoding="utf-8")
    navegador = p.chromium.launch(channel="msedge")
    aba = navegador.new_page(viewport={"width": 2400, "height": 1400}, device_scale_factor=2)
    aba.goto(arquivo.as_uri())
    aba.wait_for_selector("pre.mermaid svg", timeout=20000)
    if aba.locator("text=Syntax error").count():
        sys.exit("erro de sintaxe no fluxo")
    aba.locator("pre.mermaid svg").screenshot(path=str(destino))
    navegador.close()
print("fluxo:", destino)

"""Gravação e repetição das chamadas à IA, para medir o desenvolvimento sem gastar API.

1. `avaliar.py <pasta> --gravar <dir>`: roda o sistema e grava cada pedido que iria para a API
   (prompt de sistema, texto das páginas e imagens), sem chamar a API.
2. Alguém responde cada pedido no formato fixo (`<chave>.json`), ou `ClienteQueGrava` guarda a resposta
   da API real no mesmo formato.
3. `avaliar.py <pasta> --respostas <dir>`: roda o sistema repetindo as respostas gravadas.

A chave do pedido é o hash do prompt e do conteúdo, então mudar o prompt invalida a gravação.
O modelo não entra na chave. Os tokens são estimados (4 caracteres por token, 1.600 por imagem).
"""

import base64
import hashlib
import json
import typing
from pathlib import Path

from extrator.ia import FalhaIA

TOKENS_POR_IMAGEM = 1600


class _Uso:
    def __init__(self, entrada: int, saida: int):
        self.input_tokens = entrada
        self.output_tokens = saida


class _Resposta:
    def __init__(self, parsed, stop_reason: str, uso: _Uso):
        self.parsed_output = parsed
        self.stop_reason = stop_reason
        self.usage = uso


def chave(pedido: dict) -> str:
    conteudo = {"system": pedido["system"], "content": pedido["messages"][0]["content"]}
    return hashlib.sha256(json.dumps(conteudo, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:20]


def _tokens_entrada(pedido: dict) -> int:
    blocos = pedido["messages"][0]["content"]
    texto = pedido["system"] + "".join(b.get("text", "") for b in blocos)
    return len(texto) // 4 + TOKENS_POR_IMAGEM * sum(1 for b in blocos if b["type"] == "image")


def _vazio(modelo_saida):
    """Resposta neutra no formato pedido: sem linhas."""
    valores = {}
    for nome, campo in modelo_saida.model_fields.items():
        if not campo.is_required():
            continue
        tipo = typing.get_origin(campo.annotation) or campo.annotation
        valores[nome] = {list: [], bool: True, str: "", int: 0}.get(tipo)
    return modelo_saida.model_validate(valores)


class ClienteGravador:
    """Imita `client.messages.parse`: grava o pedido e devolve uma resposta vazia."""

    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.messages = self

    def parse(self, **pedido):
        k = chave(pedido)
        partes = ["# Prompt de sistema\n", pedido["system"], "\n\n# Conteúdo enviado\n"]
        for i, bloco in enumerate(pedido["messages"][0]["content"]):
            if bloco["type"] == "image":
                imagem = self.pasta / f"{k}_{i}.png"
                imagem.write_bytes(base64.b64decode(bloco["source"]["data"]))
                partes.append(f"\n[imagem da página: {imagem.name}]\n")
            else:
                partes.append(bloco["text"] + "\n")
        (self.pasta / f"{k}.md").write_text("".join(partes), encoding="utf-8")
        esquema = pedido["output_format"].model_json_schema()
        (self.pasta / f"{k}.esquema.json").write_text(json.dumps(esquema, ensure_ascii=False, indent=1), encoding="utf-8")
        return _Resposta(_vazio(pedido["output_format"]), "end_turn", _Uso(_tokens_entrada(pedido), 0))


class ClienteQueGrava:
    """Chama a API de verdade e guarda cada resposta completa como `<chave>.json`, no formato que
    `ClienteGravado` lê: a rodada pode ser repetida depois sem custo."""

    def __init__(self, cliente, pasta: Path):
        self.cliente = cliente
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.messages = self

    def parse(self, **pedido):
        r = self.cliente.messages.parse(**pedido)
        if r.stop_reason == "end_turn" and r.parsed_output is not None:
            (self.pasta / f"{chave(pedido)}.json").write_text(r.parsed_output.model_dump_json(), encoding="utf-8")
        return r


class ClienteGravado:
    """Imita `client.messages.parse`: devolve a resposta gravada para o pedido."""

    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)
        self.messages = self
        self.faltando: list[str] = []

    def parse(self, **pedido):
        k = chave(pedido)
        arquivo = self.pasta / f"{k}.json"
        if not arquivo.exists():
            self.faltando.append(k)
            raise FalhaIA(f"resposta gravada não encontrada: {k}")
        bruto = arquivo.read_text(encoding="utf-8")
        parsed = pedido["output_format"].model_validate_json(bruto)
        return _Resposta(parsed, "end_turn", _Uso(_tokens_entrada(pedido), len(bruto) // 4))

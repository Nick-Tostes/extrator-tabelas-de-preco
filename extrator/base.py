"""Base de preços em SQLite: arquivos processados, itens e versões de preço.

Nada entra em itens/versões sem aprovação (ver `aprovar`).
"""

import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from extrator.modelos import Linha, Mudanca, ResultadoArquivo, Revisada
from extrator.normalizar import chave, texto
from extrator.normalizar import fornecedor as chave_fornecedor

MOTIVO_CONFLITO_BASE = "conflito com a base: preço diferente para a mesma vigência"
MOTIVO_SEM_VIGENCIA = "vigência não identificada: preço diferente do da base"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS arquivos (
    sha256 TEXT PRIMARY KEY, hash_conteudo TEXT, resultado TEXT NOT NULL, aprovado_em TEXT, hash_linhas TEXT);
CREATE INDEX IF NOT EXISTS arquivos_conteudo ON arquivos (hash_conteudo);
CREATE TABLE IF NOT EXISTS itens (
    id INTEGER PRIMARY KEY, chave TEXT UNIQUE NOT NULL, fornecedor_chave TEXT NOT NULL,
    fornecedor TEXT NOT NULL, codigo TEXT, produto TEXT NOT NULL, variacao TEXT, unidade TEXT);
CREATE TABLE IF NOT EXISTS versoes (
    id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES itens (id), preco TEXT NOT NULL,
    vigencia TEXT NOT NULL, arquivo_sha TEXT NOT NULL, gravado_em TEXT NOT NULL, moeda TEXT NOT NULL DEFAULT 'BRL');
"""
COLUNAS_NOVAS = [("arquivos", "hash_linhas", "TEXT"), ("versoes", "moeda", "TEXT NOT NULL DEFAULT 'BRL'"),
                 ("versoes", "vigencia_fim", "TEXT"), *((("itens", c, "TEXT") for c in (
                     "variacao_material", "grade", "medidas", "largura", "profundidade", "altura")))]
_DESCRICAO = ("variacao_material", "grade", "medidas", "largura", "profundidade", "altura")


MOTIVO_PESSOA = "conferido pela pessoa"


def _codigos_unicos(linhas: list[Linha]) -> set[str]:
    """Códigos de um só item no arquivo (o item pode ter duas linhas: a promoção e o preço depois dela)."""
    itens = {(texto(l.codigo), texto(l.produto), texto(l.variacao)) for l in linhas if l.codigo and l.preco is not None}
    contagem = Counter(codigo for codigo, _, _ in itens)
    return {c for c, n in contagem.items() if n == 1 and c}


SEM_MOEDA_NA_REVISAO = "há linhas OK sem moeda: preencha a coluna Moeda e aprove de novo; nada gravado"


def _aplicar_revisao(r: ResultadoArquivo, revisao: dict[int, Revisada]) -> None:
    """Põe nas linhas o que a pessoa deixou OK na planilha, com o preço e a moeda dela."""
    for numero, linha in enumerate(r.linhas, start=1):
        revisada = revisao.get(numero)
        if revisada is None:
            continue
        moeda = revisada.moeda or linha.moeda
        if linha.status != "OK" or revisada.preco != linha.preco or moeda != linha.moeda:
            linha.preco, linha.moeda, linha.status = revisada.preco, moeda, "OK"
            if MOTIVO_PESSOA not in linha.motivos:
                linha.motivos.append(MOTIVO_PESSOA)


class Base:
    def __init__(self, caminho: Path):
        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(caminho), check_same_thread=False)
        self.con.executescript(ESQUEMA)
        for tabela, coluna, tipo in COLUNAS_NOVAS:  # base criada por versão anterior
            if coluna not in {c[1] for c in self.con.execute(f"PRAGMA table_info({tabela})")}:
                self.con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
        self.con.execute("CREATE INDEX IF NOT EXISTS arquivos_linhas ON arquivos (hash_linhas)")

    def fechar(self) -> None:
        self.con.close()

    # arquivos ---------------------------------------------------------------
    def buscar(self, sha: str | None = None, hash_conteudo: str | None = None,
               hash_linhas: str | None = None) -> ResultadoArquivo | None:
        linha = None
        for coluna, valor in (("sha256", sha), ("hash_conteudo", hash_conteudo), ("hash_linhas", hash_linhas)):
            if linha is None and valor:
                linha = self.con.execute(f"SELECT resultado, aprovado_em FROM arquivos WHERE {coluna} = ? "
                                         "ORDER BY rowid LIMIT 1", (valor,)).fetchone()
        if linha is None:
            return None
        r = ResultadoArquivo.model_validate_json(linha[0])
        r.aprovado_em = datetime.fromisoformat(linha[1]) if linha[1] else None
        r.repetido = True
        return r

    def registrar(self, r: ResultadoArquivo) -> None:
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO arquivos (sha256, hash_conteudo, hash_linhas, resultado, aprovado_em) "
                             "VALUES (?, ?, ?, ?, NULL)", (r.sha256, r.hash_conteudo, r.hash_linhas, r.model_dump_json()))

    # itens ------------------------------------------------------------------
    def _item(self, k: str) -> int | None:
        linha = self.con.execute("SELECT id FROM itens WHERE chave = ?", (k,)).fetchone()
        return linha[0] if linha else None

    def _item_da_linha(self, forn_chave: str, linha: Linha, unicos: set[str]) -> tuple[int, str] | None:
        """O item da base para a linha: pela chave; senão, pelo código, se ele é de um só item do fornecedor
        na base e de uma só linha no arquivo (a variação pode vir escrita de outro jeito: "210 × 90 × 80 cm")."""
        k = chave(forn_chave, linha.codigo, linha.produto, linha.variacao)
        item = self._item(k)
        if item is not None:
            return item, k
        codigo = texto(linha.codigo)
        if not codigo or codigo not in unicos:
            return None
        prefixo = chave(forn_chave, linha.codigo, "", None)  # "<fornecedor>|c|<código>|"
        achados = self.con.execute("SELECT id, chave FROM itens WHERE fornecedor_chave = ? AND substr(chave, 1, ?) = ?",
                                   (forn_chave, len(prefixo), prefixo)).fetchall()
        return tuple(achados[0]) if len(achados) == 1 else None

    def _ultima_versao(self, item_id: int) -> tuple[Decimal, date]:
        preco, vigencia = self.con.execute(
            "SELECT preco, vigencia FROM versoes WHERE item_id = ? ORDER BY vigencia DESC, id DESC LIMIT 1",
            (item_id,)).fetchone()
        return Decimal(preco), date.fromisoformat(vigencia)

    def resolver_fornecedor(self, nome: str, cnpj: str | None) -> str:
        """Chave única do fornecedor: a que a base já usa (CNPJ ou nome), senão a nova."""
        nova = chave_fornecedor(nome, cnpj)
        if nova.isdigit() and self.con.execute(
                "SELECT 1 FROM itens WHERE fornecedor_chave = ? LIMIT 1", (nova,)).fetchone():
            return nova
        alvo = chave_fornecedor(nome)
        for k, nome_da_base in self.con.execute("SELECT DISTINCT fornecedor_chave, fornecedor FROM itens"):
            if chave_fornecedor(nome_da_base) == alvo:
                return k
        return nova

    def contar_itens(self, forn_chave: str) -> int:
        return self.con.execute("SELECT COUNT(*) FROM itens WHERE fornecedor_chave = ?", (forn_chave,)).fetchone()[0]

    def classificar(self, linhas: list[Linha], forn_chave: str, hoje: date) -> list[Mudanca]:
        """Compara as linhas com a base sem gravar nada. Conflito marca a linha para conferir."""
        mudancas, chaves = [], set()
        unicos = _codigos_unicos(linhas)
        for linha in linhas:
            if linha.preco is None:
                continue
            vigencia = linha.vigencia or hoje
            dados = dict(fornecedor=linha.fornecedor, codigo=linha.codigo, produto=linha.produto,
                         variacao=linha.variacao, variacao_material=linha.variacao_material, preco_novo=linha.preco, moeda=linha.moeda, vigencia_nova=linha.vigencia,
                         vigencia_fim_nova=linha.vigencia_fim)
            achado = self._item_da_linha(forn_chave, linha, unicos)
            if achado is None:
                chaves.add(chave(forn_chave, linha.codigo, linha.produto, linha.variacao))
                mudancas.append(Mudanca(classificacao="novo", status=linha.status, **dados))
                continue
            item, k = achado
            chaves.add(k)
            preco, vigencia_anterior = self._ultima_versao(item)
            if preco == linha.preco:
                classificacao = "igual"
            elif linha.vigencia is None:  # sem data não dá para dizer se é mais novo: a pessoa confere
                classificacao = "alterado"
                linha.marcar(MOTIVO_SEM_VIGENCIA)
            elif vigencia > vigencia_anterior:
                classificacao = "alterado"
            else:
                classificacao = "conflito"
                linha.marcar(MOTIVO_CONFLITO_BASE)
            mudancas.append(Mudanca(classificacao=classificacao, preco_anterior=preco, status=linha.status,
                                    vigencia_anterior=vigencia_anterior, **dados))
        da_base = self.con.execute("SELECT chave, fornecedor, codigo, produto, variacao, variacao_material, id "
                                   "FROM itens WHERE fornecedor_chave = ?", (forn_chave,)).fetchall()
        for k, fornecedor, codigo, produto, variacao, variacao_material, item_id in da_base:
            if k in chaves:
                continue
            preco, vigencia = self._ultima_versao(item_id)
            mudancas.append(Mudanca(classificacao="sumiu", fornecedor=fornecedor, codigo=codigo, produto=produto,
                                    variacao=variacao, variacao_material=variacao_material, preco_anterior=preco,
                                    vigencia_anterior=vigencia))
        return mudancas

    def aprovar(self, sha: str, quando: datetime, revisao: dict[int, Revisada] | None = None) -> ResultadoArquivo:
        """Grava na base o que o arquivo traz de novo ou alterado, só das linhas OK. Idempotente.

        Com `revisao` (Nº da linha → preço e moeda, da planilha revisada), valem as linhas que a pessoa
        deixou OK. Linha OK sem moeda recusa o arquivo inteiro (ValueError), sem gravar nada.
        """
        r = self.buscar(sha=sha)
        if r is None:
            raise KeyError(sha)
        r.repetido = False
        if r.aprovado_em is not None:
            return r
        forn_chave = self.resolver_fornecedor(r.fornecedor or "", r.cnpj)  # na hora: outro arquivo pode ter sido aprovado antes
        hoje = r.processado_em.date()
        if revisao is not None:
            _aplicar_revisao(r, revisao)
            if any(linha.moeda is None for n, linha in enumerate(r.linhas, start=1) if n in revisao):
                raise ValueError(SEM_MOEDA_NA_REVISAO)
        unicos = _codigos_unicos(r.linhas)
        with self.con:
            for numero, linha in enumerate(r.linhas, start=1):
                if revisao is not None:  # a pessoa decide, inclusive sobre conflito dentro do arquivo
                    if numero not in revisao:
                        continue
                elif (linha.preco is None or linha.status == "CONFERIR"
                        or any(m.startswith("conflito") for m in linha.motivos)):
                    continue
                k = chave(forn_chave, linha.codigo, linha.produto, linha.variacao)
                vigencia = linha.vigencia or hoje
                achado = self._item_da_linha(forn_chave, linha, unicos)
                item = achado[0] if achado else None
                if item is None:
                    item = self.con.execute(
                        "INSERT INTO itens (chave, fornecedor_chave, fornecedor, codigo, produto, variacao, unidade) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (k, forn_chave, linha.fornecedor, linha.codigo, linha.produto, linha.variacao, linha.unidade),
                    ).lastrowid
                    self._descrever(item, linha)
                else:
                    self._descrever(item, linha)  # material e medidas: vale o da tabela mais recente aprovada
                    preco, vigencia_anterior = self._ultima_versao(item)
                    if preco == linha.preco:
                        continue
                    if linha.vigencia is None:  # só chega aqui aprovado pela pessoa: vale a partir de agora
                        vigencia = max(vigencia, vigencia_anterior)
                    elif vigencia <= vigencia_anterior:
                        continue
                fim = linha.vigencia_fim.isoformat() if linha.vigencia_fim else None
                self.con.execute("INSERT INTO versoes (item_id, preco, moeda, vigencia, vigencia_fim, arquivo_sha, "
                                 "gravado_em) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                 (item, str(linha.preco), linha.moeda, vigencia.isoformat(), fim, sha,
                                  quando.isoformat()))
            r.aprovado_em = quando
            self.con.execute("UPDATE arquivos SET aprovado_em = ?, resultado = ? WHERE sha256 = ?",
                             (quando.isoformat(), r.model_dump_json(), sha))
        return r

    def _descrever(self, item: int, linha: Linha) -> None:
        valores = [getattr(linha, c) for c in _DESCRICAO]
        # COALESCE: a edição que não trouxe a medida ou não confirmou a legenda não apaga o que já se sabia
        self.con.execute(f"UPDATE itens SET {', '.join(f'{c} = COALESCE(?, {c})' for c in _DESCRICAO)} WHERE id = ?",
                         [None if v is None else str(v) for v in valores] + [item])

    def vigentes(self, hoje: date | None = None) -> list[Linha]:
        """O preço em vigor em `hoje` e os que já estão marcados para depois, cada um com início e fim.

        O fim é o gravado (promoção, saída de linha) ou o dia anterior ao preço seguinte. Item cujo
        último preço acabou antes de `hoje` (saiu de linha) não aparece."""
        hoje = hoje or date.today()
        sql = """
            SELECT i.id, i.fornecedor, i.codigo, i.produto, i.variacao, i.unidade, v.preco, v.moeda, v.vigencia,
                   v.vigencia_fim, i.variacao_material, i.grade, i.medidas, i.largura, i.profundidade, i.altura
            FROM itens i JOIN versoes v ON v.item_id = i.id
            ORDER BY i.fornecedor, i.produto, i.variacao, i.id, v.vigencia, v.id"""
        versoes = self.con.execute(sql).fetchall()
        saida = []
        for n, (item, f, c, p, v, u, preco, moeda, inicio, fim, *descricao) in enumerate(versoes):
            fim = date.fromisoformat(fim) if fim else None
            seguinte = versoes[n + 1] if n + 1 < len(versoes) and versoes[n + 1][0] == item else None
            if seguinte is not None:
                fim = min(filter(None, [fim, date.fromisoformat(seguinte[8]) - timedelta(days=1)]))
            if fim is None or fim >= hoje:
                saida.append(Linha(fornecedor=f, codigo=c, produto=p, variacao=v, unidade=u, preco=Decimal(preco),
                                   moeda=moeda, preco_texto=preco, vigencia=date.fromisoformat(inicio),
                                   vigencia_fim=fim, pagina=0, arquivo="base", **dict(zip(_DESCRICAO, descricao))))
        return saida

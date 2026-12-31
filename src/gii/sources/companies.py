"""Empresas: balanços, cadastro e comunicados da CVM, fundos imobiliários e balanços da SEC."""

import io
import json
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from gii.core.clock import to_local
from gii.core.config import ActiveSource
from gii.sources.base import FetchTask, ParsedCapture, only_tables
from gii.sources.cvm import _cnpj, _CvmConnector, _members, _pick, _read_csv


@dataclass(frozen=True)
class Account:
    field: str
    codes: tuple[str, ...]
    description: str  # começo esperado. Descrição diferente: o valor é recusado
    flow: bool  # True: soma de um período. False: saldo na data


# Descrições conferidas nos arquivos reais de 2025 e 2026. Bancos têm outro plano de contas.
ACCOUNTS = (
    Account("ativo", ("1",), "Ativo Total", False),
    Account("ativo_circulante", ("1.01",), "Ativo Circulante", False),
    Account("caixa", ("1.01.01",), "Caixa e Equivalentes de Caixa", False),
    Account("aplicacoes", ("1.01.02",), "Aplicações Financeiras", False),
    Account("passivo_circulante", ("2.01",), "Passivo Circulante", False),
    Account("divida_curta", ("2.01.04",), "Empréstimos e Financiamentos", False),
    Account("divida_longa", ("2.02.01",), "Empréstimos e Financiamentos", False),
    Account("patrimonio", ("2.03", "2.05", "2.07", "2.08"), "Patrimônio Líquido", False),
    Account("minoritarios", ("2.03.09",), "Participação dos Acionistas Não Contr", False),
    Account("receita", ("3.01",), "Receita de Venda", True),
    Account("lucro_bruto", ("3.03",), "Resultado Bruto", True),
    Account("lucro_operacional", ("3.05",), "Resultado Antes do Resultado Financeiro", True),
    Account("despesa_financeira", ("3.06.02",), "Despesas Financeiras", True),
    Account("lucro", ("3.09", "3.11", "3.13"), "Lucro", True),
    Account("lucro_controladores", ("3.09.01", "3.11.01", "3.13.01"), "Atribuído a", True),
    Account("caixa_operacional", ("6.01",), "Caixa Líquido", True),
    Account("caixa_investimento", ("6.02",), "Caixa Líquido", True),
    Account("jcp", ("7.08.04.01",), "Juros sobre o Capital", True),
    Account("dividendos", ("7.08.04.02",), "Dividendos", True),
)
_BY_CODE = {code: account for account in ACCOUNTS for code in account.codes}
_WRONG = {"Lucro": ("Lucro ou Prejuízo antes", "Lucro/Prejuízo antes")}
_BANK_GROSS = "Resultado Bruto de Intermediação"  # em banco, não é lucro bruto
STATEMENTS = ("BPA", "BPP", "DRE", "DFC_MI", "DFC_MD", "DVA")
SCALES = {"MIL": 1000.0, "UNIDADE": 1.0}


class _Yearly(_CvmConnector):
    """Um ZIP por ano: os dois mais recentes sempre voltam; os antigos, uma vez só."""

    oldest = 2010

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        year = to_local(now).year
        prefix = self.source_id.removeprefix("cvm_")
        tasks = []
        for y in range(year, max(self.oldest, min(since, year - 1)) - 1, -1):
            every = (
                ("week" if self.source_id == "cvm_ipe" else "month") if y >= year - 1 else "once"
            )
            tasks.append(self._zip(f"{prefix}_{y}", every, y >= year - 1, AAAA=str(y)))
        return tasks


class StatementConnector(_Yearly):
    """DFP e ITR: só as contas fixas da lista. Consolidado; individual se não houver."""

    parser_version = 1
    oldest = 2011

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        kind = self.source_id.removeprefix("cvm_")
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = {n.rpartition("/")[2].lower(): n for n in archive.namelist()}
            index = next(
                (n for n in names if re.fullmatch(rf"{kind}_cia_aberta_\d+\.csv", n)), None
            )
            if index is None:
                raise ValueError("o arquivo da CVM veio sem a lista de documentos")
            received = _received(_read_csv(archive.read(names[index])))
            rows: list[tuple] = []
            for statement in STATEMENTS:
                for scope in ("con", "ind"):
                    prefix = f"{kind}_cia_aberta_{statement.lower()}_{scope}_"
                    for name, member in names.items():
                        if name.startswith(prefix):
                            with archive.open(member) as lines:
                                rows.extend(read_statement(lines, scope))
            capital = next((n for n in names if "composicao_capital" in n), None)
            shares = _read_csv(archive.read(names[capital])) if capital else None
        if not rows:
            raise ValueError("nenhuma conta conhecida no arquivo da CVM")
        columns = ["cnpj", "ref_date", "version", "scope", "field", "start_date", "end_date"]
        data = pd.DataFrame(rows, columns=[*columns, "value"])
        document = ["cnpj", "ref_date", "version"]
        has_group = data[data["scope"] == "con"][document].drop_duplicates().assign(grouped=True)
        data = data.merge(has_group, on=document, how="left")
        data = data[(data["scope"] == "con") | data["grouped"].isna()].drop(columns="grouped")
        data["kind"] = kind
        data = data.merge(received, on=document, how="inner")
        tables = {"statements": data}
        if shares is not None:
            tables["share_counts"] = _shares(shares).merge(received, on=document, how="inner")
        return only_tables(self.source_id, **tables)


def read_statement(lines, scope: str) -> Iterator[tuple]:
    """Linhas de uma demonstração. Lê byte a byte porque os arquivos passam de 100 MB."""
    header = next(iter(lines)).decode("cp1252").strip().split(";")
    place = {name: n for n, name in enumerate(header)}
    needed = ("CNPJ_CIA", "DT_REFER", "VERSAO", "ESCALA_MOEDA", "DT_FIM_EXERC", "CD_CONTA")
    if any(name not in place for name in (*needed, "DS_CONTA", "VL_CONTA")):
        raise ValueError("as colunas do balanço da CVM mudaram")
    code_at, start_at = place["CD_CONTA"], place.get("DT_INI_EXERC")
    wanted = {code.encode(): account for code, account in _BY_CODE.items()}
    for line in lines:
        parts = line.rstrip(b"\r\n").split(b";")
        account = wanted.get(parts[code_at]) if len(parts) == len(header) else None
        if account is None:
            continue
        row = [part.decode("cp1252") for part in parts]
        text = row[place["DS_CONTA"]]
        if not _matches(account, text) or row[place["ESCALA_MOEDA"]] not in SCALES:
            continue
        end = row[place["DT_FIM_EXERC"]]
        start = row[start_at] if start_at is not None else end
        if account.flow and not start:
            continue
        yield (
            re.sub(r"\D", "", row[place["CNPJ_CIA"]]).zfill(14),
            row[place["DT_REFER"]],
            int(row[place["VERSAO"]]),
            scope,
            account.field,
            start or end,
            end,
            float(row[place["VL_CONTA"]]) * SCALES[row[place["ESCALA_MOEDA"]]],
        )


def _matches(account: Account, text: str) -> bool:
    if not text.startswith(account.description) or text.startswith(_BANK_GROSS):
        return False
    return not text.startswith(_WRONG.get(account.description, ("\0",)))


def _received(index: pd.DataFrame) -> pd.DataFrame:
    names = {
        "cnpj": ("CNPJ_CIA",),
        "ref_date": ("DT_REFER",),
        "version": ("VERSAO",),
        "received": ("DT_RECEB",),
    }
    rows = _pick(index, names).dropna()
    rows["cnpj"] = _cnpj(rows["cnpj"])
    rows["version"] = rows["version"].astype("int64")
    return rows.sort_values("received").drop_duplicates(["cnpj", "ref_date", "version"])


def _shares(data: pd.DataFrame) -> pd.DataFrame:
    rows = _pick(
        data,
        {
            "cnpj": ("CNPJ_CIA",),
            "ref_date": ("DT_REFER",),
            "version": ("VERSAO",),
            "common": ("QT_ACAO_ORDIN_CAP_INTEGR",),
            "preferred": ("QT_ACAO_PREF_CAP_INTEGR",),
            "treasury": ("QT_ACAO_TOTAL_TESOURO",),
        },
    )
    rows["cnpj"] = _cnpj(rows["cnpj"])
    for name in ("version", "common", "preferred", "treasury"):
        rows[name] = pd.to_numeric(rows[name], errors="coerce").fillna(0).astype("int64")
    return rows[(rows["common"] + rows["preferred"]) > 0]


class ListingConnector(_Yearly):
    """FCA: o código de negociação de cada empresa."""

    parser_version = 1

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        files = _members(content)
        name = next((n for n in files if "valor_mobiliario" in n), None)
        if name is None:
            raise ValueError("falta o arquivo de valores mobiliários no formulário cadastral")
        rows = _pick(
            _read_csv(files[name]),
            {
                "cnpj": ("CNPJ_COMPANHIA", "CNPJ_CIA"),
                "ref_date": ("DATA_REFERENCIA", "DT_REFER"),
                "ticker": ("CODIGO_NEGOCIACAO",),
                "security": ("VALOR_MOBILIARIO",),
            },
        ).dropna(subset=["cnpj", "ref_date", "ticker"])
        rows["cnpj"] = _cnpj(rows["cnpj"])
        rows["ticker"] = rows["ticker"].str.upper().str.replace(r"[^A-Z0-9]", "", regex=True)
        rows = rows[rows["ticker"].str.fullmatch(r"[A-Z0-9]{4}\d{1,2}")]
        rows["security"] = rows["security"].fillna("")
        return only_tables(self.source_id, listings=rows)


class CompanyConnector(_CvmConnector):
    """Setor e situação de cada empresa."""

    parser_version = 1

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        return [FetchTask(self.source_id, "companhias", "csv", self._address, {}, {}, "month")]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        rows = _pick(
            _read_csv(content),
            {
                "cnpj": ("CNPJ_CIA",),
                "name": ("DENOM_SOCIAL",),
                "trade_name": ("DENOM_COMERC",),
                "sector": ("SETOR_ATIV",),
                "status": ("SIT",),
                "issuer_status": ("SIT_EMISSOR",),
            },
        ).dropna(subset=["cnpj", "name"])
        rows["cnpj"] = _cnpj(rows["cnpj"])
        active = rows["status"].fillna("").str.upper().str.startswith("ATIVO")
        rows = pd.concat([rows[~active], rows[active]])  # o registro ativo vale sobre o cancelado
        return only_tables(self.source_id, companies=rows)


class FilingConnector(_Yearly):
    """IPE: fatos relevantes e comunicados, só do ano atual e do anterior."""

    parser_version = 1

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        return super().plan(now, to_local(now).year - 1)

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        rows = _pick(
            _read_csv(next(iter(_members(content).values()))),
            {
                "cnpj": ("CNPJ_COMPANHIA",),
                "delivered": ("DATA_ENTREGA",),
                "category": ("CATEGORIA",),
                "subject": ("ASSUNTO",),
                "protocol": ("PROTOCOLO_ENTREGA",),
                "link": ("LINK_DOWNLOAD",),
            },
        )
        kept = (
            rows["category"]
            .fillna("")
            .str.contains(
                r"Fato Relevante|Comunicado ao Mercado|Aviso aos Acionistas|Oferta", regex=True
            )
        )
        rows = rows[kept].dropna(subset=["cnpj", "delivered", "protocol"])
        rows["cnpj"] = _cnpj(rows["cnpj"])
        rows["delivered"] = pd.to_datetime(rows["delivered"].str[:10], format="%Y-%m-%d")
        rows["subject"] = rows["subject"].fillna("").str.slice(0, 200)
        return only_tables(self.source_id, filings=rows)


class InsiderConnector(_Yearly):
    """VLMO: compras e vendas por administradores e controladores, por mês."""

    parser_version = 1
    oldest = 2018

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        files = _members(content)
        name = next((n for n in files if "_con_" in n), None)
        if name is None:
            raise ValueError("falta o arquivo de movimentações no formulário da CVM")
        rows = _pick(
            _read_csv(files[name]),
            {
                "cnpj": ("CNPJ_COMPANHIA",),
                "ref_date": ("DATA_REFERENCIA",),
                "version": ("VERSAO",),
                "role": ("TIPO_CARGO",),
                "movement": ("TIPO_MOVIMENTACAO",),
                "asset": ("TIPO_ATIVO",),
                "volume": ("VOLUME",),
            },
        ).dropna(subset=["cnpj", "ref_date", "movement"])
        rows["cnpj"] = _cnpj(rows["cnpj"])
        rows["version"] = pd.to_numeric(rows["version"], errors="coerce").fillna(1).astype("int64")
        rows["volume"] = pd.to_numeric(rows["volume"], errors="coerce")
        kind = rows["movement"].str.lower()
        bought = kind.str.contains("compra", regex=False) & ~kind.str.contains("opç", regex=False)
        sold = kind.str.contains("venda", regex=False) & ~kind.str.contains("opç", regex=False)
        shares = rows["asset"].fillna("").str.contains("Aç|Unit", regex=True)
        rows["bought"] = rows["volume"].where(bought, 0.0).fillna(0.0)
        rows["sold"] = rows["volume"].where(sold & ~bought, 0.0).fillna(0.0)
        rows["role"] = rows["role"].fillna("")
        rows = rows[(bought | sold) & shares]
        keys = ["cnpj", "ref_date", "version", "role"]
        table = rows.groupby(keys, as_index=False)[["bought", "sold"]].sum()
        return only_tables(self.source_id, insiders=table)


class FiiConnector(_Yearly):
    """Informe mensal dos fundos imobiliários: dados gerais e complemento."""

    parser_version = 1
    oldest = 2016

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        files = {n: _read_csv(raw) for n, raw in _members(content).items()}
        general = next((d for n, d in files.items() if "_geral_" in n), None)
        detail = next((d for n, d in files.items() if "_complemento_" in n), None)
        if general is None or detail is None:
            raise ValueError("faltam arquivos no informe mensal dos fundos imobiliários")
        cnpj = ("CNPJ_FUNDO_CLASSE", "CNPJ_FUNDO")
        about = _pick(
            general,
            {
                "cnpj": cnpj,
                "ref_date": ("DATA_REFERENCIA",),
                "version": ("VERSAO",),
                "name": ("NOME_FUNDO_CLASSE", "NOME_FUNDO"),
                "isin": ("CODIGO_ISIN",),
                "segment": ("SEGMENTO_ATUACAO",),
                "mandate": ("MANDATO",),
                "delivered": ("DATA_ENTREGA",),
            },
        )
        numbers = _pick(
            detail,
            {
                "cnpj": cnpj,
                "ref_date": ("DATA_REFERENCIA",),
                "version": ("VERSAO",),
                "net_worth": ("PATRIMONIO_LIQUIDO",),
                "assets": ("VALOR_ATIVO",),
                "quotas": ("COTAS_EMITIDAS",),
                "book_quota": ("VALOR_PATRIMONIAL_COTAS",),
                "dividend_yield": ("PERCENTUAL_DIVIDEND_YIELD_MES",),
                "holders": ("TOTAL_NUMERO_COTISTAS",),
            },
        )
        rows = about.merge(numbers, on=["cnpj", "ref_date", "version"]).dropna(
            subset=["cnpj", "ref_date"]
        )
        rows["cnpj"] = _cnpj(rows["cnpj"])
        rows["version"] = pd.to_numeric(rows["version"], errors="coerce").fillna(1).astype("int64")
        for name in ("net_worth", "assets", "quotas", "book_quota", "dividend_yield", "holders"):
            text = rows[name].str.replace(",", ".", regex=False)
            rows[name] = pd.to_numeric(text, errors="coerce")
        rows["isin"] = rows["isin"].fillna("").str.strip().str.upper()
        return only_tables(self.source_id, fii_monthly=rows)


# ----------------------------------------------------------------------------- SEC

SEC_CONCEPTS = {  # conta: (campo no GII, é fluxo?, unidade)
    "Assets": ("ativo", False, "USD"),
    "StockholdersEquity": ("patrimonio", False, "USD"),
    "CashAndCashEquivalentsAtCarryingValue": ("caixa", False, "USD"),
    "LongTermDebtNoncurrent": ("divida_longa", False, "USD"),
    "LongTermDebtCurrent": ("divida_curta", False, "USD"),
    "Revenues": ("receita", True, "USD"),
    "RevenueFromContractWithCustomerExcludingAssessedTax": ("receita", True, "USD"),
    "GrossProfit": ("lucro_bruto", True, "USD"),
    "OperatingIncomeLoss": ("lucro_operacional", True, "USD"),
    "NetIncomeLoss": ("lucro", True, "USD"),
    "NetCashProvidedByUsedInOperatingActivities": ("caixa_operacional", True, "USD"),
    "PaymentsToAcquirePropertyPlantAndEquipment": ("investimento", True, "USD"),
}
SEC_SHARES = "EntityCommonStockSharesOutstanding"
SEC_FIRST_YEAR = 2019


class SecConnector:
    """API `frames`: uma conta de todas as empresas num trimestre. Exige um contato no cabeçalho."""

    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso
        self._tickers = source.recursos["tickers"]

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        today = to_local(now).date()
        current = today.year * 4 + (today.month - 1) // 3
        tasks = [self._task("empresas", self._tickers, "month")]
        for quarter in range(SEC_FIRST_YEAR * 4, current):
            year, number = divmod(quarter, 4)
            every = (
                "week"
                if current - quarter <= 2
                else "quarter"
                if current - quarter <= 5
                else "once"
            )
            label = f"{year}q{number + 1}"
            for concept, (_, flow, unit) in SEC_CONCEPTS.items():
                period = f"CY{year}Q{number + 1}{'' if flow else 'I'}"
                url = f"{self._url}{concept}/{unit}/{period}.json"
                tasks.append(self._task(f"{concept.lower()}_{label}", url, every))
                if flow and number == 3:  # o quarto trimestre só existe no relatório do ano
                    url = f"{self._url}{concept}/{unit}/CY{year}.json"
                    tasks.append(self._task(f"{concept.lower()}_{year}", url, every))
            base = self._url.replace("us-gaap", "dei")
            url = f"{base}{SEC_SHARES}/shares/CY{year}Q{number + 1}I.json"
            tasks.append(self._task(f"acoes_{label}", url, every))
        return tasks

    def _task(self, name: str, url: str, every: str) -> FetchTask:
        return FetchTask(self.source_id, name, "json", url, {}, {}, every, True, contact=True)

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        answer = json.loads(content.decode("utf-8-sig"))
        name, _, period = meta["resource"].partition("_")
        if name == "empresas":
            rows = [(int(r["cik_str"]), r["ticker"].upper(), r["title"]) for r in answer.values()]
            table = pd.DataFrame(rows, columns=["cik", "ticker", "name"])
            return only_tables(self.source_id, us_tickers=table)
        if name == "acoes":
            field, flow = "acoes", False
        else:
            concept = next(c for c in SEC_CONCEPTS if c.lower() == name)
            field, flow, _ = SEC_CONCEPTS[concept]
        rows = [
            (
                int(r["cik"]),
                field,
                meta["resource"].partition("_")[0],
                r.get("start") or r["end"],
                r["end"],
                float(r["val"]),
            )
            for r in answer["data"]
        ]
        columns = ["cik", "field", "concept", "start_date", "end_date", "value"]
        table = pd.DataFrame(rows, columns=columns)
        return only_tables(f"{self.source_id}:{period or flow}", us_statements=table)

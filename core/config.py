"""Environment-based configuration: service constants + a validated, frozen Settings model."""
from __future__ import annotations

import os
import logging
import re
import socket
import sys
from pathlib import Path
from typing import Sequence
from urllib.parse import urlparse

if sys.platform == "win32":
    try:
        import ctypes

        ctypes.windll.LoadLibrary("msodbcsql18.dll")
    except (AttributeError, OSError):
        pass

import pyodbc
from azure.core.credentials import AzureKeyCredential
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field

_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=_ROOT / ".env", override=True)


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name).lower()
    return default if not raw else raw in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int = 0) -> int:
    try:
        return int(_env(name)) if _env(name) else default
    except ValueError:
        return default


def _env_float(name: str, default: float = 0.0) -> float:
    try:
        return float(_env(name)) if _env(name) else default
    except ValueError:
        return default


_DNS_PATCHED = False


def install_openai_dns_alias_patch() -> None:
    global _DNS_PATCHED
    if _DNS_PATCHED:
        return
    original = socket.getaddrinfo

    def patched(host, port, *args, **kwargs):
        # asyncio/anyio pass the host as IDNA-encoded bytes; sync clients pass str. Never fail here:
        # any problem in the alias logic falls back to the normal lookup.
        try:
            raw = host.decode("idna") if isinstance(host, (bytes, bytearray)) else str(host or "")
            hostname = raw.lower()
        except Exception:  # noqa: BLE001
            return original(host, port, *args, **kwargs)
        if hostname.endswith(".openai.azure.com"):
            alternate = f"{hostname[:-len('.openai.azure.com')]}.cognitiveservices.azure.com"
            try:
                original(alternate, 443)
                return original(alternate, port, *args, **kwargs)
            except OSError:
                pass
        return original(host, port, *args, **kwargs)

    socket.getaddrinfo = patched
    _DNS_PATCHED = True
    logging.getLogger(__name__).warning(
        "OpenAI DNS alias patch enabled: *.openai.azure.com may resolve via "
        "*.cognitiveservices.azure.com; verify the configured Azure endpoint."
    )


def _host_resolves(hostname: str) -> bool:
    if not hostname:
        return False
    try:
        socket.getaddrinfo(hostname, 443)
        return True
    except OSError:
        return False


def _resource_stem(hostname: str) -> str | None:
    for suffix in (
        ".openai.azure.com",
        ".cognitiveservices.azure.com",
        ".services.ai.azure.com",
    ):
        if hostname.endswith(suffix):
            return hostname[: -len(suffix)]
    return None


def _endpoint_candidates(base_url: str) -> list[str]:
    raw = (base_url or "").strip().rstrip("/")
    if not raw:
        return []
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = (parsed.hostname or "").lower()
    if not host:
        return [raw]
    stem = _resource_stem(host)
    candidates = [f"https://{host}"]
    if stem:
        for suffix in (
            ".cognitiveservices.azure.com",
            ".openai.azure.com",
            ".services.ai.azure.com",
        ):
            candidate = f"https://{stem}{suffix}"
            if candidate not in candidates:
                candidates.append(candidate)
    return candidates


def resolve_azure_openai_endpoint(
    base_url: str, *, extra_candidates: str = ""
) -> tuple[str, str | None]:
    candidates = _endpoint_candidates(base_url)
    for part in (extra_candidates or "").split(","):
        part = part.strip().rstrip("/")
        if part:
            candidate = part if "://" in part else f"https://{part}"
            if candidate not in candidates:
                candidates.append(candidate)
    requested = (base_url or "").strip().rstrip("/")
    if requested and "://" not in requested:
        requested = f"https://{requested}"
    for candidate in candidates:
        host = urlparse(candidate).hostname or ""
        if _host_resolves(host):
            resolved = candidate.rstrip("/")
            if resolved != requested.rstrip("/"):
                return resolved, (
                    f"AZURE_OPENAI endpoint switched to {resolved} "
                    f"(hostname for {requested or base_url} does not resolve)."
                )
            return resolved, None
    return requested or base_url, None


_ODBC_PREFERRED: Sequence[str] = (
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "ODBC Driver 13.1 for SQL Server",
    "ODBC Driver 13 for SQL Server",
    "ODBC Driver 11 for SQL Server",
    "SQL Server Native Client 11.0",
    "SQL Server",
)


def installed_sql_server_drivers() -> list[str]:
    return [driver for driver in pyodbc.drivers() if "sql" in driver.lower() or "server" in driver.lower()]


def resolve_odbc_driver(requested: str | None = None) -> str:
    installed = pyodbc.drivers()
    if not installed:
        raise RuntimeError("pyodbc reports no ODBC drivers on this machine.")
    wanted = (requested or "").strip()
    match = re.search(r"\b(1[1-8])\b", wanted)
    if match and "odbc driver" not in wanted.lower():
        wanted = f"ODBC Driver {match.group(1)} for SQL Server"
    if wanted:
        for driver in installed:
            if driver.lower() == wanted.lower():
                return driver
    for preferred in _ODBC_PREFERRED:
        if preferred in installed:
            return preferred
    sql_drivers = installed_sql_server_drivers()
    if sql_drivers:
        return sql_drivers[0]
    raise RuntimeError(
        "No Microsoft ODBC Driver for SQL Server found. Install ODBC Driver 18 for SQL Server."
    )


def describe_driver_binding(resolved: str) -> str:
    if "18" in resolved:
        return f"Using {resolved!r} — Windows DLL file version 2018.x is normal for Driver 18."
    return f"Using ODBC driver {resolved!r}."


AZURE_OPENAI_API_KEY = _env("AZURE_OPENAI_API_KEY") or _env("AZURE_OPENAI_KEY")
AZURE_OPENAI_API_VERSION = _env("AZURE_OPENAI_API_VERSION") or _env("CHAT_API_VERSION") or "2024-02-15-preview"
_AZURE_OPENAI_API_BASE_REQUESTED = _env("AZURE_OPENAI_API_BASE") or _env("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_BASE_FALLBACKS = _env("AZURE_OPENAI_API_BASE_FALLBACKS")
_temperature_raw = _env("AZURE_LLM_TEMPERATURE")
GPT4_LLM_MODEL_DEPLOYMENT_NAME = (
    _env("GPT4_LLM_MODEL_DEPLOYMENT_NAME")
    or _env("CHAT_DEPLOYMENT")
    or _env("CHAT_MODEL_NAME")
)
if _temperature_raw:
    AZURE_LLM_TEMPERATURE = _env_float("AZURE_LLM_TEMPERATURE", 1.0)
elif "gpt-5" in GPT4_LLM_MODEL_DEPLOYMENT_NAME.lower():
    AZURE_LLM_TEMPERATURE = 1.0
else:
    AZURE_LLM_TEMPERATURE = 0.1
FAST_LLM_DEPLOYMENT_NAME = _env("FAST_LLM_DEPLOYMENT_NAME")
Embedding_Model = (
    _env("EMBEDDING_MODEL")
    or _env("Embedding_Model")
    or _env("EMBEDDING_DEPLOYMENT")
    or _env("EMBEDDING_MODEL_NAME")
)
install_openai_dns_alias_patch()
AZURE_OPENAI_API_BASE, _azure_endpoint_note = resolve_azure_openai_endpoint(
    _AZURE_OPENAI_API_BASE_REQUESTED,
    extra_candidates=AZURE_OPENAI_API_BASE_FALLBACKS,
)
if _azure_endpoint_note:
    logging.getLogger(__name__).warning("%s", _azure_endpoint_note)

AZURE_SEARCH_SERVICE_ENDPOINT = (
    _env("AZURE_SEARCH_SERVICE_ENDPOINT") or _env("AZURE_SEARCH_ENDPOINT")
).rstrip("/")
_search_key = _env("AZURE_SEARCH_ADMIN_KEY") or _env("AZURE_SEARCH_KEY")
azure_search_credential = AzureKeyCredential(_search_key) if _search_key else None
IN_Name = _env("IN_NAME") or _env("SEARCH_INDEX_NAME")

AZURE_SQL_SERVER = _env("AZURE_SQL_SERVER")
AZURE_SQL_DATABASE = _env("AZURE_SQL_DATABASE")
AZURE_SQL_USERNAME = _env("AZURE_SQL_USERNAME")
AZURE_SQL_PASSWORD = _env("AZURE_SQL_PASSWORD")
AZURE_SQL_DRIVER_REQUESTED = _env("AZURE_SQL_DRIVER")
AZURE_SQL_DRIVER = resolve_odbc_driver(
    AZURE_SQL_DRIVER_REQUESTED or "ODBC Driver 18 for SQL Server"
)
logging.getLogger(__name__).info("%s", describe_driver_binding(AZURE_SQL_DRIVER))
AZURE_SQL_ENCRYPT = _env_bool("AZURE_SQL_ENCRYPT", True)
AZURE_SQL_TRUST_SERVER_CERTIFICATE = _env_bool("AZURE_SQL_TRUST_SERVER_CERTIFICATE", True)
AZURE_SQL_CONNECTION_TIMEOUT = _env_int("AZURE_SQL_CONNECTION_TIMEOUT", 8)
AZURE_SQL_MARS_CONNECTION = _env_bool("AZURE_SQL_MARS_CONNECTION", True)
AZURE_SQL_USE_READONLY_INTENT = _env_bool("AZURE_SQL_USE_READONLY_INTENT", False)
SQL_QUERY_TIMEOUT_S = max(5, _env_int("SQL_QUERY_TIMEOUT_S", 25))
SQL_ODBC_RETRY_BASE_SLEEP_S = max(0.05, _env_float("SQL_ODBC_RETRY_BASE_SLEEP_S", 0.25))
ENTITY_PROBE_QUERY_TIMEOUT_S = max(0.5, _env_float("ENTITY_PROBE_QUERY_TIMEOUT_S", 2.5))
AURIX_NETWORK_CALL_TIMEOUT_S = max(0.25, _env_float("AURIX_NETWORK_CALL_TIMEOUT_S", 30.0))

def _parse_llm_price_per_1k(raw: str | None) -> list[float] | None:
    if not raw:
        return None
    parts = [part.strip() for part in str(raw).split(",") if part.strip()]
    if len(parts) != 2:
        return None
    try:
        return [float(parts[0]), float(parts[1])]
    except ValueError:
        return None


AZURE_LLM_PRICE_PER_1K = _parse_llm_price_per_1k(_env("AZURE_LLM_PRICE_PER_1K")) or [0.0, 0.0]


JEV_API_KEY = _env("JEV_API_KEY")
JEV_API_BASE = (_env("JEV_API_BASE") or "https://api.codiv.ai").rstrip("/")
JEV_MODEL = _env("JEV_MODEL") or "openjev-latest"
JEV_TIMEOUT_MS = max(100, _env_int("JEV_TIMEOUT_MS", 1500))
JEV_RETRY_MAX = max(0, _env_int("JEV_RETRY_MAX", 3))
JEV_RETRY_BASE_MS = max(50, _env_int("JEV_RETRY_BASE_MS", 500))
JEV_MAX_CONCURRENCY = max(1, _env_int("JEV_MAX_CONCURRENCY", 2))


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    return float(raw)


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    return int(raw)


class Settings(BaseModel):
    """Validated runtime settings. Frozen: build a new one with load_settings()."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    root: Path
    knowledge_dir: Path
    log_dir: Path
    # time budgets (seconds)
    sql_timeout_s: float = Field(25.0, gt=0)
    llm_timeout_s: float = Field(45.0, gt=0)
    safety_timeout_s: float = Field(3.0, gt=0)
    route_timeout_s: float = Field(3.0, gt=0)
    request_deadline_s: float = Field(14.0, gt=0)
    retrieval_mode_wait_s: float = Field(1.2, ge=0)
    # answer shaping
    table_card_k: int = 6
    clarify_max_options: int = 6
    ranked_top_n: int = 5
    list_cap: int = 50
    # routing / linking
    route_low_confidence: float = Field(0.55, ge=0, le=1)
    glossary_cosine_threshold: float = 0.42
    dataset_margin: float = 0.08
    value_distinct_max: int = 200
    data_version: str = "v3"
    # documents
    docs_chunk_chars: int = 800
    docs_chunk_overlap: int = 100
    docs_score_threshold: float = 0.42
    docs_top_k: int = 8
    docs_lex_weight: float = Field(0.2, ge=0, le=1)
    # semantic cache (JEV S3)
    cache_enabled: bool = True
    cache_max: int = Field(512, gt=0)
    cache_exact_cosine: float = Field(0.985, ge=0, le=1)
    cache_candidate_cosine: float = Field(0.92, ge=0, le=1)
    cache_jev_min: float = Field(0.85, ge=0, le=1)
    # features
    insight_enabled: bool = True
    stream_unverified: bool = True
    jev_s10_enabled: bool = True
    telemetry_enabled: bool = True
    graphrag_lancedb_uri: str = ""
    graphrag_table: str = "text_units"
    graphrag_text_col: str = "text"
    graphrag_source_col: str = "source"
    graphrag_vector_col: str = "vector"


def load_settings() -> Settings:
    root = _ROOT
    thr = 0.42
    try:
        import yaml

        desc = yaml.safe_load((root / "knowledge" / "descriptions.yaml").read_text(encoding="utf-8")) or {}
        thr = float((desc.get("defaults") or {}).get("glossary_cosine_threshold") or thr)
    except Exception:  # noqa: BLE001
        pass
    return Settings(
        root=root,
        knowledge_dir=root / "knowledge",
        log_dir=Path(os.environ.get("AURIX_LOG_DIR") or (root / "logs")),
        sql_timeout_s=_float("AURIX_SQL_TIMEOUT_S", 25.0),
        llm_timeout_s=_float("AURIX_LLM_TIMEOUT_S", 45.0),
        safety_timeout_s=_float("AURIX_SAFETY_TIMEOUT_S", 3.0),
        route_timeout_s=_float("AURIX_ROUTE_TIMEOUT_S", 3.0),
        request_deadline_s=max(0.1, _float("AURIX_REQUEST_DEADLINE_S", 14.0)),
        retrieval_mode_wait_s=max(0.0, _float("AURIX_S10_WAIT_S", 1.2)),
        table_card_k=_int("AURIX_TABLE_CARD_K", 6),
        clarify_max_options=_int("AURIX_CLARIFY_MAX_OPTIONS", 6),
        route_low_confidence=_float("AURIX_ROUTE_LOW_CONF", 0.55),
        glossary_cosine_threshold=_float("GLOSSARY_COSINE_THRESHOLD", thr) or thr,
        dataset_margin=_float("AURIX_DATASET_MARGIN", 0.08),
        ranked_top_n=_int("AURIX_RANKED_TOP_N", 5),
        list_cap=_int("AURIX_LIST_CAP", 50),
        data_version=os.environ.get("AURIX_DATA_VERSION") or "v3",
        value_distinct_max=_int("AURIX_VALUE_DISTINCT_MAX", 200),
        docs_chunk_chars=_int("AURIX_DOCS_CHUNK_CHARS", 800),
        docs_chunk_overlap=_int("AURIX_DOCS_CHUNK_OVERLAP", 100),
        docs_score_threshold=_float("AURIX_DOCS_SCORE_THRESHOLD", thr) or thr,
        docs_top_k=_int("AURIX_DOCS_TOP_K", 8),
        docs_lex_weight=_float("AURIX_DOCS_LEX_WEIGHT", 0.2),
        cache_enabled=_bool("AURIX_CACHE_ENABLED", True),
        cache_max=_int("AURIX_CACHE_MAX", 512),
        cache_exact_cosine=_float("AURIX_CACHE_EXACT_COSINE", 0.985),
        cache_candidate_cosine=_float("AURIX_CACHE_CANDIDATE_COSINE", 0.92),
        cache_jev_min=_float("AURIX_CACHE_JEV_MIN", 0.85),
        insight_enabled=_bool("AURIX_INSIGHT_ENABLED", True),
        stream_unverified=_bool("AURIX_STREAM_UNVERIFIED", True),
        jev_s10_enabled=_bool("JEV_S10_ENABLED", True),
        telemetry_enabled=_bool("AURIX_TELEMETRY_ENABLED", True),
        graphrag_lancedb_uri=os.environ.get("AURIX_GRAPHRAG_LANCEDB_URI", "").strip(),
        graphrag_table=os.environ.get("AURIX_GRAPHRAG_TABLE", "text_units").strip(),
        graphrag_text_col=os.environ.get("AURIX_GRAPHRAG_TEXT_COL", "text").strip(),
        graphrag_source_col=os.environ.get("AURIX_GRAPHRAG_SOURCE_COL", "source").strip(),
        graphrag_vector_col=os.environ.get("AURIX_GRAPHRAG_VECTOR_COL", "vector").strip(),
    )

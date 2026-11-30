"""Typed settings from env — one place for AURIX v2."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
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


@dataclass(frozen=True)
class Settings:
    enabled: bool
    root: Path
    knowledge_dir: Path
    sql_timeout_s: float
    llm_timeout_s: float
    safety_timeout_s: float
    route_timeout_s: float
    top_n: int
    table_card_k: int
    clarify_max_options: int
    route_low_confidence: float
    glossary_cosine_threshold: float
    data_version: str
    max_llm_sql: int
    max_llm_docs: int
    max_llm_both: int


def load_settings() -> Settings:
    root = Path(__file__).resolve().parents[1]
    thr = 0.42
    try:
        import yaml

        desc = yaml.safe_load((root / "knowledge" / "descriptions.yaml").read_text(encoding="utf-8")) or {}
        thr = float((desc.get("defaults") or {}).get("glossary_cosine_threshold") or thr)
    except Exception:  # noqa: BLE001
        pass
    return Settings(
        enabled=_bool("AURIX_V2", False),
        root=root,
        knowledge_dir=root / "knowledge",
        sql_timeout_s=_float("AURIX_SQL_TIMEOUT_S", 25.0),
        llm_timeout_s=_float("AURIX_LLM_TIMEOUT_S", 45.0),
        safety_timeout_s=_float("AURIX_SAFETY_TIMEOUT_S", 3.0),
        route_timeout_s=_float("AURIX_ROUTE_TIMEOUT_S", 3.0),
        top_n=_int("AURIX_TOP_N", 25),
        table_card_k=_int("AURIX_TABLE_CARD_K", 8),
        clarify_max_options=_int("AURIX_CLARIFY_MAX_OPTIONS", 5),
        route_low_confidence=_float("AURIX_ROUTE_LOW_CONF", 0.55),
        glossary_cosine_threshold=_float("GLOSSARY_COSINE_THRESHOLD", thr) or thr,
        data_version=os.environ.get("AURIX_DATA_VERSION") or "v2",
        max_llm_sql=2,
        max_llm_docs=1,
        max_llm_both=3,
    )

"""Central ContextManager — shared state for all specialist agents."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from entity_extractor import extract_entities  # noqa: F401 — public re-export


@dataclass
class ContextManager:
    user_question: str = ""
    extracted_entities: list[str] = field(default_factory=list)
    full_catalog: dict[str, Any] = field(default_factory=dict)
    catalog_context: str = ""
    schema_ddl: str = ""
    chat_history: list[Any] = field(default_factory=list)
    selected_table: str = ""
    generated_sql: str = ""
    linked_table_count: int = 0
    selected_columns: list[str] = field(default_factory=list)
    verified_entities: list[str] = field(default_factory=list)
    sample_rows: list[dict[str, Any]] = field(default_factory=list)
    grounding_block: str = ""
    entity_not_found: bool = False
    entity_verified: bool = False
    link_scores: dict[tuple[str, str], float] = field(default_factory=dict)
    auditor_reason: str = ""
    fix_instruction: str = ""
    entity_hit_block: str = ""
    entity_hit_tables: list[str] = field(default_factory=list)
    entity_hits: dict[str, list[str]] = field(default_factory=dict)
    entity_probe_reason: str = ""
    entity_table_candidates: list[str] = field(default_factory=list)
    categorical_samples: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    entity_corrections: list[tuple[str, str]] = field(default_factory=list)
    clarified_question: str = ""

    @classmethod
    def build(
        cls,
        question: str,
        *,
        catalog: Any | None = None,
        top_k: int | None = None,  # noqa: ARG003
        fetch_fn: Any | None = None,  # noqa: ARG003
        chat_history: list[Any] | None = None,
        extract_entities_now: bool = False,
    ) -> "ContextManager":
        from schema_linker import (
            build_catalog_context,
            build_catalog_ddl_block,
            catalog_as_dict,
        )
        from sql_catalog import get_catalog_readonly

        cat = catalog if catalog is not None else get_catalog_readonly()
        catalog_ctx = build_catalog_context(cat)
        ddl = build_catalog_ddl_block(cat)
        full = catalog_as_dict(cat)
        table_hits = len(re.findall(r"(?i)CREATE\s+TABLE\b", ddl or ""))
        entities: list[str] = []
        if extract_entities_now:
            from entity_extractor import extract_entities_regex

            entities = extract_entities_regex(question)
        grounding = (
            "You are a Senior Data Architect. "
            "Use the Database Catalog below to choose the EXACT table(s). "
            "Prefer tables with Rows > 0. Do not invent tables or joins.\n\n"
            f"{catalog_ctx}"
        )
        return cls(
            user_question=question or "",
            extracted_entities=entities,
            full_catalog=full,
            catalog_context=catalog_ctx,
            schema_ddl=ddl,
            chat_history=list(chat_history or []),
            selected_table="",
            generated_sql="",
            linked_table_count=table_hits,
            selected_columns=[],
            verified_entities=[],
            sample_rows=[],
            grounding_block=grounding,
            entity_not_found=False,
            entity_verified=False,
            link_scores={},
        )

    def entities_csv(self) -> str:
        if not self.extracted_entities:
            return "(none)"
        return ", ".join(self.extracted_entities)

    def set_architect_result(self, *, selected_table: str, sql: str) -> None:
        self.selected_table = (selected_table or "").strip()
        self.generated_sql = (sql or "").strip()

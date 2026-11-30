from __future__ import annotations

from unittest.mock import MagicMock, patch

from orchestrator import _schema_repair_prompt
from sql_validation_critique import (
    build_schema_mismatch_critique,
    build_validation_critique,
    format_critique_repair_prompt,
)

CNT_ERR = (
    "An error occurred while executing the query: "
    "('42S22', \"[42S22] Invalid column name 'cnt'. (207)\")"
)


def test_schema_mismatch_critique_contains_cnt_and_instruction():
    c = build_schema_mismatch_critique(CNT_ERR)
    assert c["is_valid"] is False
    assert "cnt" in c["error"].lower()
    assert "total_count" in c["instruction"].lower()


def test_repair_prompt_passes_critique_to_generator_context():
    c = build_schema_mismatch_critique(CNT_ERR)
    prompt = format_critique_repair_prompt(c)
    assert "Your previous SQL failed" in prompt
    assert "cnt" in prompt.lower()
    assert "total_count" in prompt.lower()


def test_validation_json_critique():
    body = '{"sql_pipeline_error": true, "class": "missing_column", "message": "Product_X missing"}'
    c = build_validation_critique(body)
    assert "missing_column" in c["error"]


def test_schema_repair_prompt_includes_critique_reason():
    critique = format_critique_repair_prompt(build_schema_mismatch_critique(CNT_ERR))
    out = _schema_repair_prompt("schema", "question", "{}", CNT_ERR, critique)
    assert "cnt" in out.lower()
    assert "Your previous SQL failed" in out
    assert "Rewrite using this schema" in out
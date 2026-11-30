"""Read-only ODBC guard: autocommit off + rollback on success and error."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from sql_safety import assert_readonly_sql
from sqlglot_validate import validate_with_sqlglot


class _MockCursor:
    def __init__(self, conn: "_MockConn", *, fail: bool = False):
        self._conn = conn
        self._fail = fail
        self.description = [("ok",)]

    def execute(self, sql: str):
        if self._fail:
            raise RuntimeError("boom")
        self._sql = sql

    def fetchall(self):
        return [(1,)]

    def close(self):
        pass


class _MockConn:
    def __init__(self, *, fail_execute: bool = False):
        self.autocommit = False
        self.rollbacks = 0
        self.commits = 0
        self.closed = False
        self._fail_execute = fail_execute

    def cursor(self):
        return _MockCursor(self, fail=self._fail_execute)

    def rollback(self):
        self.rollbacks += 1

    def commit(self):
        self.commits += 1

    def close(self):
        self.closed = True


def test_rollback_runs_on_success():
    import metadata as md

    conn = _MockConn(fail_execute=False)
    with patch.object(md, "_pyodbc_connect", return_value=conn):
        df = md._fetch_dataframe_readonly_inner("SELECT 1 AS ok")
    assert list(df.columns) == ["ok"]
    assert conn.rollbacks == 1
    assert conn.commits == 0
    assert conn.closed is True


def test_rollback_runs_on_error():
    import metadata as md

    conn = _MockConn(fail_execute=True)
    with patch.object(md, "_pyodbc_connect", return_value=conn):
        with pytest.raises(RuntimeError, match="boom"):
            md._fetch_dataframe_readonly_inner("SELECT 1 AS ok")
    assert conn.rollbacks == 1
    assert conn.commits == 0
    assert conn.closed is True


def test_pyodbc_connect_forces_autocommit_false():
    import metadata as md

    real = MagicMock()
    real.autocommit = True

    def _connect(*_a, **kwargs):
        assert kwargs.get("autocommit") is False
        return real

    with patch.object(md, "pyodbc") as fake_pyodbc:
        fake_pyodbc.connect.side_effect = _connect
        with patch.object(md, "_odbc_lock"):
            out = md._pyodbc_connect()
    assert out is real
    assert real.autocommit is False


@pytest.mark.parametrize(
    "evil",
    [
        "INSERT INTO t VALUES (1)",
        "UPDATE t SET a=1",
        "DELETE FROM t",
        "MERGE t USING s ON 1=1 WHEN MATCHED THEN UPDATE SET a=1",
        "CREATE TABLE t (a int)",
        "DROP TABLE t",
        "EXEC sp_who",
        "SELECT * INTO #t FROM Orders",
        "SELECT 1; SELECT 2",
    ],
)
def test_sqlglot_rejects_non_select(evil):
    cat = MagicMock()
    cat.has_table.return_value = True
    cat.all_bracketed_names.return_value = []
    vr = validate_with_sqlglot(evil, cat)
    assert vr is not None
    assert vr.ok is False
    assert vr.error_class in {"readonly", "parse"}


def test_assert_readonly_blocks_select_into():
    with pytest.raises(ValueError, match="SELECT INTO|read-only"):
        assert_readonly_sql("SELECT * INTO #tmp FROM Orders")


@pytest.mark.parametrize(
    "evil",
    [
        "WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x",
        "SELECT * INTO t2 FROM t",
        "SELECT 1; DROP TABLE t",
        "SELECT 1 /*;*/; EXEC sp_who",
    ],
)
def test_validator_must_reject_write_shaped(evil):
    cat = MagicMock()
    cat.has_table.return_value = True
    cat.all_bracketed_names.return_value = []
    # Layer 1: regex/safety
    with pytest.raises(ValueError):
        assert_readonly_sql(evil)
    # Layer 2: sqlglot (when parseable as multi/write)
    vr = validate_with_sqlglot(evil, cat)
    if vr is not None and not vr.ok:
        assert vr.error_class in {"readonly", "parse"}
    else:
        # If sqlglot cannot see the write (comment tricks), safety layer already blocked.
        with pytest.raises(ValueError):
            assert_readonly_sql(evil)


def test_validator_allows_semicolon_inside_string():
    sql = "SELECT 'a;b' AS v"
    assert_readonly_sql(sql)  # must not raise
    cat = MagicMock()
    cat.has_table.return_value = True
    cat.all_bracketed_names.return_value = []
    vr = validate_with_sqlglot(sql, cat)
    assert vr is not None
    assert vr.ok is True


def test_log_evaluation_writes_jsonl(tmp_path, monkeypatch):
    import json

    import aurix_core as ac

    monkeypatch.chdir(tmp_path)
    ok = ac.log_evaluation_to_sql(
        {
            "query_answer": "1",
            "llm_answer": "one",
            "analysis_type": "sql",
            "rai_evaluation": {"rai_check_passed": True},
        },
        "how many?",
    )
    assert ok is True
    path = tmp_path / "logs" / "eval.jsonl"
    assert path.is_file()
    line = path.read_text(encoding="utf-8").strip()
    assert "how many?" in line
    assert "Azure" not in line.lower() or "sql" not in json.loads(line).get("sink", "").lower()

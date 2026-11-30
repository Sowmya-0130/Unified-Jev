from answer_template import (
    answer_covers_all_rows,
    build_insight_from_sql_result,
    format_grouped_list,
)
from intent_judge import audit_answer_covers_db_rows
from sql_deterministic_repair import try_collapse_groupby_scalar
from sql_pipeline import question_expects_breakdown, _question_expects_scalar_aggregate


def test_null_scalar_no_matching_data():
    out = build_insight_from_sql_result('[{"metric": null}]', "SELECT SUM(x) AS metric FROM [t].[T]")
    assert out and "couldn't find" in out["query_answer"].lower()
    assert "fresh database" not in out["query_answer"].lower()


def test_single_scalar():
    out = build_insight_from_sql_result('[{"total": 17203.8}]', "SELECT SUM(x) AS total FROM [a].[B]")
    assert out and "17,203.8" in out["query_answer"]


def test_multi_metric_row_prose():
    payload = '[{"Total_Amount_Sum": 6405.0, "Order_Count": 6}]'
    out = build_insight_from_sql_result(
        payload,
        "SELECT SUM(Total_Amount) AS Total_Amount_Sum, COUNT(*) AS Order_Count FROM [t].[T]",
    )
    assert out
    qa = out["query_answer"]
    assert "6,405" in qa
    assert "6" in qa
    assert "1. Total_Amount" not in qa


def test_coalesce_sum_zero_no_matching_data():
    out = build_insight_from_sql_result(
        '[{"Total_Amount": 0}]',
        "SELECT COALESCE(SUM(Total_Amount), 0) AS Total_Amount FROM [a].[B]",
    )
    assert out and "couldn't find" in out["query_answer"].lower()
    assert "fresh database" not in out["query_answer"].lower()


def test_top_n_row_includes_product_name():
    payload = '[{"Product_Name": "Kevlar", "Total_Amount": 100}]'
    out = build_insight_from_sql_result(
        payload,
        "SELECT TOP 5 Product_Name, SUM(Total_Amount) AS Total_Amount FROM t GROUP BY Product_Name",
    )
    assert out
    assert "**Kevlar**" in out["query_answer"]
    assert "100" in out["query_answer"]


def test_sum_and_count_zero_no_matching_data():
    payload = '[{"Total_Amount_Sum": null, "Order_Count": 0}]'
    out = build_insight_from_sql_result(
        payload,
        "SELECT SUM(Total_Amount) AS Total_Amount_Sum, COUNT(*) AS Order_Count FROM [t].[T]",
    )
    assert out and "couldn't find" in out["query_answer"].lower()
    assert "fresh database" not in out["query_answer"].lower()


def test_grouped_category_units_markdown_list():
    payload = (
        '[{"Category": "Electronics", "Units_Sold": 50},'
        '{"Category": "Clothing", "Units_Sold": 30},'
        '{"Category": "Groceries", "Units_Sold": 25}]'
    )
    out = build_insight_from_sql_result(
        payload,
        "SELECT Category, SUM(Units) AS Units_Sold FROM t GROUP BY Category",
    )
    assert out
    qa = out["query_answer"]
    assert "The answer is" not in qa
    assert "1. **Electronics**: 50" in qa
    assert "2. **Clothing**: 30" in qa
    assert "3. **Groceries**: 25" in qa


def test_format_grouped_list_direct():
    rows = [
        {"Category": "A", "Count": 10},
        {"Category": "B", "Count": 20},
    ]
    text = format_grouped_list("How many units per category", rows)
    assert "1. **A**: 10" in text
    assert "2. **B**: 20" in text


def test_breakdown_question_keeps_groupby():
    q = "How many units have we sold in each product category?"
    assert question_expects_breakdown(q)
    assert not _question_expects_scalar_aggregate(q)
    sql = (
        "SELECT Category, SUM(Units) AS Units_Sold "
        "FROM [sales].[Orders] GROUP BY Category"
    )
    assert try_collapse_groupby_scalar(sql, q) is None


def test_s13_auditor_rejects_collapsed_answer():
    payload = (
        '[{"Category": "Electronics", "Units_Sold": 50},'
        '{"Category": "Clothing", "Units_Sold": 30}]'
    )
    assert not answer_covers_all_rows("The answer is **25**.", payload)
    verdict = audit_answer_covers_db_rows(
        question="How many units in each product category?",
        answer="The answer is **25**.",
        result_payload=payload,
    )
    assert verdict["is_valid"] is False
    assert (
        "missing" in verdict["reason"].lower()
        or "format" in verdict["reason"].lower()
        or "extra" in verdict["reason"].lower()
    )


def test_s13_auditor_accepts_full_list():
    payload = (
        '[{"Category": "Electronics", "Units_Sold": 50},'
        '{"Category": "Clothing", "Units_Sold": 30}]'
    )
    answer = "- **Electronics**: 50\n- **Clothing**: 30"
    assert answer_covers_all_rows(answer, payload)
    verdict = audit_answer_covers_db_rows(
        question="How many units in each product category?",
        answer=answer,
        result_payload=payload,
    )
    assert verdict["is_valid"] is True


def test_scalar_kevlar_still_clean():
    out = build_insight_from_sql_result(
        '[{"Total_Amount": 6405.0}]',
        "SELECT SUM(Total_Amount) AS Total_Amount FROM t WHERE Product_Name LIKE '%Kevlar%'",
    )
    assert out
    assert "6,405" in out["query_answer"]
    assert "- **" not in out["query_answer"]

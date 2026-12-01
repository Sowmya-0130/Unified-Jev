from aurix.answer import format_scalar


def test_count_answer_has_no_currency() -> None:
    answer = format_scalar(
        [{"count_value": 12}],
        {"aggregate": "COUNT", "measure": "invoice_amount", "answer_label": "Count"},
        known_unit="USD",
    )
    assert answer == "Count: 12."


def test_sum_of_money_column_uses_human_plan_label() -> None:
    answer = format_scalar(
        [{"sql_sum_alias": 1250}],
        {
            "aggregate": "SUM",
            "measure": "invoice_amount",
            "answer_label": "Total invoice amount",
        },
        known_unit="USD",
    )
    assert answer == "Total invoice amount: 1,250 USD."


def test_average_of_non_money_column_has_no_currency() -> None:
    answer = format_scalar(
        [{"sql_avg_alias": 4.13}],
        {"aggregate": "AVG", "measure": "score", "answer_label": "Average score"},
        known_unit="units",
    )
    assert answer == "Average score: 4.13."

from aurix.knowledge import load_knowledge
from aurix.sql_validate import validate_sql


def test_stored_value_not_retained_in_filter_question_is_rejected():
    kb = load_knowledge()
    sql = (
        "SELECT SUM(Delivered_Qty) AS total_quantity "
        "FROM mars.Mars_Sales_Data WHERE Product_Name = 'Mars'"
    )

    result = validate_sql(
        sql,
        kb,
        "mars_sales",
        question="What was the total delivered quantity for?",
        value_hits=[],
    )

    assert not result.ok
    assert result.error_class == "literal_filter"

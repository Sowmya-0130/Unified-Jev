from aurix.answer import build_answer, format_deterministic


def test_window_grand_total_is_shown_once_after_breakdown():
    rows = [
        {"Product_Name": "Widget A", "total_stock": 120, "grand_total_stock_units": 250664},
        {"Product_Name": "Widget B", "total_stock": 80, "grand_total_stock_units": 250664},
    ]

    text = format_deterministic(rows, {"answer_label": "total_stock"})

    assert "| Product Name | total stock |" in text
    assert "grand_total" not in text
    assert text.endswith("**Total stock: 250,664**")


def test_window_grand_total_with_one_group_stays_a_breakdown():
    rows = [
        {"Product_Name": "Widget A", "total_stock": 120, "grand_total": 120},
    ]

    text = format_deterministic(rows, {"answer_label": "total stock"})

    assert "| Product Name | total stock |" in text
    assert text.endswith("**Total stock: 120**")


def test_rollup_summary_row_is_removed_and_used_as_footer():
    rows = [
        {"Product_Name": "Widget A", "total_stock": 120},
        {"Product_Name": "Widget B", "total_stock": 80},
        {"Product_Name": None, "total_stock": 200},
    ]

    text = format_deterministic(
        rows,
        {"answer_label": "total_stock"},
        sql="SELECT Product_Name, SUM(Stock) FROM Products GROUP BY ROLLUP(Product_Name)",
    )

    assert "| null |" not in text
    assert text.endswith("**Total stock: 200**")


def test_scalar_totals_keep_existing_format():
    text = format_deterministic(
        [{"total": 250664}], {"answer_label": "total stock"}
    )

    assert text == "total stock: 250,664."


def test_numeric_tokens_in_item_names_do_not_replace_summary_label():
    status, text = build_answer(
        [
            {
                "product_name": "Samsung Galaxy Tab S8",
                "total_stock_units": 12534,
                "grand_total_stock_units": 250664,
            },
            {
                "product_name": "Collins English Dictionary",
                "total_stock_units": 12788,
                "grand_total_stock_units": 250664,
            },
        ],
        {"answer_label": "total_stock"},
        "What is the total stock?",
        allow_insight=False,
    )

    assert status.value == "OK"
    assert text.endswith("**Total stock: 250,664**")

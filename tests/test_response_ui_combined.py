from ui.response_ui import (
    DB_SECTION_HEADER,
    DOC_SECTION_HEADER,
    format_combined_answer_markdown,
)


def test_combined_answer_sections_and_divider():
    md = format_combined_answer_markdown(
        query_answer="Revenue was $1M.",
        llm_answer="Policy allows export.",
    )
    assert DB_SECTION_HEADER in md
    assert DOC_SECTION_HEADER in md
    assert "Revenue was $1M." in md
    assert "Policy allows export." in md
    assert "\n\n---\n\n" in md
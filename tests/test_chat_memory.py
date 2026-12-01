from __future__ import annotations

from ui.chat_memory import format_chat_history_block, trim_chat_history


def test_trim_keeps_last_three_pairs():
    hist = [{"user": f"u{i}", "assistant": f"a{i}"} for i in range(5)]
    out = trim_chat_history(hist)
    assert len(out) == 3
    assert out[0]["user"] == "u2"


def test_format_includes_pronoun_instruction():
    block = format_chat_history_block(
        [{"user": "Kevlar Gloves amount", "assistant": "5000"}]
    )
    assert "recent conversation context" in block
    assert "Kevlar Gloves" in block
    assert "pronouns" in block.lower()
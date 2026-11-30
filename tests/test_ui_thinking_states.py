from __future__ import annotations

from progress_ui import ORDERED_STAGES, USER_PROGRESS_LABELS, label_for_stage


def test_generic_progress_states():
    assert len(ORDERED_STAGES) >= 4
    for stage in ORDERED_STAGES:
        label = label_for_stage(stage)
        assert label
        assert "JEV" not in label
        assert "42S22" not in label


def test_progress_callback_receives_ordered_labels():
    seen: list[str] = []

    def cb(stage: str) -> None:
        seen.append(label_for_stage(stage))

    for stage in ORDERED_STAGES:
        cb(stage)
    assert seen == [USER_PROGRESS_LABELS[s] for s in ORDERED_STAGES]
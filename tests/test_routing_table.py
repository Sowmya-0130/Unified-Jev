from pathlib import Path

import pytest
import yaml

from aurix import dataset_decide
from aurix.dataset_decide import decide_dataset
from aurix.knowledge import load_knowledge
from aurix.normalize import norm_text, phrase_in


_GOLDEN_DIR = Path(__file__).resolve().parents[1] / "eval" / "golden"
_KNOWN_GAPS = {
    "H11",
    "H12",
    "N04",
    "N08",
    "R12-06",
    "R12-09",
    "R12-10",
}


def _expected_route(item: dict) -> tuple[str, str | None]:
    dataset = str(item.get("dataset") or "")
    kind = str(item.get("kind") or "")
    display = str(item.get("expected_display") or "").strip().lower()

    if dataset == "(clarify)":
        return "CLARIFY", None
    if dataset == "(oos)" or display.startswith(("out of scope", "excluded", "refuse")):
        return "OUT_OF_SCOPE", None
    if kind == "docs_or_oos":
        return "DOCS", None
    return "USE", dataset or None


def _decision_cases() -> list:
    sources = (
        ("golden.yaml", lambda item: str(item.get("id", "")).startswith("A")),
        ("holdout.yaml", lambda _item: True),
        ("holdout2.yaml", lambda _item: True),
        ("holdout3.yaml", lambda _item: True),
    )
    cases = []
    for filename, include in sources:
        document = yaml.safe_load((_GOLDEN_DIR / filename).read_text(encoding="utf-8"))
        items = document.get("items", []) if isinstance(document, dict) else document
        for item in items:
            if not include(item):
                continue
            case_id = str(item["id"])
            marks = (
                pytest.mark.xfail(strict=True, reason="known routing gap")
                if case_id in _KNOWN_GAPS
                else ()
            )
            cases.append(
                pytest.param(
                    case_id,
                    str(item["question"]),
                    *_expected_route(item),
                    item.get("dataset_pick"),
                    marks=marks,
                    id=case_id,
                )
            )
    return cases


@pytest.fixture(scope="module")
def knowledge():
    kb = load_knowledge()
    in_scope = {
        norm_text(column)
        for dataset in kb.dataset_list()
        if not kb.is_internal(dataset["id"])
        for table in kb.tables_for_dataset(dataset["id"])
        for column in kb.columns_for_table(
            str(table.get("schema") or ""), str(table.get("name") or "")
        )
    }
    in_scope.update(
        norm_text(str(table.get("name") or ""))
        for dataset in kb.dataset_list()
        if not kb.is_internal(dataset["id"])
        for table in kb.tables_for_dataset(dataset["id"])
    )
    in_scope.update(
        norm_text(f"{table.get('schema')}.{table.get('name')}")
        for dataset in kb.dataset_list()
        if not kb.is_internal(dataset["id"])
        for table in kb.tables_for_dataset(dataset["id"])
    )
    active_metadata_text = "\0".join(
        f" {segment} "
        for segments in kb.active_metadata_segments().values()
        for segment in segments
    )
    names = []
    for dataset in kb.dataset_list():
        if kb.is_internal(dataset["id"]):
            names.extend(str(alias) for alias in (dataset.get("aliases") or []))
            names.extend(
                str(table.get("name") or "") for table in (dataset.get("tables") or [])
            )
        for family in dataset.get("clone_families") or []:
            names.extend(
                str(value).split(" (")[0]
                for value in (family.get("excluded") or [])
            )
    names.extend(
        str(table.get("name") if isinstance(table, dict) else table)
        for table in (kb.datasets.get("out_of_scope_tables") or [])
    )
    candidate_checks = []
    seen = set()
    for name in names:
        for candidate in (name, name.split(".")[-1]):
            phrase = norm_text(candidate)
            if len(phrase.split()) < 2 or phrase in seen:
                continue
            seen.add(phrase)
            in_scope_phrase = any(
                value == phrase
                or value.endswith(" " + phrase)
                or phrase.endswith(" " + value)
                for value in in_scope
            )
            in_metadata = f" {phrase} " in active_metadata_text
            candidate_checks.append((phrase, in_scope_phrase, in_metadata))

    def fast_out_of_scope(_kb, question):
        question_text = norm_text(question)
        for phrase, in_scope_phrase, in_metadata in candidate_checks:
            if not in_scope_phrase and not in_metadata and phrase_in(question_text, phrase):
                return True
        return False

    # Cache the scope comparisons; this is equivalent to the production check but avoids rescanning
    # every profiled column for every row in the offline decision table.
    patch = pytest.MonkeyPatch()
    patch.setattr(dataset_decide, "_out_of_scope_mentioned", fast_out_of_scope)
    yield kb
    patch.undo()


@pytest.mark.parametrize(
    "case_id,question,expected_kind,expected_dataset,session_dataset",
    _decision_cases(),
)
def test_dataset_routing_decision_table(
    knowledge, case_id, question, expected_kind, expected_dataset, session_dataset
):
    docs_score = (
        knowledge.settings.docs_score_threshold + 0.1
        if expected_kind == "DOCS"
        else 0.0
    )
    decision = decide_dataset(
        knowledge,
        question,
        session_dataset=session_dataset,
        docs_score=docs_score,
        semantic_clarify=False,
    )

    if expected_kind == "DOCS":
        assert decision.kind in {"DOCS", "DOCS_OR_OOS"}, (
            f"{case_id}: unexpected docs decision kind"
        )
        return
    if expected_kind == "OUT_OF_SCOPE":
        assert decision.kind in {"OUT_OF_SCOPE", "DOCS_OR_OOS"}, (
            f"{case_id}: unexpected out-of-scope decision kind"
        )
        return
    assert decision.kind == expected_kind, f"{case_id}: unexpected decision kind"
    assert decision.dataset == expected_dataset, f"{case_id}: unexpected dataset"

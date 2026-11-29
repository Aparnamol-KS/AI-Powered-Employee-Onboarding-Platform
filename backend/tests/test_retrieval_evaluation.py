from datetime import datetime as DateTime, timezone
import json
from pathlib import Path

import pytest

import backend.scripts.evaluate_retrieval as evaluator
from backend.app.services.document_chunker import DocumentChunk
from backend.app.services.vector_store import SearchResult
from backend.scripts.evaluate_retrieval import (
    EVALUATION_CASES_PATH,
    MANUAL_REVIEW_LABELS,
    THRESHOLDS,
    EvaluationCase,
    EvaluationCaseError,
    _build_reports,
    calculate_metrics,
    load_evaluation_cases,
    validate_manual_review_data,
)


def test_loads_evaluation_cases(tmp_path: Path) -> None:
    path = tmp_path / "cases.json"
    path.write_text(
        json.dumps(
            [
                {
                    "case_id": "setup",
                    "question": "  How do I set up Python? ",
                    "expected_source": "python_setup.md",
                    "expected_information": "Use Python setup instructions",
                    "answerable": True,
                    "question_type": "paraphrase",
                },
                {
                    "case_id": "missing-policy",
                    "question": "Is there a reimbursement policy?",
                    "expected_source": None,
                    "expected_information": "No reimbursement information is present",
                    "answerable": False,
                    "question_type": "hard_negative",
                },
            ]
        ),
        encoding="utf-8",
    )

    cases = load_evaluation_cases(path)

    assert len(cases) == 2
    assert cases[0].question == "How do I set up Python?"
    assert cases[0].expected_source == "python_setup.md"
    assert cases[0].answerable is True
    assert cases[0].question_type == "paraphrase"
    assert cases[1].expected_source is None
    assert cases[1].answerable is False


def test_missing_case_file_raises_clear_error(tmp_path: Path) -> None:
    with pytest.raises(EvaluationCaseError, match="Cannot read evaluation cases"):
        load_evaluation_cases(tmp_path / "missing.json")


def test_main_without_dataset_uses_original_v1_path(monkeypatch: pytest.MonkeyPatch) -> None:
    selected: list[Path] = []
    monkeypatch.setattr(evaluator, "run_evaluation", lambda path: selected.append(path))

    assert evaluator.main([]) == 0
    assert selected == [EVALUATION_CASES_PATH]


def test_main_resolves_relative_dataset_from_project_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected: list[Path] = []
    monkeypatch.setattr(evaluator, "run_evaluation", lambda path: selected.append(path))
    relative_path = Path("data/evaluation/retrieval_cases_v2_proposed.json")

    assert evaluator.main(["--dataset", str(relative_path)]) == 0
    assert selected == [evaluator.PROJECT_ROOT / relative_path]


def test_main_preserves_absolute_dataset_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    selected: list[Path] = []
    monkeypatch.setattr(evaluator, "run_evaluation", lambda path: selected.append(path))
    absolute_path = tmp_path / "cases.json"

    assert evaluator.main(["--dataset", str(absolute_path)]) == 0
    assert selected == [absolute_path]


@pytest.mark.parametrize("dataset_content", [None, "not JSON"])
def test_main_reports_missing_or_invalid_dataset(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    dataset_content: str | None,
) -> None:
    dataset_path = tmp_path / "cases.json"
    if dataset_content is not None:
        dataset_path.write_text(dataset_content, encoding="utf-8")

    assert evaluator.main(["--dataset", str(dataset_path)]) == 1
    assert "Cannot read evaluation cases from" in capsys.readouterr().err


def test_malformed_json_raises_clear_error(tmp_path: Path) -> None:
    path = tmp_path / "cases.json"
    path.write_text("not JSON", encoding="utf-8")

    with pytest.raises(EvaluationCaseError, match="Cannot read evaluation cases"):
        load_evaluation_cases(path)


@pytest.mark.parametrize(
    "payload, error_message",
    [
        ([], "non-empty JSON array"),
        ([{"case_id": "only-id"}], "needs a non-empty question"),
        (
            [
                {
                    "case_id": "case",
                    "question": "A question?",
                    "expected_source": None,
                    "expected_information": "A topic",
                    "answerable": "false",
                    "question_type": "hard_negative",
                }
            ],
            "answerable must be a boolean",
        ),
        (
            [
                {
                    "case_id": "case",
                    "question": "A question?",
                    "expected_source": "guide.md",
                    "expected_information": "A topic",
                    "answerable": False,
                    "question_type": "hard_negative",
                }
            ],
            "must have a source when answerable",
        ),
        (
            [
                {
                    "case_id": "case",
                    "question": "A question?",
                    "expected_source": None,
                    "expected_information": "A topic",
                    "answerable": True,
                    "question_type": "direct",
                }
            ],
            "must have a source when answerable",
        ),
        (
            [
                {
                    "case_id": "case",
                    "question": "A question?",
                    "expected_source": "nested/guide.md",
                    "expected_information": "A topic",
                    "answerable": True,
                    "question_type": "direct",
                }
            ],
            "must be a filename, not a path",
        ),
        (
            [
                {
                    "case_id": "case",
                    "question": "A question?",
                    "expected_source": "guide.md",
                    "expected_information": "A topic",
                    "answerable": True,
                    "question_type": "unsupported",
                }
            ],
            "question_type must be one of",
        ),
        (
            [
                {
                    "case_id": "case",
                    "question": "A question?",
                    "expected_source": "guide.md",
                    "expected_information": "A topic",
                    "answerable": True,
                    "question_type": "hard_negative",
                }
            ],
            "cannot use question_type 'hard_negative'",
        ),
    ],
)
def test_invalid_case_data_is_rejected(
    tmp_path: Path,
    payload: list[dict[str, object]],
    error_message: str,
) -> None:
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(EvaluationCaseError, match=error_message):
        load_evaluation_cases(path)


def test_duplicate_case_ids_are_rejected(tmp_path: Path) -> None:
    valid_case = {
        "case_id": "same",
        "question": "A question?",
        "expected_source": None,
        "expected_information": "A topic",
        "answerable": False,
        "question_type": "hard_negative",
    }
    path = tmp_path / "cases.json"
    path.write_text(json.dumps([valid_case, valid_case]), encoding="utf-8")

    with pytest.raises(EvaluationCaseError, match="Duplicate evaluation case_id"):
        load_evaluation_cases(path)


def test_expanded_dataset_has_unique_ids_valid_types_and_supported_sources() -> None:
    cases = load_evaluation_cases(EVALUATION_CASES_PATH)

    assert len(cases) == 30
    assert sum(case.answerable for case in cases) == 20
    assert sum(not case.answerable for case in cases) == 10
    assert len({case.case_id for case in cases}) == len(cases)
    assert {case.question_type for case in cases} <= {
        "direct",
        "paraphrase",
        "low_lexical_overlap",
        "hard_negative",
    }
    for case in cases:
        assert case.expected_information.strip()
        if case.answerable:
            assert case.expected_source is not None
            assert (EVALUATION_CASES_PATH.parents[1] / "documents" / case.expected_source).is_file()
            assert case.question_type != "hard_negative"
        else:
            assert case.expected_source is None
            assert case.question_type == "hard_negative"


def test_v2_proposed_dataset_loads_with_current_case_schema() -> None:
    path = EVALUATION_CASES_PATH.with_name("retrieval_cases_v2_proposed.json")

    cases = load_evaluation_cases(path)

    assert len(cases) == 46
    assert sum(case.answerable for case in cases) == 34
    assert sum(not case.answerable for case in cases) == 12
    assert len({case.case_id for case in cases}) == 46


def make_result(source: str, text: str, score: float, index: int) -> SearchResult:
    chunk = DocumentChunk(
        text=text,
        source_path=source,
        document_name=Path(source).name,
        page_number=None,
        chunk_index=index,
    )
    return SearchResult(chunk=chunk, score=score)


def make_case(case_id: str, source: str | None, answerable: bool) -> EvaluationCase:
    return EvaluationCase(
        case_id=case_id,
        question=f"Question {case_id}?",
        expected_source=source,
        expected_information="Expected answer information or its absence.",
        answerable=answerable,
        question_type="direct" if answerable else "hard_negative",
    )


def test_threshold_metrics_and_source_hits_are_calculated_separately() -> None:
    cases = [
        make_case("answer-a", "expected-a.md", True),
        make_case("answer-b", "expected-b.md", True),
        make_case("unknown-a", None, False),
        make_case("unknown-b", None, False),
    ]
    results = {
        "answer-a": [
            make_result("other.md", "not the target", 0.686, 0),
            make_result("expected-a.md", "answer is here", 0.65, 1),
        ],
        "answer-b": [make_result("expected-b.md", "answer", 0.59, 0)],
        "unknown-a": [make_result("related.md", "related policy", 0.622, 0)],
        "unknown-b": [make_result("other.md", "unrelated", 0.562, 0)],
    }

    metrics = calculate_metrics(cases, results)

    assert metrics["source_hit_at_1"] == {"count": 1, "total": 2, "rate": 0.5}
    assert metrics["source_hit_at_3"] == {"count": 2, "total": 2, "rate": 1.0}
    by_threshold = {item["threshold"]: item for item in metrics["threshold_candidates"]}
    assert by_threshold[0.60]["false_acceptance"] == {
        "count": 1,
        "total": 2,
        "rate": 0.5,
    }
    assert by_threshold[0.60]["false_rejection"] == {
        "count": 1,
        "total": 2,
        "rate": 0.5,
    }
    assert by_threshold[0.65]["false_acceptance"]["count"] == 0
    assert by_threshold[0.65]["false_rejection"]["count"] == 1
    assert by_threshold[0.70]["false_acceptance"]["count"] == 0
    assert by_threshold[0.70]["false_rejection"]["count"] == 2
    assert tuple(by_threshold) == THRESHOLDS


@pytest.mark.parametrize(
    "cases, results",
    [([], {}), ([make_case("only", "x.md", True)], {})],
)
def test_metrics_reject_empty_or_single_class_datasets(
    cases: list[EvaluationCase],
    results: dict[str, list[SearchResult]],
) -> None:
    with pytest.raises(ValueError, match="empty case list|at least one answerable"):
        calculate_metrics(cases, results)


def test_report_keeps_manual_sufficiency_unassigned() -> None:
    case = make_case("answer", "guide.md", True)
    unanswerable_case = make_case("no-answer", None, False)
    raw_report, manual_report = _build_reports(
        [case, unanswerable_case],
        {
            "answer": [make_result("guide.md", "possibly useful passage", 0.8, 0)],
            "no-answer": [make_result("other.md", "unrelated passage", 0.2, 0)],
        },
        "run-test",
    )

    review = manual_report["reviews"][0]
    assert review["label"] is None
    assert review["reviewer_note"] == ""
    assert raw_report["results"][0]["retrieved_results"][0]["score"] == 0.8
    assert raw_report["results"][0]["candidate_threshold_decisions"] == {
        "0.60": True,
        "0.65": True,
        "0.70": True,
    }
    assert "passage_sufficiency" in raw_report["metrics"]


def test_run_evaluation_keeps_timestamped_outputs_and_existing_report_shapes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cases = [
        make_case("answer", "guide.md", True),
        make_case("no-answer", None, False),
    ]
    results = {
        "answer": [make_result("guide.md", "supported passage", 0.8, 0)],
        "no-answer": [make_result("other.md", "unrelated passage", 0.2, 0)],
    }
    output_root = tmp_path / "runs"
    vector_store_root = tmp_path / "vector_store"
    selected_paths: list[Path] = []

    class FakeVectorStore:
        def __init__(self, index_dir: Path) -> None:
            assert index_dir == vector_store_root

        def build_index(self, chunks: list[object]) -> None:
            assert chunks

        def save(self) -> None:
            return None

        def search(self, question: str, top_k: int) -> list[SearchResult]:
            assert top_k == 3
            case_id = "answer" if question == "Question answer?" else "no-answer"
            return results[case_id]

    class FixedClock:
        calls = 0

        @classmethod
        def now(cls, tz: timezone) -> DateTime:
            cls.calls += 1
            return DateTime(2026, 11, 29, 12, 0, 0, cls.calls, tzinfo=tz)

    monkeypatch.setattr(evaluator, "EVALUATION_RUNS_DIRECTORY", output_root)
    monkeypatch.setattr(evaluator, "VECTOR_STORE_DIRECTORY", vector_store_root)
    monkeypatch.setattr(evaluator, "load_evaluation_cases", lambda path: selected_paths.append(path) or cases)
    monkeypatch.setattr(evaluator, "load_documents", lambda directory: [object()])
    monkeypatch.setattr(evaluator, "chunk_documents", lambda documents: [object()])
    monkeypatch.setattr(evaluator, "VectorStore", FakeVectorStore)
    monkeypatch.setattr(evaluator, "datetime", FixedClock)

    evaluator.run_evaluation(tmp_path / "chosen-cases.json")
    evaluator.run_evaluation(tmp_path / "chosen-cases.json")

    assert selected_paths == [tmp_path / "chosen-cases.json"] * 2
    run_directories = sorted(path for path in output_root.iterdir() if path.is_dir())
    assert len(run_directories) == 2
    for directory in run_directories:
        raw_report = json.loads((directory / "retrieval_results.json").read_text(encoding="utf-8"))
        manual_report = json.loads((directory / "manual_reviews.json").read_text(encoding="utf-8"))
        assert raw_report["metrics"]["source_hit_at_1"] == {
            "count": 1,
            "total": 1,
            "rate": 1.0,
        }
        assert raw_report["metrics"]["source_hit_at_3"] == {
            "count": 1,
            "total": 1,
            "rate": 1.0,
        }
        assert all(review["label"] is None for review in manual_report["reviews"])
        assert all(review["reviewer_note"] == "" for review in manual_report["reviews"])


@pytest.mark.parametrize("label", [None, "sufficient", "insufficient", "needs_review"])
def test_manual_review_accepts_pending_and_approved_labels(label: str | None) -> None:
    review_data = {
        "run_id": "test-run",
        "reviews": [
            {
                "case_id": "case-1",
                "rank": 1,
                "label": label,
                "reviewer_note": "Reviewed manually.",
            }
        ],
    }

    assert validate_manual_review_data(review_data) == review_data
    assert label is None or label in MANUAL_REVIEW_LABELS


def test_manual_review_rejects_invalid_labels_and_duplicate_rank() -> None:
    item = {"case_id": "case", "rank": 1, "label": "maybe", "reviewer_note": ""}
    with pytest.raises(ValueError, match="label must be null"):
        validate_manual_review_data({"reviews": [item]})

    item["label"] = "sufficient"
    with pytest.raises(ValueError, match="Duplicate manual review"):
        validate_manual_review_data({"reviews": [item, item.copy()]})

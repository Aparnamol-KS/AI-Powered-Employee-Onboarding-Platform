"""Build the sample knowledge index and print a simple retrieval evaluation."""

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.document_chunker import chunk_documents
from backend.app.services.document_loader import DocumentLoadError, load_documents
from backend.app.services.vector_store import VectorStore

DOCUMENTS_DIRECTORY = PROJECT_ROOT / "data" / "documents"
EVALUATION_CASES_PATH = PROJECT_ROOT / "data" / "evaluation" / "retrieval_cases.json"
VECTOR_STORE_DIRECTORY = PROJECT_ROOT / "data" / "vector_store"
EVALUATION_RUNS_DIRECTORY = PROJECT_ROOT / "data" / "evaluation" / "runs"
TOP_K = 3
QUESTION_TYPES = {"direct", "paraphrase", "low_lexical_overlap", "hard_negative"}
THRESHOLDS = (0.60, 0.65, 0.70)
MANUAL_REVIEW_LABELS = {"sufficient", "insufficient", "needs_review"}


@dataclass(frozen=True)
class EvaluationCase:
    case_id: str
    question: str
    expected_source: str | None
    expected_information: str
    answerable: bool
    question_type: str


class EvaluationCaseError(ValueError):
    """Raised when retrieval evaluation cases cannot be read or validated."""


def load_evaluation_cases(path: Path = EVALUATION_CASES_PATH) -> list[EvaluationCase]:
    try:
        with path.open(encoding="utf-8") as case_file:
            raw_cases = json.load(case_file)
    except (OSError, json.JSONDecodeError) as exc:
        raise EvaluationCaseError(f"Cannot read evaluation cases from {path}: {exc}") from exc

    if not isinstance(raw_cases, list) or not raw_cases:
        raise EvaluationCaseError("Evaluation cases must be a non-empty JSON array.")

    cases: list[EvaluationCase] = []
    seen_ids: set[str] = set()
    for position, raw_case in enumerate(raw_cases):
        prefix = f"Evaluation case at position {position}"
        if not isinstance(raw_case, dict):
            raise EvaluationCaseError(f"{prefix} must be a JSON object.")

        case_id = raw_case.get("case_id")
        question = raw_case.get("question")
        expected_source = raw_case.get("expected_source")
        expected_information = raw_case.get("expected_information")
        answerable = raw_case.get("answerable")
        question_type = raw_case.get("question_type")

        if not isinstance(case_id, str) or not case_id.strip():
            raise EvaluationCaseError(f"{prefix} needs a non-empty case_id.")
        if case_id in seen_ids:
            raise EvaluationCaseError(f"Duplicate evaluation case_id: {case_id}.")
        if not isinstance(question, str) or not question.strip():
            raise EvaluationCaseError(f"Case '{case_id}' needs a non-empty question.")
        if expected_source is not None and (
            not isinstance(expected_source, str) or not expected_source.strip()
        ):
            raise EvaluationCaseError(
                f"Case '{case_id}' expected_source must be a filename or null."
            )
        if expected_source is not None and Path(expected_source).name != expected_source:
            raise EvaluationCaseError(
                f"Case '{case_id}' expected_source must be a filename, not a path."
            )
        if not isinstance(expected_information, str) or not expected_information.strip():
            raise EvaluationCaseError(
                f"Case '{case_id}' needs non-empty expected_information."
            )
        if type(answerable) is not bool:
            raise EvaluationCaseError(f"Case '{case_id}' answerable must be a boolean.")
        if not isinstance(question_type, str) or question_type not in QUESTION_TYPES:
            raise EvaluationCaseError(
                f"Case '{case_id}' question_type must be one of "
                f"{', '.join(sorted(QUESTION_TYPES))}."
            )
        if answerable != (expected_source is not None):
            raise EvaluationCaseError(
                f"Case '{case_id}' must have a source when answerable and null when unanswerable."
            )
        if not answerable and question_type != "hard_negative":
            raise EvaluationCaseError(
                f"Unanswerable case '{case_id}' must use question_type 'hard_negative'."
            )
        if answerable and question_type == "hard_negative":
            raise EvaluationCaseError(
                f"Answerable case '{case_id}' cannot use question_type 'hard_negative'."
            )

        seen_ids.add(case_id)
        cases.append(
            EvaluationCase(
                case_id=case_id,
                question=question.strip(),
                expected_source=expected_source,
                expected_information=expected_information.strip(),
                answerable=answerable,
                question_type=question_type,
            )
        )
    if not any(case.answerable for case in cases):
        raise EvaluationCaseError("Evaluation cases must include an answerable question.")
    if not any(not case.answerable for case in cases):
        raise EvaluationCaseError("Evaluation cases must include an unanswerable question.")
    return cases


def _rate(count: int, total: int) -> dict[str, int | float]:
    return {"count": count, "total": total, "rate": count / total if total else 0.0}


def calculate_metrics(
    cases: list[EvaluationCase],
    results_by_case: dict[str, list[Any]],
) -> dict[str, Any]:
    if not cases:
        raise ValueError("Cannot calculate retrieval metrics for an empty case list.")
    answerable = [case for case in cases if case.answerable]
    unanswerable = [case for case in cases if not case.answerable]
    if not answerable or not unanswerable:
        raise ValueError("Metrics require at least one answerable and one unanswerable case.")

    source_hit_at_1 = 0
    source_hit_at_3 = 0
    for case in answerable:
        results = results_by_case.get(case.case_id, [])
        source_matches = [
            Path(result.chunk.source_path).name == case.expected_source
            for result in results[:TOP_K]
        ]
        source_hit_at_1 += bool(source_matches and source_matches[0])
        source_hit_at_3 += any(source_matches)

    threshold_metrics = []
    for threshold in THRESHOLDS:
        false_acceptances = sum(
            bool(results_by_case.get(case.case_id))
            and results_by_case[case.case_id][0].score >= threshold
            for case in unanswerable
        )
        false_rejections = sum(
            not results_by_case.get(case.case_id)
            or results_by_case[case.case_id][0].score < threshold
            for case in answerable
        )
        threshold_metrics.append(
            {
                "threshold": threshold,
                "false_acceptance": _rate(false_acceptances, len(unanswerable)),
                "false_rejection": _rate(false_rejections, len(answerable)),
            }
        )

    return {
        "source_hit_at_1": _rate(source_hit_at_1, len(answerable)),
        "source_hit_at_3": _rate(source_hit_at_3, len(answerable)),
        "threshold_candidates": threshold_metrics,
        "passage_sufficiency": "Not automatically assessed; see manual review file.",
    }


def validate_manual_review_data(review_data: Any) -> dict[str, Any]:
    if not isinstance(review_data, dict) or not isinstance(review_data.get("reviews"), list):
        raise ValueError("Manual review data must contain a reviews list.")
    seen_reviews: set[tuple[str, int]] = set()
    for position, review in enumerate(review_data["reviews"]):
        if not isinstance(review, dict):
            raise ValueError(f"Manual review at position {position} must be an object.")
        case_id = review.get("case_id")
        rank = review.get("rank")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"Manual review at position {position} needs a case_id.")
        if type(rank) is not int or rank < 1 or rank > TOP_K:
            raise ValueError(f"Manual review for '{case_id}' needs a rank from 1 to {TOP_K}.")
        key = (case_id, rank)
        if key in seen_reviews:
            raise ValueError(f"Duplicate manual review for case '{case_id}' at rank {rank}.")
        seen_reviews.add(key)
        label = review.get("label")
        if label is not None and (
            not isinstance(label, str) or label not in MANUAL_REVIEW_LABELS
        ):
            raise ValueError(
                f"Manual review for '{case_id}' label must be null or one of "
                f"{', '.join(sorted(MANUAL_REVIEW_LABELS))}."
            )
        if not isinstance(review.get("reviewer_note"), str):
            raise ValueError(f"Manual review for '{case_id}' needs a reviewer_note string.")
    return review_data


def _result_to_dict(result: Any, rank: int) -> dict[str, Any]:
    return {
        "rank": rank,
        "score": result.score,
        "source": result.chunk.source_path,
        "document_name": result.chunk.document_name,
        "page_number": result.chunk.page_number,
        "chunk_index": result.chunk.chunk_index,
        "passage_text": result.chunk.text,
    }


def _build_reports(
    cases: list[EvaluationCase],
    results_by_case: dict[str, list[Any]],
    run_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    raw_cases = []
    manual_reviews = []
    for case in cases:
        results = results_by_case.get(case.case_id, [])[:TOP_K]
        top_score = results[0].score if results else None
        source_hits = None
        if case.answerable:
            source_hits = {
                "hit_at_1": bool(
                    results and Path(results[0].chunk.source_path).name == case.expected_source
                ),
                "hit_at_3": any(
                    Path(result.chunk.source_path).name == case.expected_source
                    for result in results
                ),
            }
        raw_cases.append(
            {
                "case_id": case.case_id,
                "question": case.question,
                "question_type": case.question_type,
                "expected_answerable": case.answerable,
                "expected_source": case.expected_source,
                "expected_information": case.expected_information,
                "top_score": top_score,
                "candidate_threshold_decisions": {
                    f"{threshold:.2f}": (
                        top_score is not None and top_score >= threshold
                    )
                    for threshold in THRESHOLDS
                },
                "source_hits": source_hits,
                "retrieved_results": [
                    _result_to_dict(result, rank)
                    for rank, result in enumerate(results, start=1)
                ],
            }
        )
        for rank, result in enumerate(results, start=1):
            manual_reviews.append(
                {
                    "case_id": case.case_id,
                    "question": case.question,
                    "expected_answerable": case.answerable,
                    "expected_information": case.expected_information,
                    "rank": rank,
                    "source": result.chunk.source_path,
                    "chunk_index": result.chunk.chunk_index,
                    "passage_text": result.chunk.text,
                    "label": None,
                    "reviewer_note": "",
                }
            )

    raw_report = {
        "run_id": run_id,
        "thresholds_are_candidates_only": list(THRESHOLDS),
        "results": raw_cases,
        "metrics": calculate_metrics(cases, results_by_case),
    }
    manual_report = {
        "run_id": run_id,
        "instructions": (
            "For each passage, set label to sufficient, insufficient, or needs_review "
            "and add a reviewer_note. Null labels mean pending review. Do not infer labels "
            "from similarity scores."
        ),
        "reviews": manual_reviews,
    }
    return raw_report, validate_manual_review_data(manual_report)


def _print_report(raw_report: dict[str, Any], raw_path: Path, manual_path: Path) -> None:
    for case in raw_report["results"]:
        print(f"\n[{case['case_id']}] {case['question']}")
        print(
            f"Expected answerable: {'yes' if case['expected_answerable'] else 'no'}; "
            f"source: {case['expected_source'] or 'none'}"
        )
        print(f"Expected information: {case['expected_information']}")
        hits = case["source_hits"]
        if hits is None:
            print("Source Hit@1/Hit@3: not applicable for an unanswerable case")
        else:
            print(f"Source Hit@1: {hits['hit_at_1']}; Hit@3: {hits['hit_at_3']}")
        print("Candidate top-score decisions (evaluation only):")
        for threshold, accepted in case["candidate_threshold_decisions"].items():
            print(f"  {threshold}: {'accept' if accepted else 'reject'}")
        if not case["retrieved_results"]:
            print("Retrieved results: none")
        for result in case["retrieved_results"]:
            page = f", page {result['page_number']}" if result["page_number"] else ""
            print(
                f"  Rank {result['rank']} | score {result['score']} | "
                f"{result['document_name']} ({result['source']}) | "
                f"chunk {result['chunk_index']}{page}"
            )
            print(f"  Passage: {result['passage_text']}")
            print("  Passage sufficiency: pending manual review")

    metrics = raw_report["metrics"]
    print("\nAggregate source hits for answerable cases:")
    for key in ("source_hit_at_1", "source_hit_at_3"):
        metric = metrics[key]
        print(f"{key}: {metric['count']}/{metric['total']} ({metric['rate']:.1%})")
    print("\nCandidate threshold error rates (not production thresholds):")
    for candidate in metrics["threshold_candidates"]:
        accepted = candidate["false_acceptance"]
        rejected = candidate["false_rejection"]
        print(
            f"{candidate['threshold']:.2f}: false acceptance "
            f"{accepted['count']}/{accepted['total']} ({accepted['rate']:.1%}); "
            f"false rejection {rejected['count']}/{rejected['total']} "
            f"({rejected['rate']:.1%})"
        )
    print("\nSource hits do not establish passage sufficiency; no labels were inferred.")
    print(f"Raw retrieval results: {raw_path}")
    print(f"Manual passage review template: {manual_path}")


def _print_error_chain(error: Exception) -> None:
    print(f"Evaluation failed: {error}", file=sys.stderr)
    cause: BaseException | None = error.__cause__
    while cause is not None:
        print(f"Caused by: {cause}", file=sys.stderr)
        cause = cause.__cause__


def run_evaluation(dataset_path: Path = EVALUATION_CASES_PATH) -> None:
    cases = load_evaluation_cases(dataset_path)
    documents = load_documents(DOCUMENTS_DIRECTORY)
    if not documents:
        raise DocumentLoadError(
            f"No supported sample documents were found under {DOCUMENTS_DIRECTORY}."
        )

    chunks = chunk_documents(documents)
    if not chunks:
        raise ValueError(f"No text chunks were generated from {DOCUMENTS_DIRECTORY}.")

    vector_store = VectorStore(index_dir=VECTOR_STORE_DIRECTORY)
    vector_store.build_index(chunks)
    vector_store.save()
    results_by_case = {}
    for case in cases:
        results_by_case[case.case_id] = vector_store.search(case.question, top_k=TOP_K)

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    raw_report, manual_report = _build_reports(cases, results_by_case, run_id)
    run_directory = EVALUATION_RUNS_DIRECTORY / run_id
    run_directory.mkdir(parents=True, exist_ok=False)
    raw_path = run_directory / "retrieval_results.json"
    manual_path = run_directory / "manual_reviews.json"
    raw_path.write_text(
        json.dumps(raw_report, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    manual_path.write_text(
        json.dumps(manual_report, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    _print_report(raw_report, raw_path, manual_path)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate retrieval against a question dataset.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=EVALUATION_CASES_PATH,
        help=(
            "Evaluation JSON file. Relative paths are resolved from the project root. "
            "Defaults to data/evaluation/retrieval_cases.json."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    dataset_path = args.dataset
    if not dataset_path.is_absolute():
        dataset_path = PROJECT_ROOT / dataset_path

    try:
        run_evaluation(dataset_path)
    except Exception as exc:
        _print_error_chain(exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

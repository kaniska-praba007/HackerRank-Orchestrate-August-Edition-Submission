"""Entry point for foundation validation and batch CSV generation."""
from __future__ import annotations

import argparse
import json
import os
import statistics
from pathlib import Path

from src.analysts.content_media import ContentMediaAnalyst
from src.analysts.trust_context import TrustContextAnalyst
from src.analysts.user_preference import UserPreferenceAnalyst
from src.cache import DiskCache, metrics
from src.config import load_config
from src.context import ContextBuilder
from src.evaluation import OfflineEvaluator, format_summary, write_report
from src.ingestion import load_dataset, load_sample_examples
from src.ingestion.joins import DatasetJoins
from src.media import MediaLoader, OcrService, TranscriptionService
from src.orchestrator import RouterOrchestrator
from src.output import CsvWriter


def build_router(dataset_dir: Path, cache_dir: Path, config_dir: Path = Path("configs")) -> tuple[RouterOrchestrator, DiskCache]:
    bundle = load_dataset(dataset_dir)
    joins = DatasetJoins.from_bundle(bundle)
    cache = DiskCache(cache_dir, version="1")

    # Wire LLM if API key is available — analysts fall back to rules when router is None
    model_router = None
    if not os.environ.get("GEMINI_API_KEY"):
        for fname in (".env", ".env.example"):
            path = Path(fname)
            if path.is_file():
                key = None
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip().startswith("GEMINI_API_KEY="):
                        key = line.split("=", 1)[1].strip()
                        break
                if key:
                    os.environ["GEMINI_API_KEY"] = key
                    break

    try:
        from src.llm import GeminiClient, ModelRouter
        client = GeminiClient()
        if client.configured:
            models_cfg = load_config(config_dir / "models.yaml")
            model_router = ModelRouter(models_cfg, client)
    except Exception:
        pass  # LLM is optional — never crash at build time

    llm_kwargs = {"model_router": model_router, "cache": cache}
    router = RouterOrchestrator(
        ContextBuilder(joins),
        ContentMediaAnalyst(
            MediaLoader(dataset_dir, bundle),
            OcrService(cache),
            TranscriptionService(cache),
            **llm_kwargs,
        ),
        TrustContextAnalyst(**llm_kwargs),
        UserPreferenceAnalyst(),
        **llm_kwargs,
    )
    return router, cache


def _write_confidence_report(states: list, path: Path) -> None:
    """Priority 5: confidence distribution analysis."""
    confidences = [
        s.output.confidence
        for s in states
        if s.output is not None and s.output.confidence is not None
    ]
    if not confidences:
        return
    buckets = {"0.0-0.35": 0, "0.35-0.55": 0, "0.55-0.75": 0, "0.75-0.90": 0, "0.90-1.0": 0}
    for c in confidences:
        if c < 0.35:
            buckets["0.0-0.35"] += 1
        elif c < 0.55:
            buckets["0.35-0.55"] += 1
        elif c < 0.75:
            buckets["0.55-0.75"] += 1
        elif c < 0.90:
            buckets["0.75-0.90"] += 1
        else:
            buckets["0.90-1.0"] += 1
    report = {
        "total": len(confidences),
        "min": round(min(confidences), 4),
        "max": round(max(confidences), 4),
        "mean": round(statistics.mean(confidences), 4),
        "median": round(statistics.median(confidences), 4),
        "stdev": round(statistics.stdev(confidences), 4) if len(confidences) > 1 else 0.0,
        "distribution_buckets": buckets,
        "calibration_notes": {
            "desired_scam_mute": "0.90+",
            "desired_notify": "0.75-0.90",
            "desired_digest": "0.55-0.80",
            "desired_ambiguous": "0.35-0.60",
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="WhatsApp notification router.")
    parser.add_argument("--dataset-dir", type=Path, default=Path("dataset"))
    parser.add_argument("--config-dir", type=Path, default=Path("configs"))
    parser.add_argument("--cache-dir", type=Path, default=Path("cache/diskcache"))
    parser.add_argument("--output", type=Path, default=Path("dataset/output.csv"))
    parser.add_argument("--run", action="store_true", help="Process all messages and write output.csv")
    parser.add_argument("--eval", action="store_true", help="Run offline evaluation on sample_messages.csv")
    parser.add_argument("--eval-report", type=Path, default=Path("outputs/evals/sample_eval.json"))
    parser.add_argument("--confidence-report", type=Path, default=Path("outputs/evals/confidence_report.json"))
    parser.add_argument("--cache-metrics", type=Path, default=Path("outputs/logs/cache_metrics.json"))
    args = parser.parse_args()

    for name in ("models.yaml", "prompts.yaml", "thresholds.yaml", "cache.yaml"):
        load_config(args.config_dir / name)

    dataset = load_dataset(args.dataset_dir)
    if args.eval:
        router, cache = build_router(args.dataset_dir, args.cache_dir, args.config_dir)
        try:
            report = OfflineEvaluator(router).evaluate(load_sample_examples(args.dataset_dir))
        finally:
            cache.close()
        write_report(report, args.eval_report)
        print(format_summary(report))
        print(f"Report written to {args.eval_report}")
        return 0

    if not args.run:
        print(f"Foundation ready: {len(dataset.messages)} messages; {len(dataset.context_tables)} context tables.")
        return 0

    router, cache = build_router(args.dataset_dir, args.cache_dir, args.config_dir)
    try:
        states = [router.process(message) for message in dataset.messages]
    finally:
        cache.close()

    report = CsvWriter().write_states(args.output, states)
    print(
        f"Wrote {report.rows_written} rows to {report.path}; "
        f"skipped {report.rows_skipped} rows that failed evaluation."
    )

    # Priority 2: Cache metrics report
    metrics.write(args.cache_metrics)
    print(f"Cache metrics written to {args.cache_metrics}")

    # Priority 5: Confidence distribution report
    _write_confidence_report(states, args.confidence_report)
    print(f"Confidence report written to {args.confidence_report}")

    return 0 if report.rows_skipped == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

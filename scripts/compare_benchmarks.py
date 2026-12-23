"""Compare baseline and cached k6 JSON summaries and emit report + chart."""

import argparse
import json
from pathlib import Path
from typing import Any


def _pct_reduction(baseline: float, cached: float) -> float:
    if baseline == 0:
        return 0.0
    return round(((baseline - cached) / baseline) * 100, 2)


def _pct_improvement(baseline: float, cached: float) -> float:
    if baseline == 0:
        return 0.0
    return round(((cached - baseline) / baseline) * 100, 2)


def _extract_k6(summary_path: Path) -> dict[str, Any]:
    with summary_path.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)
    metrics = raw.get("metrics", {})
    dur = metrics.get("http_req_duration", {})
    dur = dur.get("values", dur)
    reqs = metrics.get("http_reqs", {})
    reqs = reqs.get("values", reqs)
    failed = metrics.get("http_req_failed", {})
    failed = failed.get("values", failed)
    checks = metrics.get("checks", {})
    checks = checks.get("values", checks)

    failed_rate = float(failed.get("value", failed.get("rate", 0.0)))
    checks_rate = float(checks.get("value", checks.get("rate", 0.0)))

    return {
        "total_requests": int(reqs.get("count", 0)),
        "rps": round(float(reqs.get("rate", 0.0)), 2),
        "avg_ms": round(float(dur.get("avg", 0.0)), 2),
        "med_ms": round(float(dur.get("med", 0.0)), 2),
        "p90_ms": round(float(dur.get("p(90)", 0.0)), 2),
        "p95_ms": round(float(dur.get("p(95)", 0.0)), 2),
        "p99_ms": round(float(dur.get("p(99)", 0.0)), 2),
        "max_ms": round(float(dur.get("max", 0.0)), 2),
        "error_rate_pct": round(failed_rate * 100, 2),
        "checks_pass_pct": round(checks_rate * 100, 2),
    }


def _try_generate_chart(base: dict[str, Any], cached: dict[str, Any], out_png: Path) -> bool:
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    labels = ["Avg (ms)", "Median (ms)", "P95 (ms)", "P99 (ms)"]
    base_vals = [base["avg_ms"], base["med_ms"], base["p95_ms"], base["p99_ms"]]
    cached_vals = [cached["avg_ms"], cached["med_ms"], cached["p95_ms"], cached["p99_ms"]]

    x = range(len(labels))
    width = 0.35

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    axes[0].bar(
        [i - width / 2 for i in x], base_vals, width, label="Without Cache", color="#dc2626"
    )
    axes[0].bar(
        [i + width / 2 for i in x], cached_vals, width, label="With Redis Cache", color="#16a34a"
    )
    axes[0].set_xticks(list(x))
    axes[0].set_xticklabels(labels)
    axes[0].set_ylabel("Latency (ms)")
    axes[0].set_title("HTTP Latency Comparison")
    axes[0].legend()
    axes[0].grid(axis="y", alpha=0.3)

    axes[1].bar(
        ["Without Cache", "With Redis Cache"],
        [base["rps"], cached["rps"]],
        color=["#dc2626", "#16a34a"],
    )
    axes[1].set_ylabel("Requests / sec (RPS)")
    axes[1].set_title("Throughput Comparison")
    axes[1].grid(axis="y", alpha=0.3)

    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=150)
    plt.close(fig)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare baseline vs cached k6 benchmark JSONs.")
    parser.add_argument("--baseline", required=True, help="Baseline k6 summary JSON path")
    parser.add_argument("--cached", required=True, help="Cached k6 summary JSON path")
    parser.add_argument("--baseline-stats", help="Optional baseline internal cache stats JSON")
    parser.add_argument("--cached-stats", help="Optional cached internal cache stats JSON")
    parser.add_argument("--out-json", default="reports/comparison/comparison.json")
    parser.add_argument("--out-chart", default="reports/comparison/benchmark_comparison.png")
    args = parser.parse_args()

    base = _extract_k6(Path(args.baseline))
    cached = _extract_k6(Path(args.cached))

    base_stats = (
        json.loads(Path(args.baseline_stats).read_text("utf-8")) if args.baseline_stats else {}
    )
    cached_stats = (
        json.loads(Path(args.cached_stats).read_text("utf-8")) if args.cached_stats else {}
    )

    comparison = {
        "baseline": base,
        "cached": cached,
        "baseline_internal_stats": base_stats,
        "cached_internal_stats": cached_stats,
        "changes": {
            "avg_latency_reduction_pct": _pct_reduction(base["avg_ms"], cached["avg_ms"]),
            "median_latency_reduction_pct": _pct_reduction(base["med_ms"], cached["med_ms"]),
            "p95_latency_reduction_pct": _pct_reduction(base["p95_ms"], cached["p95_ms"]),
            "p99_latency_reduction_pct": _pct_reduction(base["p99_ms"], cached["p99_ms"]),
            "throughput_improvement_pct": _pct_improvement(base["rps"], cached["rps"]),
        },
    }

    out_path = Path(args.out_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(comparison, indent=2), encoding="utf-8")

    chart_ok = _try_generate_chart(base, cached, Path(args.out_chart))
    print(f"Comparison saved to {out_path} (chart generated: {chart_ok})")
    print(json.dumps(comparison["changes"], indent=2))


if __name__ == "__main__":
    main()

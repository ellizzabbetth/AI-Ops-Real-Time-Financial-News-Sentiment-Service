"""
Simulate production financial sentiment traffic and log monitoring metrics.

Run from the project root:
    python monitoring/stream.py

The FastAPI application must already be running.
"""

import json
import logging
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

import mlflow
import pandas as pd
import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

API_URL = (
    f"http://{os.getenv('API_HOST', 'localhost')}:"
    f"{os.getenv('API_PORT', '8000')}"
)
MLFLOW_TRACKING_URI = os.getenv(
    "MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"
)
MLFLOW_EXPERIMENT_NAME = os.getenv(
    "MLFLOW_EXPERIMENT_NAME", "financial_sentiment"
)

WINDOW_SIZE = int(os.getenv("MONITORING_WINDOW_SIZE", "50"))
SLEEP_MS = int(os.getenv("MONITORING_SLEEP_MS", "100"))
REQUEST_TIMEOUT = int(os.getenv("MONITORING_REQUEST_TIMEOUT", "30"))

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("finbert-monitoring")


def log_event(level: str, message: str, **fields: Any) -> None:
    """Write one machine-readable JSON log record."""
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": level.upper(),
        "message": message,
        **fields,
    }
    logger.log(
        getattr(logging, level.upper(), logging.INFO),
        json.dumps(record, default=str),
    )


def percentile(values: list[float], percentage: float) -> float:
    """Calculate a percentile using linear interpolation."""
    if not values:
        return 0.0

    ordered = sorted(values)
    position = (len(ordered) - 1) * percentage / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower

    return ordered[lower] + (
        ordered[upper] - ordered[lower]
    ) * fraction


def predict(text: str) -> dict[str, Any]:
    """Send one headline to the API and measure end-to-end latency."""
    started = time.perf_counter()

    response = requests.post(
        f"{API_URL}/predict",
        json={"text": text},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    result = response.json()
    result["request_latency_ms"] = (
        time.perf_counter() - started
    ) * 1000

    return result


def calculate_metrics(window: list[dict[str, Any]]) -> dict[str, float]:
    """Calculate sentiment distribution, confidence, and latency metrics."""
    count = len(window)
    if count == 0:
        raise ValueError("Cannot calculate metrics for an empty window.")

    sentiments = [
        str(item["sentiment"]).strip().lower()
        for item in window
    ]
    confidences = [
        float(item["confidence"])
        for item in window
    ]
    inference_latencies = [
        float(item["latency_ms"])
        for item in window
    ]
    request_latencies = [
        float(item["request_latency_ms"])
        for item in window
    ]

    return {
        "window_size": count,
        "positive_count": sentiments.count("positive"),
        "negative_count": sentiments.count("negative"),
        "neutral_count": sentiments.count("neutral"),
        "pct_positive": 100 * sentiments.count("positive") / count,
        "pct_negative": 100 * sentiments.count("negative") / count,
        "pct_neutral": 100 * sentiments.count("neutral") / count,
        "avg_confidence": mean(confidences),
        "min_confidence": min(confidences),
        "max_confidence": max(confidences),
        "avg_inference_latency_ms": mean(inference_latencies),
        "p50_inference_latency_ms": percentile(inference_latencies, 50),
        "p95_inference_latency_ms": percentile(inference_latencies, 95),
        "avg_request_latency_ms": mean(request_latencies),
        "p50_request_latency_ms": percentile(request_latencies, 50),
        "p95_request_latency_ms": percentile(request_latencies, 95),
    }


def log_window(
    window: list[dict[str, Any]],
    window_idx: int,
) -> dict[str, float]:
    """Log one observation window to MLflow and structured application logs."""
    metrics = calculate_metrics(window)

    mlflow.log_metrics(metrics, step=window_idx)

    log_event(
        "INFO",
        "Monitoring window completed",
        window_index=window_idx,
        **metrics,
    )

    print(
        f"Window {window_idx}: {int(metrics['window_size'])} predictions | "
        f"positive {metrics['pct_positive']:.1f}% | "
        f"neutral {metrics['pct_neutral']:.1f}% | "
        f"negative {metrics['pct_negative']:.1f}% | "
        f"confidence {metrics['avg_confidence']:.3f} | "
        f"inference latency {metrics['avg_inference_latency_ms']:.1f} ms | "
        f"request latency {metrics['avg_request_latency_ms']:.1f} ms"
    )

    return metrics


def main() -> None:
    """Simulate traffic and record window-level and overall metrics."""
    stream_path = PROJECT_ROOT / "data" / "stream.csv"

    if not stream_path.exists():
        raise FileNotFoundError(
            f"{stream_path} does not exist. Run the data preparation pipeline first."
        )

    dataframe = pd.read_csv(stream_path)

    if "text" not in dataframe.columns:
        raise ValueError("data/stream.csv must contain a 'text' column.")

    headlines = (
        dataframe["text"]
        .dropna()
        .astype(str)
        .loc[lambda values: values.str.strip().ne("")]
        .tolist()
    )

    if not headlines:
        raise ValueError("No usable headlines found in data/stream.csv.")

    if WINDOW_SIZE < 1:
        raise ValueError("MONITORING_WINDOW_SIZE must be at least 1.")

    log_event(
        "INFO",
        "Starting monitoring stream",
        api_url=API_URL,
        headline_count=len(headlines),
        window_size=WINDOW_SIZE,
        sleep_ms=SLEEP_MS,
    )

    # Verify API readiness before creating the MLflow run.
    health_response = requests.get(
        f"{API_URL}/health",
        timeout=REQUEST_TIMEOUT,
    )
    health_response.raise_for_status()

    mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
    mlflow.set_experiment(MLFLOW_EXPERIMENT_NAME)

    all_results: list[dict[str, Any]] = []
    window: list[dict[str, Any]] = []
    window_idx = 0
    n_errors = 0
    started = time.perf_counter()

    with mlflow.start_run(run_name="production-monitoring-stream"):
        mlflow.set_tags({
            "type": "monitoring",
            "source": "data/stream.csv",
            "api_url": API_URL,
        })
        mlflow.log_params({
            "window_size": WINDOW_SIZE,
            "sleep_ms": SLEEP_MS,
            "request_timeout_seconds": REQUEST_TIMEOUT,
            "n_headlines": len(headlines),
        })

        for index, headline in enumerate(headlines, start=1):
            try:
                result = predict(headline)
                window.append(result)
                all_results.append(result)

            except requests.RequestException as exc:
                n_errors += 1
                log_event(
                    "ERROR",
                    "Prediction request failed",
                    headline_index=index,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )

            if len(window) >= WINDOW_SIZE:
                log_window(window, window_idx)
                window = []
                window_idx += 1

            if SLEEP_MS > 0:
                time.sleep(SLEEP_MS / 1000)

        if window:
            log_window(window, window_idx)
            window_idx += 1

        duration_seconds = time.perf_counter() - started

        mlflow.log_metrics({
            "total_headlines": len(headlines),
            "successful_predictions": len(all_results),
            "failed_requests": n_errors,
            "total_windows": window_idx,
            "stream_duration_seconds": duration_seconds,
        })

        if all_results:
            overall = calculate_metrics(all_results)
            mlflow.log_metrics({
                f"overall_{name}": value
                for name, value in overall.items()
            })

            log_event(
                "INFO",
                "Overall monitoring summary",
                **overall,
                failed_requests=n_errors,
                stream_duration_seconds=round(duration_seconds, 3),
            )

        log_event(
            "INFO",
            "Monitoring stream completed",
            successful_predictions=len(all_results),
            failed_requests=n_errors,
            windows_logged=window_idx,
            duration_seconds=round(duration_seconds, 3),
        )

    print(
        f"Monitoring complete: {len(all_results)} successful predictions, "
        f"{n_errors} failed requests, {window_idx} windows."
    )


if __name__ == "__main__":
    main()

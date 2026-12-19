try:
    from prometheus_client import Counter, Gauge, Histogram
    from prometheus_client import generate_latest as prometheus_generate_latest

    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False

    # Create no-op stubs when prometheus_client is not available
    class Counter:
        def __init__(self, *args, **kwargs):
            pass

        def labels(self, *args, **kwargs):
            return self

        def inc(self, amount=1):
            pass

    class Histogram:
        def __init__(self, *args, **kwargs):
            pass

        def labels(self, *args, **kwargs):
            return self

        def observe(self, amount):
            pass

    class Gauge:
        def __init__(self, *args, **kwargs):
            pass

        def labels(self, *args, **kwargs):
            return self

        def set(self, amount):
            pass

    def prometheus_generate_latest():
        return b"# prometheus_client not installed\n"


# Request metrics
inference_requests_total = Counter(
    "inference_requests_total",
    "Total number of inference requests",
    ["provider", "status"],
)

inference_requests_duration_seconds = Histogram(
    "inference_request_duration_seconds",
    "Inference request duration in seconds",
    ["provider"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

# Token metrics
input_tokens_total = Counter(
    "input_tokens_total",
    "Total number of input tokens processed",
    ["provider"],
)

output_tokens_total = Counter(
    "output_tokens_total",
    "Total number of output tokens generated",
    ["provider"],
)

# Benchmark metrics use only bounded status and execution-type labels.
benchmark_executions_total = Counter(
    "benchmark_executions_total",
    "Completed benchmark executions by terminal status, provider, and execution type",
    ["status", "provider", "execution_type"],
)

benchmark_execution_duration_seconds = Histogram(
    "benchmark_execution_duration_seconds",
    "Wall-clock benchmark execution duration in seconds",
    ["provider", "execution_type"],
)

benchmark_requests_processed_total = Counter(
    "benchmark_requests_processed_total",
    "Total benchmark requests processed, successful and failed",
    ["provider", "execution_type"],
)

benchmark_failed_requests_total = Counter(
    "benchmark_failed_requests_total",
    "Failed benchmark requests",
    ["provider", "execution_type"],
)

benchmark_request_latency_seconds = Histogram(
    "benchmark_request_latency_seconds",
    "Observed benchmark request latency in seconds",
    ["provider", "execution_type"],
)

benchmark_input_tokens_per_second = Gauge(
    "benchmark_input_tokens_per_second",
    "Input token throughput for the latest completed benchmark",
    ["provider", "execution_type"],
)

benchmark_output_tokens_per_second = Gauge(
    "benchmark_output_tokens_per_second",
    "Output token throughput for the latest completed benchmark",
    ["provider", "execution_type"],
)


def generate_metrics() -> bytes:
    """Generate Prometheus metrics in text format."""
    return prometheus_generate_latest()

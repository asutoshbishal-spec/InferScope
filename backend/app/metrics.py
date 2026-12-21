from starlette.types import ASGIApp, Message, Receive, Scope, Send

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


# HTTP request metrics
http_requests_total = Counter(
    "http_requests_total",
    "Total completed HTTP requests",
    ["method", "route", "status"],
)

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


def _route_template(scope: Scope) -> str:
    """Return the matched route's path template, or ``unmatched``."""
    fastapi_scope = scope.get("fastapi")
    if isinstance(fastapi_scope, dict):
        route_context = fastapi_scope.get("effective_route_context")
        path_format = getattr(route_context, "path_format", None)
        if path_format:
            return path_format
    route = scope.get("route")
    return getattr(route, "path", None) or "unmatched"


class HttpMetricsMiddleware:
    """ASGI middleware that counts completed HTTP requests.

    The ``route`` label uses the matched route's path template (for example
    ``/api/v1/inference/{inference_id}``) and falls back to ``unmatched`` for
    requests that match no route, keeping label cardinality bounded.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == "/metrics":
            await self.app(scope, receive, send)
            return

        method = scope["method"]
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            status_code = 500
            raise
        finally:
            route_path = _route_template(scope)
            http_requests_total.labels(
                method=method,
                route=route_path,
                status=str(status_code),
            ).inc()


def generate_metrics() -> bytes:
    """Generate Prometheus metrics in text format."""
    return prometheus_generate_latest()

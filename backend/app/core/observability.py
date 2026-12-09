"""Telemetria da API: métricas no formato do Prometheus e logs estruturados.

Métricas (expostas em /metrics e coletadas pelo Prometheus):
- tráfego, erros e latência de cada rota (os "sinais de ouro" do SRE);
- consumo de recursos do processo (CPU, memória), pelo coletor padrão;
- indicadores do negócio: logins, sessões ativas e ações no cofre.

Logs: uma linha JSON por evento na saída padrão. O Docker guarda essas linhas,
o Grafana Alloy as envia ao Loki, e o Grafana permite filtrá-las por campo.
Senhas, tokens e dados das credenciais nunca entram nos logs.
"""

import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone

from fastapi import Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

# --- Métricas -------------------------------------------------------------------

# O rótulo "route" usa o modelo da rota (/credentials/{credential_id}), e não o
# caminho real: com um id por credencial, o número de séries cresceria sem fim.
HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Requisições HTTP atendidas",
    ["method", "route", "status"],
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Tempo de resposta das requisições HTTP",
    ["method", "route"],
    # O login é lento de propósito (Argon2), por isso os buckets vão até 5 s.
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
HTTP_IN_PROGRESS = Gauge("http_requests_in_progress", "Requisições sendo atendidas agora")

LOGINS = Counter("securevault_logins_total", "Tentativas de login por resultado", ["result"])
AUDIT_EVENTS = Counter("securevault_audit_events_total", "Ações registradas no histórico", ["action"])
ACTIVE_SESSIONS = Gauge("securevault_active_sessions", "Sessões de login abertas")
APP_INFO = Gauge("securevault_app_info", "Versão da API em execução", ["version"])

# Não entram nas métricas nem nos logs de requisição: são chamadas da própria
# infraestrutura (Prometheus e healthcheck), e não de usuários.
_SILENT_PATHS = {"/metrics", "/health"}


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def _route_of(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", None) or "unmatched"


# --- Logs -------------------------------------------------------------------------

_STANDARD_ATTRS = set(vars(logging.LogRecord("", 0, "", 0, "", (), None))) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """Uma linha JSON por registro, com os campos extras passados em extra={...}."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        entry.update({k: v for k, v in vars(record).items() if k not in _STANDARD_ATTRS})
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())

    # O Uvicorn configura os próprios loggers antes de carregar a API. Eles passam
    # a usar o formato JSON, e o log de acesso dele é desligado, porque o
    # middleware abaixo registra cada requisição com mais detalhes.
    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True


logger = logging.getLogger("securevault")
request_logger = logging.getLogger("securevault.request")

# --- Middleware ------------------------------------------------------------------

_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


async def observe_request(request: Request, call_next):
    """Mede, registra e identifica cada requisição.

    O id vem do cabeçalho X-Request-ID (se for válido) ou é gerado aqui, e volta
    na resposta. Com ele, uma reclamação de usuário leva à linha exata do log.
    """
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex
    request.state.request_id = request_id

    silent = request.url.path in _SILENT_PATHS
    start = time.perf_counter()
    status = 500
    if not silent:
        HTTP_IN_PROGRESS.inc()
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception:
        logger.exception("unhandled error", extra={"request_id": request_id})
        raise
    finally:
        duration = time.perf_counter() - start
        if not silent:
            HTTP_IN_PROGRESS.dec()
            route = _route_of(request)
            HTTP_REQUESTS.labels(request.method, route, str(status)).inc()
            HTTP_LATENCY.labels(request.method, route).observe(duration)
            level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
            request_logger.log(
                level,
                "request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "route": route,
                    "status": status,
                    "duration_ms": round(duration * 1000, 1),
                },
            )

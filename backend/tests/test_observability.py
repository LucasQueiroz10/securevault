import json
import logging

from prometheus_client import REGISTRY

from app.core.observability import JsonFormatter
from tests.conftest import PASSWORD


def sample(name, **labels):
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_metrics_endpoint_exposes_prometheus_format(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    for metric in ("http_requests_total", "http_request_duration_seconds", "securevault_app_info", "securevault_active_sessions"):
        assert metric in response.text


def test_metrics_are_not_in_the_api_documentation(client):
    assert "/metrics" not in client.get("/openapi.json").json()["paths"]


def test_requests_are_counted_by_route_template(client, auth):
    before = sample("http_requests_total", method="GET", route="/credentials/{credential_id}", status="404")

    client.get("/credentials/00000000-0000-0000-0000-000000000000", headers=auth)
    client.get("/credentials/11111111-1111-1111-1111-111111111111", headers=auth)

    after = sample("http_requests_total", method="GET", route="/credentials/{credential_id}", status="404")
    assert after - before == 2


def test_latency_is_measured(client):
    before = sample("http_request_duration_seconds_count", method="GET", route="/")
    client.get("/")
    assert sample("http_request_duration_seconds_count", method="GET", route="/") - before == 1


def test_unknown_paths_share_one_label(client):
    before = sample("http_requests_total", method="GET", route="unmatched", status="404")
    client.get("/nao-existe-1")
    client.get("/nao-existe-2")
    assert sample("http_requests_total", method="GET", route="unmatched", status="404") - before == 2


def test_infrastructure_calls_are_not_counted(client):
    before = sample("http_requests_total", method="GET", route="/health", status="200")
    client.get("/health")
    client.get("/metrics")
    assert sample("http_requests_total", method="GET", route="/health", status="200") == before


def test_login_results_are_counted(client):
    client.post("/auth/register", json={"username": "lucas", "password": PASSWORD})
    success = sample("securevault_logins_total", result="success")
    failure = sample("securevault_logins_total", result="failure")

    client.post("/auth/login", json={"username": "lucas", "password": "errada123"})
    client.post("/auth/login", json={"username": "lucas", "password": PASSWORD})

    assert sample("securevault_logins_total", result="success") - success == 1
    assert sample("securevault_logins_total", result="failure") - failure == 1


def test_active_sessions_gauge_follows_logins(client, auth):
    assert sample("securevault_active_sessions") == 1
    client.post("/auth/logout", headers=auth)
    assert sample("securevault_active_sessions") == 0


def test_vault_actions_are_counted(client, auth):
    before = sample("securevault_audit_events_total", action="created")
    client.post("/credentials", json={"title": "GitHub", "password": "segredo123"}, headers=auth)
    assert sample("securevault_audit_events_total", action="created") - before == 1


def test_request_id_is_returned_and_reused(client):
    generated = client.get("/").headers["x-request-id"]
    assert len(generated) == 32

    assert client.get("/", headers={"X-Request-ID": "demo-123"}).headers["x-request-id"] == "demo-123"
    # Um id malformado não é repetido na resposta nem nos logs.
    assert client.get("/", headers={"X-Request-ID": "a b\nc"}).headers["x-request-id"] != "a b\nc"


def test_requests_are_logged_as_structured_events(client, caplog):
    with caplog.at_level(logging.INFO, logger="securevault.request"):
        client.get("/", headers={"X-Request-ID": "log-test"})

    record = next(r for r in caplog.records if getattr(r, "request_id", None) == "log-test")
    assert record.route == "/"
    assert record.status == 200
    assert record.duration_ms >= 0


def test_logs_never_contain_passwords(client, caplog):
    with caplog.at_level(logging.DEBUG):
        client.post("/auth/register", json={"username": "lucas", "password": PASSWORD})
        client.post("/auth/login", json={"username": "lucas", "password": "senha-errada-xyz"})
        client.post("/auth/login", json={"username": "lucas", "password": PASSWORD})

    text = "\n".join(JsonFormatter().format(r) for r in caplog.records)
    assert "login failed" in text
    assert PASSWORD not in text
    assert "senha-errada-xyz" not in text


def test_json_formatter_outputs_one_json_object_per_line():
    record = logging.LogRecord("securevault", logging.WARNING, __file__, 1, "login failed", (), None)
    record.username = "lucas"

    line = JsonFormatter().format(record)

    data = json.loads(line)
    assert "\n" not in line
    assert data["level"] == "warning"
    assert data["message"] == "login failed"
    assert data["username"] == "lucas"

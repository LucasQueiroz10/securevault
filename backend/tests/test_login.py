from app.core.sessions import LoginThrottle, SessionStore
from tests.conftest import PASSWORD, login


def test_login_returns_token(client):
    client.post("/auth/register", json={"username": "lucas", "password": PASSWORD})

    response = client.post("/auth/login", json={"username": "lucas", "password": PASSWORD})

    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert len(data["access_token"]) >= 40
    assert data["expires_in"] > 0


def test_wrong_password_and_unknown_user_get_the_same_answer(client):
    client.post("/auth/register", json={"username": "lucas", "password": PASSWORD})

    wrong_password = client.post("/auth/login", json={"username": "lucas", "password": "errada123"})
    unknown_user = client.post("/auth/login", json={"username": "ninguem", "password": "errada123"})

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


def test_login_is_locked_after_repeated_failures(client):
    client.post("/auth/register", json={"username": "lucas", "password": PASSWORD})
    for _ in range(5):
        client.post("/auth/login", json={"username": "lucas", "password": "errada123"})

    response = client.post("/auth/login", json={"username": "lucas", "password": PASSWORD})

    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


def test_me_requires_a_valid_token(client, auth):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer inventado"}).status_code == 401
    assert client.get("/auth/me", headers=auth).json() == {"username": "lucas"}


def test_logout_revokes_the_token(client, auth):
    assert client.post("/auth/logout", headers=auth).status_code == 204
    assert client.get("/auth/me", headers=auth).status_code == 401


def test_sessions_are_independent(client):
    first = login(client, "lucas")
    second = login(client, "lucas")

    client.post("/auth/logout", headers=first)

    assert client.get("/auth/me", headers=second).status_code == 200


def test_auth_responses_are_not_cached(client, auth):
    assert client.get("/auth/me", headers=auth).headers["cache-control"] == "no-store"


def test_session_expires():
    now = [1000.0]
    store = SessionStore(ttl_seconds=60, clock=lambda: now[0])
    token = store.create(user_id=None, username="lucas", key=b"k" * 32)

    now[0] += 59
    assert store.get(token) is not None
    now[0] += 2
    assert store.get(token) is None


def test_lockout_ends_and_success_resets_the_counter():
    now = [0.0]
    throttle = LoginThrottle(max_attempts=2, lockout_seconds=30, clock=lambda: now[0])
    throttle.register_failure("lucas")
    throttle.register_failure("lucas")
    assert throttle.seconds_locked("lucas") > 0

    now[0] += 31
    assert throttle.seconds_locked("lucas") == 0

    throttle.register_failure("lucas")
    throttle.reset("lucas")
    throttle.register_failure("lucas")
    assert throttle.seconds_locked("lucas") == 0

from tests.conftest import PASSWORD, login


def actions(client, auth):
    return [(e["action"], e["credential_title"]) for e in client.get("/audit", headers=auth).json()]


def test_actions_are_recorded_newest_first(client, auth):
    created = client.post("/credentials", json={"title": "GitHub", "password": "segredo123"}, headers=auth).json()
    path = f"/credentials/{created['id']}"
    client.get(path, headers=auth)
    client.post(f"{path}/copied", headers=auth)
    client.put(path, json={"title": "GitHub", "password": "outra-senha"}, headers=auth)

    assert actions(client, auth) == [
        ("updated", "GitHub"),
        ("password_copied", "GitHub"),
        ("viewed", "GitHub"),
        ("created", "GitHub"),
        ("login", None),
    ]


def test_history_survives_credential_deletion(client, auth):
    created = client.post("/credentials", json={"title": "Antiga", "password": "segredo123"}, headers=auth).json()

    client.delete(f"/credentials/{created['id']}", headers=auth)

    entries = client.get("/audit", headers=auth).json()
    assert [(e["action"], e["credential_title"], e["credential_id"]) for e in entries[:2]] == [
        ("deleted", "Antiga", None),
        ("created", "Antiga", None),
    ]


def test_failed_login_is_recorded(client):
    client.post("/auth/register", json={"username": "lucas", "password": PASSWORD})
    client.post("/auth/login", json={"username": "lucas", "password": "errada123"})

    auth = login(client, "lucas")

    assert actions(client, auth) == [("login", None), ("login_failed", None)]


def test_users_only_see_their_own_history(client, auth):
    client.post("/credentials", json={"title": "GitHub", "password": "segredo123"}, headers=auth)
    intruder = login(client, "intruso")

    assert actions(client, intruder) == [("login", None)]


def test_limit(client, auth):
    for i in range(3):
        client.post("/credentials", json={"title": f"c{i}", "password": "segredo123"}, headers=auth)

    assert len(client.get("/audit", params={"limit": 2}, headers=auth).json()) == 2
    assert client.get("/audit", params={"limit": 0}, headers=auth).status_code == 422

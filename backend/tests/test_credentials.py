import uuid

import pytest

from app.models.credential import Credential
from tests.conftest import login

SECRET = {
    "title": "E-mail pessoal",
    "username": "lucas@example.com",
    "password": "segredo-super-secreto",
    "url": "https://mail.example.com",
    "notes": "conta principal",
}


def create(client, auth, **changes):
    response = client.post("/credentials", json={**SECRET, **changes}, headers=auth)
    assert response.status_code == 201, response.text
    return response.json()


def test_create_and_read_credential(client, auth):
    created = create(client, auth)

    detail = client.get(f"/credentials/{created['id']}", headers=auth)

    assert detail.status_code == 200
    data = detail.json()
    for field, value in SECRET.items():
        assert data[field] == value


def test_sensitive_fields_are_encrypted_in_the_database(client, auth, db_session):
    created = create(client, auth)

    row = db_session.get(Credential, uuid.UUID(created["id"]))

    stored = row.encrypted_data + row.nonce
    for field in ("username", "password", "url", "notes"):
        assert SECRET[field].encode() not in stored


def test_list_shows_only_titles(client, auth):
    create(client, auth)

    items = client.get("/credentials", headers=auth).json()

    assert len(items) == 1
    assert items[0]["title"] == SECRET["title"]
    assert "password" not in items[0]
    assert "username" not in items[0]


def test_search_and_filter(client, auth):
    category = client.post("/categories", json={"name": "Bancos"}, headers=auth).json()
    create(client, auth, title="Banco do Brasil", category_id=category["id"])
    create(client, auth, title="GitHub")
    create(client, auth, title="100% seguro")

    def titles(**params):
        return [c["title"] for c in client.get("/credentials", params=params, headers=auth).json()]

    assert titles(q="git") == ["GitHub"]
    assert titles(q="%") == ["100% seguro"]
    assert titles(category_id=category["id"]) == ["Banco do Brasil"]


def test_update_credential(client, auth):
    created = create(client, auth)

    updated = client.put(
        f"/credentials/{created['id']}", json={**SECRET, "title": "Novo título", "password": "nova-senha-123"}, headers=auth
    )

    assert updated.status_code == 200
    assert updated.json()["title"] == "Novo título"
    assert client.get(f"/credentials/{created['id']}", headers=auth).json()["password"] == "nova-senha-123"


def test_delete_credential(client, auth):
    created = create(client, auth)

    assert client.delete(f"/credentials/{created['id']}", headers=auth).status_code == 204
    assert client.get(f"/credentials/{created['id']}", headers=auth).status_code == 404


def test_unknown_or_foreign_category_is_rejected(client, auth):
    intruder = login(client, "intruso")
    foreign = client.post("/categories", json={"name": "Dele"}, headers=intruder).json()

    for category_id in (str(uuid.uuid4()), foreign["id"]):
        response = client.post("/credentials", json={**SECRET, "category_id": category_id}, headers=auth)
        assert response.status_code == 422


def test_users_cannot_reach_each_others_credentials(client, auth):
    created = create(client, auth)
    intruder = login(client, "intruso")
    path = f"/credentials/{created['id']}"

    assert client.get("/credentials", headers=intruder).json() == []
    assert client.get(path, headers=intruder).status_code == 404
    assert client.put(path, json=SECRET, headers=intruder).status_code == 404
    assert client.delete(path, headers=intruder).status_code == 404
    assert client.post(f"{path}/copied", headers=intruder).status_code == 404
    assert client.get(path, headers=auth).status_code == 200


def test_credential_is_readable_again_after_a_new_login(client, auth):
    created = create(client, auth)
    client.post("/auth/logout", headers=auth)

    again = login(client, "lucas")

    assert client.get(f"/credentials/{created['id']}", headers=again).json()["password"] == SECRET["password"]


@pytest.mark.parametrize("missing", ["title", "password"])
def test_required_fields(client, auth, missing):
    payload = {k: v for k, v in SECRET.items() if k != missing}
    assert client.post("/credentials", json=payload, headers=auth).status_code == 422


def test_credentials_require_login(client):
    assert client.get("/credentials").status_code == 401
    assert client.post("/credentials", json=SECRET).status_code == 401


def test_credential_responses_are_not_cached(client, auth):
    created = create(client, auth)
    assert client.get(f"/credentials/{created['id']}", headers=auth).headers["cache-control"] == "no-store"

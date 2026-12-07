from tests.conftest import login


def test_category_crud(client, auth):
    created = client.post("/categories", json={"name": "  Trabalho  "}, headers=auth)
    assert created.status_code == 201
    category = created.json()
    assert category["name"] == "Trabalho"

    renamed = client.put(f"/categories/{category['id']}", json={"name": "Faculdade"}, headers=auth)
    assert renamed.json()["name"] == "Faculdade"

    assert [c["name"] for c in client.get("/categories", headers=auth).json()] == ["Faculdade"]

    assert client.delete(f"/categories/{category['id']}", headers=auth).status_code == 204
    assert client.get("/categories", headers=auth).json() == []


def test_duplicate_category_name_is_rejected(client, auth):
    client.post("/categories", json={"name": "Bancos"}, headers=auth)
    other = client.post("/categories", json={"name": "Outros"}, headers=auth).json()

    assert client.post("/categories", json={"name": "Bancos"}, headers=auth).status_code == 409
    assert client.put(f"/categories/{other['id']}", json={"name": "Bancos"}, headers=auth).status_code == 409


def test_empty_category_name_is_rejected(client, auth):
    assert client.post("/categories", json={"name": "   "}, headers=auth).status_code == 422


def test_users_do_not_see_each_others_categories(client, auth):
    category = client.post("/categories", json={"name": "Bancos"}, headers=auth).json()
    intruder = login(client, "intruso")

    assert client.get("/categories", headers=intruder).json() == []
    assert client.put(f"/categories/{category['id']}", json={"name": "x"}, headers=intruder).status_code == 404
    assert client.delete(f"/categories/{category['id']}", headers=intruder).status_code == 404
    # Mesmo nome para outro usuário é permitido.
    assert client.post("/categories", json={"name": "Bancos"}, headers=intruder).status_code == 201


def test_deleting_a_category_keeps_its_credentials(client, auth):
    category = client.post("/categories", json={"name": "Bancos"}, headers=auth).json()
    credential = client.post(
        "/credentials",
        json={"title": "Banco", "password": "segredo123", "category_id": category["id"]},
        headers=auth,
    ).json()

    client.delete(f"/categories/{category['id']}", headers=auth)

    remaining = client.get(f"/credentials/{credential['id']}", headers=auth)
    assert remaining.status_code == 200
    assert remaining.json()["category_id"] is None


def test_categories_require_login(client):
    assert client.get("/categories").status_code == 401

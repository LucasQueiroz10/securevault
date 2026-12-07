import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.sessions import login_throttle, session_store
from app.main import app

PASSWORD = "senha-mestra-123"


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    yield session
    session.close()


@pytest.fixture()
def client(db_session):
    from fastapi.testclient import TestClient

    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


# Sessões e bloqueios ficam na memória do processo: cada teste começa do zero.
@pytest.fixture(autouse=True)
def reset_in_memory_state():
    session_store.clear()
    login_throttle.clear()
    yield
    session_store.clear()
    login_throttle.clear()


def login(client, username: str, password: str = PASSWORD) -> dict:
    """Cadastra (se preciso) e faz login; devolve o cabeçalho de autorização."""
    client.post("/auth/register", json={"username": username, "password": password})
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def auth(client):
    return login(client, "lucas")

"""Sessões de login e bloqueio por tentativas, guardados na memória do processo.

A sessão guarda a chave do cofre, derivada da senha no login. Por isso ela fica
só na memória, nunca no banco nem no token: o token é um valor aleatório que
apenas aponta para a sessão. Reiniciar a API encerra todas as sessões, e um
deploy pede um novo login.

Funciona com um único processo da API (o padrão do Uvicorn). Com várias
réplicas, as sessões precisariam de um armazenamento compartilhado.
"""

import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable

from app.core.config import settings


@dataclass
class Session:
    user_id: uuid.UUID
    username: str
    key: bytes
    expires_at: float


class SessionStore:
    def __init__(self, ttl_seconds: int, clock: Callable[[], float] = time.monotonic):
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, user_id: uuid.UUID, username: str, key: bytes) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._purge_expired()
            self._sessions[token] = Session(user_id, username, key, self._clock() + self.ttl_seconds)
        return token

    def get(self, token: str) -> Session | None:
        with self._lock:
            session = self._sessions.get(token)
            if session is None:
                return None
            if session.expires_at <= self._clock():
                del self._sessions[token]
                return None
            return session

    def revoke(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(token, None)

    def active_count(self) -> int:
        with self._lock:
            self._purge_expired()
            return len(self._sessions)

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()

    def _purge_expired(self) -> None:
        now = self._clock()
        for token in [t for t, s in self._sessions.items() if s.expires_at <= now]:
            del self._sessions[token]


class LoginThrottle:
    """Bloqueia um nome de usuário depois de várias senhas erradas seguidas."""

    def __init__(self, max_attempts: int, lockout_seconds: int, clock: Callable[[], float] = time.monotonic):
        self.max_attempts = max_attempts
        self.lockout_seconds = lockout_seconds
        self._clock = clock
        self._failures: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def seconds_locked(self, username: str) -> int:
        with self._lock:
            count, last = self._failures.get(username.lower(), (0, 0.0))
            if count < self.max_attempts:
                return 0
            remaining = last + self.lockout_seconds - self._clock()
            if remaining <= 0:
                del self._failures[username.lower()]
                return 0
            return int(remaining) + 1

    def register_failure(self, username: str) -> None:
        with self._lock:
            count, _ = self._failures.get(username.lower(), (0, 0.0))
            self._failures[username.lower()] = (count + 1, self._clock())

    def reset(self, username: str) -> None:
        with self._lock:
            self._failures.pop(username.lower(), None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()


# Instâncias usadas pela API, uma por processo.
session_store = SessionStore(ttl_seconds=settings.session_ttl_minutes * 60)
login_throttle = LoginThrottle(settings.login_max_attempts, settings.login_lockout_seconds)

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session as DbSession

from app.core.database import get_db
from app.core.sessions import Session, session_store
from app.services.vault_service import VaultService

_bearer = HTTPBearer(auto_error=False, description="Token recebido em POST /auth/login")


def get_token(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if credentials is None:
        raise _unauthorized()
    return credentials.credentials


def get_session(token: str = Depends(get_token)) -> Session:
    session = session_store.get(token)
    if session is None:
        raise _unauthorized()
    return session


def get_vault(session: Session = Depends(get_session), db: DbSession = Depends(get_db)) -> VaultService:
    return VaultService(db, session)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

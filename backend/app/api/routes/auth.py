import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session as DbSession

from app.api.deps import get_session, get_token
from app.core.database import get_db
from app.core.observability import LOGINS
from app.core.sessions import Session, login_throttle, session_store
from app.schemas.auth import LoginRequest, MeResponse, TokenResponse
from app.schemas.user import UserCreate, UserResponse
from app.services.auth_service import AuthService, InvalidCredentialsError, LoginLockedError
from app.services.user_service import UserService, UsernameAlreadyExistsError

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("securevault.auth")


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: DbSession = Depends(get_db)):
    service = UserService(db)
    try:
        return service.register(payload.username, payload.password)
    except UsernameAlreadyExistsError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession = Depends(get_db)):
    service = AuthService(db, session_store, login_throttle)
    try:
        token = service.login(payload.username, payload.password)
    except LoginLockedError as error:
        LOGINS.labels("locked").inc()
        logger.warning("login locked", extra={"username": payload.username, "retry_after": error.retry_after})
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts",
            headers={"Retry-After": str(error.retry_after)},
        )
    except InvalidCredentialsError:
        LOGINS.labels("failure").inc()
        # O nome de usuário entra no log para identificar ataques a uma conta;
        # a senha nunca.
        logger.warning("login failed", extra={"username": payload.username})
        # A mesma resposta para usuário inexistente e senha errada.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    LOGINS.labels("success").inc()
    logger.info("login succeeded", extra={"username": payload.username})
    return TokenResponse(
        access_token=token,
        expires_in=session_store.ttl_seconds,
        username=payload.username,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: str = Depends(get_token)):
    # Apaga a sessão e, com ela, a chave do cofre que estava na memória.
    session_store.revoke(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeResponse)
def me(session: Session = Depends(get_session)):
    return MeResponse(username=session.username)

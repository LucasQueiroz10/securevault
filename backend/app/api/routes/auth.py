from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session as DbSession

from app.api.deps import get_session, get_token
from app.core.database import get_db
from app.core.sessions import Session, login_throttle, session_store
from app.schemas.auth import LoginRequest, MeResponse, TokenResponse
from app.schemas.user import UserCreate, UserResponse
from app.services.auth_service import AuthService, InvalidCredentialsError, LoginLockedError
from app.services.user_service import UserService, UsernameAlreadyExistsError

router = APIRouter(prefix="/auth", tags=["auth"])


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
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts",
            headers={"Retry-After": str(error.retry_after)},
        )
    except InvalidCredentialsError:
        # A mesma resposta para usuário inexistente e senha errada.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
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

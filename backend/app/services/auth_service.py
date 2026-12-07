from sqlalchemy.orm import Session

from app.core.security import burn_password_check, derive_key, verify_password
from app.core.sessions import LoginThrottle, SessionStore
from app.models.audit_log import AuditAction
from app.repositories.audit_repository import AuditRepository
from app.repositories.user_repository import UserRepository


class InvalidCredentialsError(Exception):
    pass


class LoginLockedError(Exception):
    def __init__(self, retry_after: int):
        super().__init__(f"Login locked for {retry_after} seconds")
        self.retry_after = retry_after


class AuthService:
    def __init__(self, db: Session, sessions: SessionStore, throttle: LoginThrottle):
        self.db = db
        self.users = UserRepository(db)
        self.audit = AuditRepository(db)
        self.sessions = sessions
        self.throttle = throttle

    def login(self, username: str, password: str) -> str:
        retry_after = self.throttle.seconds_locked(username)
        if retry_after:
            raise LoginLockedError(retry_after)

        user = self.users.get_by_username(username)
        if user is None:
            # Mesmo custo de um login real, para não revelar se o usuário existe.
            burn_password_check(password)
            self.throttle.register_failure(username)
            raise InvalidCredentialsError()

        if not verify_password(password, user.password_hash):
            self.throttle.register_failure(username)
            self.audit.record(user.id, AuditAction.LOGIN_FAILED)
            self.db.commit()
            raise InvalidCredentialsError()

        self.throttle.reset(username)
        key = derive_key(password, user.encryption_salt)
        self.audit.record(user.id, AuditAction.LOGIN)
        self.db.commit()
        return self.sessions.create(user.id, user.username, key)

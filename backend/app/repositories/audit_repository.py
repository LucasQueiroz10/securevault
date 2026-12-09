import uuid

from sqlalchemy.orm import Session

from app.core.observability import AUDIT_EVENTS
from app.models.audit_log import AuditAction, AuditLog


class AuditRepository:
    def __init__(self, db: Session):
        self.db = db

    def record(
        self,
        user_id: uuid.UUID,
        action: AuditAction,
        credential_id: uuid.UUID | None = None,
        credential_title: str | None = None,
    ) -> None:
        self.db.add(AuditLog(user_id=user_id, action=action, credential_id=credential_id, credential_title=credential_title))
        AUDIT_EVENTS.labels(action.value).inc()

    def list(self, user_id: uuid.UUID, limit: int) -> list[AuditLog]:
        return (
            self.db.query(AuditLog)
            .filter(AuditLog.user_id == user_id)
            .order_by(AuditLog.timestamp.desc())
            .limit(limit)
            .all()
        )

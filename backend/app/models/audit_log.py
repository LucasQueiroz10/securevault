import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.core.database import Base


class AuditAction(str, enum.Enum):
    CREATED = "created"
    VIEWED = "viewed"
    UPDATED = "updated"
    DELETED = "deleted"
    # O Bandit confunde este nome de ação com uma senha escrita no código (B105).
    PASSWORD_COPIED = "password_copied"  # nosec B105
    LOGIN = "login"
    LOGIN_FAILED = "login_failed"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    # Fica vazio quando a credencial é excluída: o histórico continua, e o
    # título guardado abaixo mostra de qual credencial se tratava.
    credential_id = Column(UUID(as_uuid=True), ForeignKey("credentials.id", ondelete="SET NULL"), nullable=True)
    credential_title = Column(String, nullable=True)
    action = Column(Enum(AuditAction), nullable=False)
    # O valor do Python tem microssegundos, o que mantém a ordem das ações
    # mesmo quando várias acontecem no mesmo segundo.
    timestamp = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        index=True,
    )

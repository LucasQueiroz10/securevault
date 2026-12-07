import uuid

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.credential import Credential


class CredentialRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(self, user_id: uuid.UUID, category_id: uuid.UUID | None = None, search: str | None = None) -> list[Credential]:
        query = self.db.query(Credential).filter(Credential.user_id == user_id)
        if category_id is not None:
            query = query.filter(Credential.category_id == category_id)
        if search:
            # O título é o único campo em texto puro, então é o único pesquisável.
            # % e _ são curingas do LIKE: escapados, valem como texto comum.
            escaped = search.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            query = query.filter(Credential.title.ilike(f"%{escaped}%", escape="!"))
        return query.order_by(Credential.title).all()

    def get(self, user_id: uuid.UUID, credential_id: uuid.UUID) -> Credential | None:
        # Filtrar pelo dono faz a credencial de outro usuário parecer inexistente.
        return self.db.query(Credential).filter(Credential.user_id == user_id, Credential.id == credential_id).first()

    def add(self, credential: Credential) -> None:
        self.db.add(credential)

    def delete(self, credential: Credential) -> None:
        self.db.query(AuditLog).filter(AuditLog.credential_id == credential.id).update(
            {AuditLog.credential_id: None}, synchronize_session=False
        )
        self.db.delete(credential)

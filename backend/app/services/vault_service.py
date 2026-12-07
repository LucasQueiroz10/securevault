import uuid

from sqlalchemy.orm import Session as DbSession

from app.core.security import decrypt, encrypt
from app.core.sessions import Session
from app.models.audit_log import AuditAction, AuditLog
from app.models.category import Category
from app.models.credential import Credential
from app.repositories.audit_repository import AuditRepository
from app.repositories.category_repository import CategoryRepository
from app.repositories.credential_repository import CredentialRepository
from app.schemas.credential import CredentialDetail, CredentialInput, CredentialSecret


class NotFoundError(Exception):
    pass


class CategoryNameTakenError(Exception):
    pass


class UnknownCategoryError(Exception):
    pass


def _associated_data(user_id: uuid.UUID, credential_id: uuid.UUID) -> bytes:
    return f"{user_id}:{credential_id}".encode()


class VaultService:
    """Operações do cofre de um usuário logado.

    Toda consulta é filtrada pelo dono da sessão. A chave vem da sessão, então
    só quem fez login com a senha certa consegue abrir as credenciais.
    """

    def __init__(self, db: DbSession, session: Session):
        self.db = db
        self.user_id = session.user_id
        self.key = session.key
        self.categories = CategoryRepository(db)
        self.credentials = CredentialRepository(db)
        self.audit = AuditRepository(db)

    # --- Categorias ---------------------------------------------------------

    def list_categories(self) -> list[Category]:
        return self.categories.list(self.user_id)

    def create_category(self, name: str) -> Category:
        if self.categories.get_by_name(self.user_id, name):
            raise CategoryNameTakenError(name)
        category = Category(id=uuid.uuid4(), user_id=self.user_id, name=name)
        self.categories.add(category)
        self.db.commit()
        return category

    def rename_category(self, category_id: uuid.UUID, name: str) -> Category:
        category = self._category_or_404(category_id)
        existing = self.categories.get_by_name(self.user_id, name)
        if existing and existing.id != category.id:
            raise CategoryNameTakenError(name)
        category.name = name
        self.db.commit()
        return category

    def delete_category(self, category_id: uuid.UUID) -> None:
        self.categories.delete(self._category_or_404(category_id))
        self.db.commit()

    # --- Credenciais --------------------------------------------------------

    def list_credentials(self, category_id: uuid.UUID | None = None, search: str | None = None) -> list[Credential]:
        return self.credentials.list(self.user_id, category_id, search)

    def create_credential(self, data: CredentialInput) -> CredentialDetail:
        self._check_category(data.category_id)
        credential = Credential(id=uuid.uuid4(), user_id=self.user_id)
        self._apply(credential, data)
        self.credentials.add(credential)
        self.db.flush()
        self.audit.record(self.user_id, AuditAction.CREATED, credential.id, credential.title)
        self.db.commit()
        return self._detail(credential)

    def view_credential(self, credential_id: uuid.UUID) -> CredentialDetail:
        credential = self._credential_or_404(credential_id)
        detail = self._detail(credential)
        self.audit.record(self.user_id, AuditAction.VIEWED, credential.id, credential.title)
        self.db.commit()
        return detail

    def update_credential(self, credential_id: uuid.UUID, data: CredentialInput) -> CredentialDetail:
        credential = self._credential_or_404(credential_id)
        self._check_category(data.category_id)
        self._apply(credential, data)
        self.audit.record(self.user_id, AuditAction.UPDATED, credential.id, credential.title)
        self.db.commit()
        self.db.refresh(credential)
        return self._detail(credential)

    def delete_credential(self, credential_id: uuid.UUID) -> None:
        credential = self._credential_or_404(credential_id)
        title = credential.title
        self.credentials.delete(credential)
        self.audit.record(self.user_id, AuditAction.DELETED, None, title)
        self.db.commit()

    def record_password_copied(self, credential_id: uuid.UUID) -> None:
        credential = self._credential_or_404(credential_id)
        self.audit.record(self.user_id, AuditAction.PASSWORD_COPIED, credential.id, credential.title)
        self.db.commit()

    # --- Auditoria ----------------------------------------------------------

    def list_audit(self, limit: int) -> list[AuditLog]:
        return self.audit.list(self.user_id, limit)

    # --- Auxiliares ---------------------------------------------------------

    def _apply(self, credential: Credential, data: CredentialInput) -> None:
        secret = CredentialSecret(username=data.username, password=data.password, url=data.url, notes=data.notes)
        # Um nonce novo a cada gravação: repetir nonce com a mesma chave quebra o AES-GCM.
        credential.nonce, credential.encrypted_data = encrypt(
            self.key, secret.model_dump(), _associated_data(self.user_id, credential.id)
        )
        credential.title = data.title
        credential.category_id = data.category_id

    def _detail(self, credential: Credential) -> CredentialDetail:
        secret = decrypt(
            self.key, credential.nonce, credential.encrypted_data, _associated_data(self.user_id, credential.id)
        )
        return CredentialDetail(
            id=credential.id,
            title=credential.title,
            category_id=credential.category_id,
            created_at=credential.created_at,
            updated_at=credential.updated_at,
            **secret,
        )

    def _check_category(self, category_id: uuid.UUID | None) -> None:
        if category_id is not None and self.categories.get(self.user_id, category_id) is None:
            raise UnknownCategoryError(str(category_id))

    def _category_or_404(self, category_id: uuid.UUID) -> Category:
        category = self.categories.get(self.user_id, category_id)
        if category is None:
            raise NotFoundError()
        return category

    def _credential_or_404(self, credential_id: uuid.UUID) -> Credential:
        credential = self.credentials.get(self.user_id, credential_id)
        if credential is None:
            raise NotFoundError()
        return credential

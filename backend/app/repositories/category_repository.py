import uuid

from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.credential import Credential


class CategoryRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(self, user_id: uuid.UUID) -> list[Category]:
        return self.db.query(Category).filter(Category.user_id == user_id).order_by(Category.name).all()

    def get(self, user_id: uuid.UUID, category_id: uuid.UUID) -> Category | None:
        return self.db.query(Category).filter(Category.user_id == user_id, Category.id == category_id).first()

    def get_by_name(self, user_id: uuid.UUID, name: str) -> Category | None:
        return self.db.query(Category).filter(Category.user_id == user_id, Category.name == name).first()

    def add(self, category: Category) -> None:
        self.db.add(category)

    def delete(self, category: Category) -> None:
        # O banco faz o mesmo (ON DELETE SET NULL), mas o SQLite usado nos testes
        # não aplica chaves estrangeiras por padrão.
        self.db.query(Credential).filter(Credential.category_id == category.id).update(
            {Credential.category_id: None}, synchronize_session=False
        )
        self.db.delete(category)

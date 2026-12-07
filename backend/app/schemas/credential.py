import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class CredentialSecret(BaseModel):
    """Campos que são cifrados antes de ir para o banco."""

    username: str = Field(default="", max_length=200)
    password: str = Field(min_length=1, max_length=1000)
    url: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=2000)


class CredentialInput(CredentialSecret):
    title: Title
    category_id: uuid.UUID | None = None


class CredentialSummary(BaseModel):
    """O que aparece na listagem: nada de dados cifrados."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    category_id: uuid.UUID | None
    created_at: datetime | None
    updated_at: datetime | None


class CredentialDetail(CredentialSummary, CredentialSecret):
    pass

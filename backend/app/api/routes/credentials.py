import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.deps import get_vault
from app.core.security import DecryptionError
from app.schemas.credential import CredentialDetail, CredentialInput, CredentialSummary
from app.services.vault_service import NotFoundError, UnknownCategoryError, VaultService

router = APIRouter(prefix="/credentials", tags=["credentials"])

NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found")
UNKNOWN_CATEGORY = HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unknown category")


@router.get("", response_model=list[CredentialSummary])
def list_credentials(
    category_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=100, description="Busca no título"),
    vault: VaultService = Depends(get_vault),
):
    return vault.list_credentials(category_id, q)


@router.post("", response_model=CredentialDetail, status_code=status.HTTP_201_CREATED)
def create_credential(payload: CredentialInput, vault: VaultService = Depends(get_vault)):
    try:
        return vault.create_credential(payload)
    except UnknownCategoryError:
        raise UNKNOWN_CATEGORY


@router.get("/{credential_id}", response_model=CredentialDetail)
def get_credential(credential_id: uuid.UUID, vault: VaultService = Depends(get_vault)):
    try:
        return vault.view_credential(credential_id)
    except NotFoundError:
        raise NOT_FOUND
    except DecryptionError:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Credential could not be decrypted")


@router.put("/{credential_id}", response_model=CredentialDetail)
def update_credential(credential_id: uuid.UUID, payload: CredentialInput, vault: VaultService = Depends(get_vault)):
    try:
        return vault.update_credential(credential_id, payload)
    except NotFoundError:
        raise NOT_FOUND
    except UnknownCategoryError:
        raise UNKNOWN_CATEGORY


@router.delete("/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_credential(credential_id: uuid.UUID, vault: VaultService = Depends(get_vault)):
    try:
        vault.delete_credential(credential_id)
    except NotFoundError:
        raise NOT_FOUND
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# A cópia acontece no navegador; esta rota só registra o evento na auditoria.
@router.post("/{credential_id}/copied", status_code=status.HTTP_204_NO_CONTENT)
def record_password_copied(credential_id: uuid.UUID, vault: VaultService = Depends(get_vault)):
    try:
        vault.record_password_copied(credential_id)
    except NotFoundError:
        raise NOT_FOUND
    return Response(status_code=status.HTTP_204_NO_CONTENT)

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.deps import get_vault
from app.schemas.category import CategoryInput, CategoryResponse
from app.services.vault_service import CategoryNameTakenError, NotFoundError, VaultService

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryResponse])
def list_categories(vault: VaultService = Depends(get_vault)):
    return vault.list_categories()


@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryInput, vault: VaultService = Depends(get_vault)):
    try:
        return vault.create_category(payload.name)
    except CategoryNameTakenError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category already exists")


@router.put("/{category_id}", response_model=CategoryResponse)
def rename_category(category_id: uuid.UUID, payload: CategoryInput, vault: VaultService = Depends(get_vault)):
    try:
        return vault.rename_category(category_id, payload.name)
    except NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    except CategoryNameTakenError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category already exists")


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: uuid.UUID, vault: VaultService = Depends(get_vault)):
    try:
        vault.delete_category(category_id)
    except NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)

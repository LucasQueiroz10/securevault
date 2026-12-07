from fastapi import APIRouter, Depends, Query

from app.api.deps import get_vault
from app.schemas.audit import AuditEntry
from app.services.vault_service import VaultService

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=list[AuditEntry])
def list_audit(limit: int = Query(default=50, ge=1, le=200), vault: VaultService = Depends(get_vault)):
    return vault.list_audit(limit)

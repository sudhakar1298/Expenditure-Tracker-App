from fastapi import APIRouter, Depends, HTTPException, status
from app.core.databricks_store import DatabricksStore, get_store
from app.core.device_auth import (
    DEVICE_ID_PATTERN,
    load_device_public_key,
    pairing_code_matches,
    require_paired_device,
)
from app.core.config import settings
from app.schemas.device_auth import DevicePairRequest, DevicePairResponse


router = APIRouter()


@router.get("/pairing-code")
def pairing_code():
    """Expose the Render-managed pairing code for the phone's security screen."""
    code = settings.DEVICE_PAIRING_CODE.strip()
    if not code:
        raise HTTPException(
            status_code=503,
            detail="Pairing code is not configured in Render",
        )
    return {"pairing_code": code}


@router.post(
    "/pair", response_model=DevicePairResponse, status_code=status.HTTP_201_CREATED
)
def pair_device(payload: DevicePairRequest, store: DatabricksStore = Depends(get_store)):
    if not DEVICE_ID_PATTERN.fullmatch(payload.device_id):
        raise HTTPException(status_code=400, detail="Invalid device ID")
    try:
        load_device_public_key(payload.public_key_der)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    if not pairing_code_matches(payload.pairing_code):
        raise HTTPException(status_code=403, detail="Invalid pairing code")
    device = store.pair_device(payload.device_id, payload.public_key_der, payload.label)
    if device is None:
        raise HTTPException(status_code=409, detail="A phone is already paired; revoke it before pairing another")
    return DevicePairResponse(
        paired=True, device_id=device["device_id"], label=device["label"]
    )


@router.get("/status")
def device_status(device_id: str = Depends(require_paired_device)):
    return {"paired": True, "device_id": device_id}

"""``/api/shop``: the logged-in shop's profile."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentShop, DbSession
from app.api.schemas import ShopOut, ShopPatchIn

router = APIRouter(prefix="/api/shop", tags=["shop"])

NON_NULLABLE = ("name", "owner_name", "preferred_language", "default_credit_limit_paise")


@router.patch("")
def update_shop(body: ShopPatchIn, shop: CurrentShop, db: DbSession) -> ShopOut:
    changes = body.model_dump(include=body.model_fields_set)
    for field in NON_NULLABLE:
        if field in changes and changes[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{field} cannot be null"
            )
    for field, value in changes.items():
        setattr(shop, field, value)
    db.commit()
    return ShopOut.of(shop)

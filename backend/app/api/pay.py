"""Public UPI pay page endpoint (feature 09).

This endpoint is public and unauthenticated. The token signature prevents tampering.
"""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import Settings, get_settings
from app.models import Customer, Shop
from app.services.upi_pay import UPIPayLink, verify_pay_link
from app.tenancy import unscoped_session

logger = logging.getLogger("voicekhata.api.pay")

router = APIRouter()


@router.get("/api/pay/{shop_id}/{customer_id}/{amount_paise}/{signature}")
async def get_pay_page(
    shop_id: str,
    customer_id: str,
    amount_paise: int,
    signature: str,
    db: Annotated[Session, Depends(get_db)] = None,
    settings: Annotated[Settings, Depends(get_settings)] = None,
) -> dict:
    """Get UPI pay link details (public endpoint).

    Returns shop name, customer name, amount in ₹, and a upi:// deep link.
    Token verification prevents showing balances for arbitrary amounts.
    """
    if settings is None:
        raise HTTPException(status_code=500, detail="Settings not available")

    link = UPIPayLink(
        shop_id=shop_id,
        customer_id=customer_id,
        amount_paise=amount_paise,
        signature=signature,
    )

    if not verify_pay_link(link, settings.app_secret.get_secret_value()):
        logger.warning(
            "invalid pay link signature: shop=%s customer=%s amount=%s",
            shop_id,
            customer_id,
            amount_paise,
        )
        raise HTTPException(status_code=403, detail="Invalid token")

    try:
        shop_uuid = uuid.UUID(shop_id)
        customer_uuid = uuid.UUID(customer_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="Invalid shop or customer ID") from e

    # Fetch shop and customer (unscoped, since this is public).
    with unscoped_session(db.get_bind().connect) as us:
        shop = us.query(Shop).filter(Shop.id == shop_uuid).first()
        if not shop:
            raise HTTPException(status_code=404, detail="Shop not found")

        customer = us.query(Customer).filter(
            Customer.id == customer_uuid,
            Customer.shop_id == shop_uuid,
        ).first()
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found")

    if not shop.upi_id:
        logger.error("shop %s has no UPI ID configured", shop_id)
        raise HTTPException(status_code=500, detail="Shop UPI not configured")

    # Build the UPI string.
    upi_string = link.upi_string(shop.upi_id)
    amount_rupees = amount_paise / 100

    return {
        "shop_name": shop.name,
        "customer_name": customer.name,
        "amount_rupees": amount_rupees,
        "amount_display": f"₹{amount_rupees:,.0f}",
        "upi_string": upi_string,
    }

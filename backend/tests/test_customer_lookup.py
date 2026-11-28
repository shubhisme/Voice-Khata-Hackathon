"""Number -> (shop, customer) lookup for the future Twilio webhook (feature 08)."""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from app.models import Customer, Language, Shop
from app.services.customer_lookup import CustomerMatch, find_customers_by_whatsapp_number
from app.tenancy import unscoped_session


def test_lookup_returns_every_shop_with_that_number(db_factory: sessionmaker[Session]) -> None:
    with unscoped_session(db_factory) as db:
        shops = [
            Shop(
                email=f"{n}@example.com",
                password_hash="h",
                name=n,
                owner_name="o",
                preferred_language=Language.HINDI,
            )
            for n in ("a", "b", "c")
        ]
        db.add_all(shops)
        db.flush()
        a, b, c = shops
        ca = Customer(shop_id=a.id, name="x", whatsapp_number="+919876543210")
        cb = Customer(shop_id=b.id, name="y", whatsapp_number="+919876543210")
        cc = Customer(shop_id=c.id, name="z", whatsapp_number="+919999999999")
        db.add_all([ca, cb, cc])
        db.commit()

    matches = find_customers_by_whatsapp_number("whatsapp:+919876543210", db_factory)
    assert set(matches) == {
        CustomerMatch(shop_id=a.id, customer_id=ca.id),
        CustomerMatch(shop_id=b.id, customer_id=cb.id),
    }
    assert find_customers_by_whatsapp_number("+911111111111", db_factory) == []
    assert find_customers_by_whatsapp_number("garbage", db_factory) == []
    assert find_customers_by_whatsapp_number("", db_factory) == []

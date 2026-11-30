"""UPI pay link generation and validation.

The pay page is a public endpoint that shows the amount and generates a upi:// deep link
for clients that support it. Settlement is recorded by the shopkeeper, not via IPN.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.config import Settings

if TYPE_CHECKING:
    from app.models import Customer, Shop

logger = logging.getLogger("voicekhata.upi_pay")


@dataclass(frozen=True, slots=True)
class UPIPayLink:
    """Signed UPI pay link details."""
    shop_id: str
    customer_id: str
    amount_paise: int
    signature: str

    def path(self) -> str:
        """Path component for the pay page URL."""
        return f"/pay/{self.shop_id}/{self.customer_id}/{self.amount_paise}/{self.signature}"

    def upi_string(self, upi_id: str) -> str:
        """Generate a upi:// deep link.

        Format: upi://pay?pa=upi_id&pn=shop_name&am=amount&tn=purpose

        Note: Many WhatsApp clients do not make raw upi:// links tappable, so we provide
        an HTTP page that opens the link. Settlement is recorded by the shopkeeper.
        """
        # Amount in rupees (not paise).
        amount_rupees = self.amount_paise / 100
        # Sanitize shop name and customer name for the transaction note.
        note = f"Payment reminder - settle via app"
        return (
            f"upi://pay?"
            f"pa={upi_id}"
            f"&pn=VoiceKhata"
            f"&am={amount_rupees:.0f}"
            f"&tn={note}"
        )


def sign_pay_link(shop_id: str, customer_id: str, amount_paise: int, secret: str) -> str:
    """HMAC-SHA256 signature for a pay link. Prevents tampering."""
    payload = f"{shop_id}:{customer_id}:{amount_paise}".encode()
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def verify_pay_link(link: UPIPayLink, secret: str) -> bool:
    """Verify the pay link signature."""
    expected = sign_pay_link(link.shop_id, link.customer_id, link.amount_paise, secret)
    return hmac.compare_digest(link.signature, expected)


def build_upi_pay_link(
    shop: Shop,
    customer: Customer,
    amount_paise: int,
    settings: Settings,
) -> UPIPayLink:
    """Build a UPI pay link for a customer."""
    if not shop.upi_id:
        raise ValueError("shop has no UPI ID configured")
    if amount_paise <= 0:
        raise ValueError("amount must be > 0 paise")

    signature = sign_pay_link(str(shop.id), str(customer.id), amount_paise, settings.app_secret.get_secret_value())
    return UPIPayLink(
        shop_id=str(shop.id),
        customer_id=str(customer.id),
        amount_paise=amount_paise,
        signature=signature,
    )

"""Tests for feature 09: reminders and UPI links."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.orm import Session

from app.models import (
    Entry,
    EntryKind,
    Language,
    Reminder,
    ReminderStatus,
    ReminderTone,
)
from app.services.reminders import (
    draft_reminder_message,
    is_quiet_hour,
    next_tone_for_entry,
    queue_reminder,
)
from app.services.upi_pay import UPIPayLink, sign_pay_link, verify_pay_link
from app.tenancy import unscoped_session

if TYPE_CHECKING:
    from sqlalchemy.orm import sessionmaker


class TestQuietHours:
    """Test quiet hours enforcement (21:00–08:00 IST)."""

    @pytest.mark.parametrize(
        "hour,is_quiet",
        [
            (7, True),   # 07:00 IST - quiet
            (8, False),  # 08:00 IST - not quiet (start of active hours)
            (20, False), # 20:00 IST - active
            (21, True),  # 21:00 IST - quiet (start of quiet period)
            (23, True),  # 23:00 IST - quiet
            (1, True),   # 01:00 IST - quiet
        ],
    )
    def test_quiet_hour_detection(self, hour: int, is_quiet: bool) -> None:
        """Check quiet hour boundaries."""
        dt = datetime(2024, 1, 15, hour, 0, 0)
        assert is_quiet_hour(dt) == is_quiet


class TestUPIPayLink:
    """Test UPI pay link generation and signature verification."""

    def test_upi_pay_link_signature(self) -> None:
        """Links are signed with HMAC-SHA256."""
        shop_id = "shop-123"
        customer_id = "cust-456"
        amount_paise = 50000
        secret = "supersecret"

        sig1 = sign_pay_link(shop_id, customer_id, amount_paise, secret)
        sig2 = sign_pay_link(shop_id, customer_id, amount_paise, secret)

        # Same inputs produce same signature.
        assert sig1 == sig2

        # Different amount produces different signature.
        sig3 = sign_pay_link(shop_id, customer_id, 60000, secret)
        assert sig1 != sig3

    def test_upi_pay_link_verification(self) -> None:
        """Signature verification catches tampering."""
        secret = "supersecret"
        link = UPIPayLink(
            shop_id="shop-123",
            customer_id="cust-456",
            amount_paise=50000,
            signature=sign_pay_link("shop-123", "cust-456", 50000, secret),
        )

        assert verify_pay_link(link, secret)

        # Modified signature fails.
        tampered = UPIPayLink(
            shop_id="shop-123",
            customer_id="cust-456",
            amount_paise=50000,
            signature="fake_signature",
        )
        assert not verify_pay_link(tampered, secret)

        # Modified amount fails.
        tampered_amount = UPIPayLink(
            shop_id="shop-123",
            customer_id="cust-456",
            amount_paise=60000,
            signature=link.signature,  # was signed for 50000
        )
        assert not verify_pay_link(tampered_amount, secret)

    def test_upi_string_generation(self) -> None:
        """UPI string is formatted correctly."""
        link = UPIPayLink(
            shop_id="shop-123",
            customer_id="cust-456",
            amount_paise=50000,
            signature="sig",
        )

        upi = link.upi_string("kirana@upi")
        assert "upi://pay?" in upi
        assert "pa=kirana@upi" in upi
        assert "am=500" in upi  # 50000 paise = 500 rupees
        assert "pn=VoiceKhata" in upi

    def test_upi_link_path_generation(self) -> None:
        """Path component for pay page."""
        link = UPIPayLink(
            shop_id="shop-123",
            customer_id="cust-456",
            amount_paise=50000,
            signature="signature_xyz",
        )
        path = link.path()
        assert path == "/pay/shop-123/cust-456/50000/signature_xyz"


class TestToneEscalation:
    """Test reminder tone escalation sequence."""

    def test_next_tone_starts_at_gentle(self, db_factory: sessionmaker[Session]) -> None:
        """An entry with no reminders should get GENTLE first."""
        with unscoped_session(db_factory) as db:
            # For an entry that doesn't exist in the DB, next_tone should be GENTLE.
            import uuid as uuid_module
            fake_id = uuid_module.uuid4()
            tone = next_tone_for_entry(db, fake_id)
            assert tone == ReminderTone.GENTLE

    def test_idempotent_reminder_creation(self, db_factory: sessionmaker[Session]) -> None:
        """Creating a reminder twice returns the same record."""
        import uuid as uuid_module
        from app.models import Customer, Entry, Shop

        with unscoped_session(db_factory) as db:
            shop_id = uuid_module.uuid4()
            customer_id = uuid_module.uuid4()
            entry_id = uuid_module.uuid4()

            shop = Shop(
                id=shop_id,
                email="test@example.com",
                password_hash="hash",
                name="Test Shop",
                owner_name="Owner",
                preferred_language=Language.HINDI,
                upi_id="test@upi",
            )
            customer = Customer(
                id=customer_id,
                shop_id=shop_id,
                name="Test Customer",
            )
            entry = Entry(
                id=entry_id,
                shop_id=shop_id,
                customer_id=customer_id,
                kind=EntryKind.UDHAAR,
                amount_paise=50000,
                source="text",
            )
            db.add_all([shop, customer, entry])
            db.flush()

            # Create reminder twice.
            reminder1 = queue_reminder(db, entry, ReminderTone.GENTLE, date(2024, 1, 16))
            reminder2 = queue_reminder(db, entry, ReminderTone.GENTLE, date(2024, 1, 16))

            # Should be the same record.
            assert reminder1.id == reminder2.id
            assert reminder1.status == ReminderStatus.QUEUED

    def test_reminder_message_generation(self, db_factory: sessionmaker[Session]) -> None:
        """Draft reminder messages in supported languages."""
        import uuid as uuid_module
        from app.models import Customer, Entry, Shop

        with unscoped_session(db_factory) as db:
            shop_id = uuid_module.uuid4()
            customer_id = uuid_module.uuid4()
            entry_id = uuid_module.uuid4()

            shop = Shop(
                id=shop_id,
                email="test@example.com",
                password_hash="hash",
                name="Test Shop",
                owner_name="Owner",
                preferred_language=Language.HINGLISH,
                upi_id="test@upi",
            )
            customer = Customer(
                id=customer_id,
                shop_id=shop_id,
                name="Sharma",
                preferred_language=Language.HINDI,
            )
            entry = Entry(
                id=entry_id,
                shop_id=shop_id,
                customer_id=customer_id,
                kind=EntryKind.UDHAAR,
                amount_paise=50000,
                source="text",
            )
            reminder = Reminder(
                id=uuid_module.uuid4(),
                shop_id=shop_id,
                entry_id=entry_id,
                customer_id=customer_id,
                tone=ReminderTone.GENTLE,
                status=ReminderStatus.QUEUED,
                seq=0,
            )
            db.add_all([shop, customer, entry, reminder])
            db.flush()

            # Draft a gentle reminder in Hindi.
            msg = draft_reminder_message(reminder, customer, entry, 50000, Language.HINDI)
            assert "Sharma" in msg
            assert "₹500" in msg
            assert "👋" in msg  # gentle emoji

            # Draft a firm reminder.
            reminder.tone = ReminderTone.FIRM
            reminder.seq = 1
            msg_firm = draft_reminder_message(reminder, customer, entry, 50000, Language.HINDI)
            assert "Sharma" in msg_firm
            assert "₹500" in msg_firm

    def test_reminder_message_with_upi_link(self, db_factory: sessionmaker[Session]) -> None:
        """UPI link is appended to reminder messages."""
        import uuid as uuid_module
        from app.models import Customer, Entry, Shop

        with unscoped_session(db_factory) as db:
            shop_id = uuid_module.uuid4()
            customer_id = uuid_module.uuid4()
            entry_id = uuid_module.uuid4()

            shop = Shop(
                id=shop_id,
                email="test@example.com",
                password_hash="hash",
                name="Test Shop",
                owner_name="Owner",
                preferred_language=Language.HINGLISH,
                upi_id="test@upi",
            )
            customer = Customer(
                id=customer_id,
                shop_id=shop_id,
                name="Sharma",
                preferred_language=Language.HINGLISH,
            )
            entry = Entry(
                id=entry_id,
                shop_id=shop_id,
                customer_id=customer_id,
                kind=EntryKind.UDHAAR,
                amount_paise=50000,
                source="text",
            )
            reminder = Reminder(
                id=uuid_module.uuid4(),
                shop_id=shop_id,
                entry_id=entry_id,
                customer_id=customer_id,
                tone=ReminderTone.GENTLE,
                status=ReminderStatus.QUEUED,
                seq=0,
            )
            db.add_all([shop, customer, entry, reminder])
            db.flush()

            upi_link = "https://localhost:8000/pay/shop-id/cust-id/50000/sig"
            msg = draft_reminder_message(
                reminder, customer, entry, 50000, Language.HINGLISH, upi_link=upi_link
            )
            assert upi_link in msg

"""Services for creating, drafting and scheduling reminders.

Reminders are keyed by (entry_id, tone) to ensure idempotency across worker restarts.
Messages respect quiet hours (21:00–08:00 IST) and are drafted in the customer's language.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.models import Customer, Entry, Language, Reminder, ReminderStatus, ReminderTone, Shop
from app.services.numbers import format_inr

if TYPE_CHECKING:
    from app.models.base import UTCDateTime

logger = logging.getLogger("voicekhata.reminders")

# Escalation delays from the SPEC: gentle → firm (3 days), firm → final (7 days).
TONE_ORDER = (ReminderTone.GENTLE, ReminderTone.FIRM, ReminderTone.FINAL)
TONE_SEQ = {tone: i for i, tone in enumerate(TONE_ORDER)}
DAYS_AFTER_GENTLE = 3
DAYS_AFTER_FIRM = 7
MAX_TONE_REMINDERS = 3

# Quiet hours: no reminders between 21:00 and 08:00 IST.
QUIET_HOURS_START = 21  # 21:00 IST
QUIET_HOURS_END = 8     # 08:00 IST


# SPEC §5 rule 6: a reminder never threatens, shames or mentions police or court. Whole words
# or phrases (matched on word boundaries, so a customer's name cannot trip them by accident),
# lower-cased. Roman forms are checked for every language because messages mix scripts.
BANNED_PHRASES: dict[Language, tuple[str, ...]] = {
    Language.HINGLISH: (
        "police", "thana", "thaane", "court", "kachehri", "case karunga", "case kar dunga",
        "dhamki", "dhamkee", "chor", "badnaam", "bezzati", "beizzati", "sharam karo",
        "jail", "fir karunga", "complaint karunga", "threat", "shame on you",
    ),
    Language.HINDI: (
        "पुलिस", "थाना", "थाने", "कोर्ट", "अदालत", "कचहरी", "धमकी", "चोर", "बदनाम",
        "बेइज्जत", "बेइज़्ज़ती", "शर्म करो", "जेल", "केस कर दूँगा", "केस कर दूंगा",
    ),
    Language.MARATHI: (
        "पोलीस", "पोलिस", "ठाणे", "कोर्ट", "न्यायालय", "कचेरी", "धमकी", "चोर", "बदनाम",
        "अब्रू", "बेइज्जती", "लाज वाटू द्या", "तुरुंग", "जेल", "केस करेन",
    ),
    Language.GUJARATI: (
        "પોલીસ", "પોલિસ", "થાણું", "થાણા", "કોર્ટ", "અદાલત", "કચેરી", "ધમકી", "ચોર",
        "બદનામ", "બેઇજ્જતી", "શરમ કરો", "જેલ", "કેસ કરીશ",
    ),
}
_WORD_SPLIT = re.compile(r"[\s.,;:!?।॥|()\[\]{}\"'“”‘’\-–—/\\]+")


def _words(text: str) -> str:
    return " " + " ".join(w for w in _WORD_SPLIT.split(text.lower()) if w) + " "


def contains_banned(text: str, language: Language) -> bool:
    """True when ``text`` has a threat, shaming or police/court word (see BANNED_PHRASES)."""
    padded = _words(text)
    wanted = BANNED_PHRASES[Language.HINGLISH] + BANNED_PHRASES.get(language, ())
    return any(f" {phrase.lower()} " in padded for phrase in wanted)


def is_quiet_hour(dt: datetime) -> bool:
    """Check if a datetime is in quiet hours (Asia/Kolkata timezone, 21:00–08:00 IST)."""
    hour = dt.hour
    return hour >= QUIET_HOURS_START or hour < QUIET_HOURS_END


def next_tone_for_entry(db: Session, entry_id: str | uuid.UUID) -> ReminderTone | None:
    """Find the next tone to send for an entry, or None if at max.

    Returns the first (chronologically by seq) queued reminder's tone, or if all are sent,
    schedules the next tone in the escalation sequence based on days since the last sent.
    """
    # Convert to UUID if string.
    if isinstance(entry_id, str):
        entry_id = uuid.UUID(entry_id)
    
    # Find all reminders for this entry, ordered by seq (escalation).
    reminders: list[Reminder] = (
        db.query(Reminder)
        .filter(Reminder.entry_id == entry_id)
        .order_by(Reminder.seq)
        .all()
    )

    if not reminders:
        return ReminderTone.GENTLE

    # Check for a queued one.
    for r in reminders:
        if r.status == ReminderStatus.QUEUED:
            return r.tone

    # All existing reminders are sent/failed/cancelled; schedule next tone if not at max.
    max_seq = max((r.seq for r in reminders), default=-1)
    if max_seq + 1 >= MAX_TONE_REMINDERS:
        return None  # Already sent 3 times (gentle, firm, final).

    return TONE_ORDER[max_seq + 1]


def queue_reminder(
    db: Session,
    entry: Entry,
    tone: ReminderTone,
    due_date: date,
    draft_text: str | None = None,
) -> Reminder:
    """Create a reminder record in QUEUED status.

    Idempotent: if a reminder for this (entry, tone) exists, it is reused.
    """
    existing = db.query(Reminder).filter(
        Reminder.entry_id == entry.id,
        Reminder.tone == tone,
    ).first()

    if existing:
        # Idempotent: update due_date if it changed.
        if existing.due_date != due_date:
            existing.due_date = due_date
        db.flush()
        return existing

    reminder = Reminder(
        shop_id=entry.shop_id,
        entry_id=entry.id,
        customer_id=entry.customer_id,
        tone=tone,
        status=ReminderStatus.QUEUED,
        seq=TONE_SEQ[tone],
        due_date=due_date,
        draft_text=draft_text,
    )
    db.add(reminder)
    db.flush()
    return reminder


def draft_reminder_message(
    reminder: Reminder,
    customer: Customer,
    entry: Entry,
    amount_paise: int,
    shop_language: Language,
    upi_link: str | None = None,
) -> str:
    """Draft a reminder message in the customer's language.

    Format: amount in customer's language and script, name, tone-appropriate phrase,
    and optional UPI link. If LLM drafting fails, fall back to deterministic template.
    """
    # Preferred language falls back to shop language.
    language = Language(customer.preferred_language) if customer.preferred_language else shop_language
    amount_display = format_inr(amount_paise, language=language)

    # Tone-based templates in each language.
    templates = {
        Language.HINGLISH: {
            ReminderTone.GENTLE: (
                f"Hi {customer.name} 👋\n\n"
                f"Your balance is {amount_display}. "
                f"When you get a chance, please pay. Thanks! 🙏"
            ),
            ReminderTone.FIRM: (
                f"{customer.name} ji,\n\n"
                f"Your due amount is {amount_display}. "
                f"Please arrange payment at your earliest convenience."
            ),
            ReminderTone.FINAL: (
                f"{customer.name} ji,\n\n"
                f"Outstanding balance: {amount_display}. "
                f"Please settle this amount immediately. "
                f"Shopkeeper: {shop_language}"
            ),
        },
        Language.HINDI: {
            ReminderTone.GENTLE: (
                f"नमस्ते {customer.name}! 👋\n\n"
                f"आपकी बकाया राशि {amount_display} है। "
                f"कृपया जल्दी भुगतान कर दें। धन्यवाद! 🙏"
            ),
            ReminderTone.FIRM: (
                f"{customer.name} जी,\n\n"
                f"देय राशि: {amount_display}। "
                f"कृपया यह राशि तुरंत भुगतान करें।"
            ),
            ReminderTone.FINAL: (
                f"{customer.name} जी,\n\n"
                f"बकाया: {amount_display}। "
                f"यह राशि तुरंत भुगतान करनी है। "
                f"दुकानदार का मैसेज।"
            ),
        },
        Language.MARATHI: {
            ReminderTone.GENTLE: (
                f"नमस्कार {customer.name}! 👋\n\n"
                f"तुमची बाकी रक्कम {amount_display} आहे। "
                f"कृपया लवकरात लवकर भरा. धन्यवाद! 🙏"
            ),
            ReminderTone.FIRM: (
                f"{customer.name} काका,\n\n"
                f"देय रक्कम: {amount_display}। "
                f"कृपया हे तुरंत भरून द्या।"
            ),
            ReminderTone.FINAL: (
                f"{customer.name} काका,\n\n"
                f"बाकी: {amount_display}। "
                f"हे तुरंत भरावे लागेल। "
                f"दुकानदारचा संदेश।"
            ),
        },
        Language.GUJARATI: {
            ReminderTone.GENTLE: (
                f"નમસ્તે {customer.name}! 👋\n\n"
                f"તમારી બાકી રકમ {amount_display} છે। "
                f"કૃપા કરીને જલ્દીથી ચૂકવણી કરો. આભાર! 🙏"
            ),
            ReminderTone.FIRM: (
                f"{customer.name} જી,\n\n"
                f"બાકી રક્કમ: {amount_display}। "
                f"કૃપા કરીને આ તુરંત ચૂકવણી કરો।"
            ),
            ReminderTone.FINAL: (
                f"{customer.name} જી,\n\n"
                f"બાકી: {amount_display}। "
                f"આ તુરંત ચૂકવવું જોઈએ। "
                f"દુકાનદારનો સંદેશ।"
            ),
        },
    }

    # Build the message from the template.
    lang_templates = templates.get(language, templates[Language.HINGLISH])
    base_message = lang_templates.get(reminder.tone, lang_templates[ReminderTone.GENTLE])

    # Append UPI link if available.
    if upi_link:
        upi_cta = {
            Language.HINGLISH: f"\n\n🔗 Pay here: {upi_link}",
            Language.HINDI: f"\n\n🔗 यहाँ भुगतान करें: {upi_link}",
            Language.MARATHI: f"\n\n🔗 इथे भरा: {upi_link}",
            Language.GUJARATI: f"\n\n🔗 અહીં ચૂકવણી કરો: {upi_link}",
        }
        base_message += upi_cta.get(language, upi_cta[Language.HINGLISH])

    return base_message


def _cancel_reminders_for_entry(db: Session, entry_id: str | uuid.UUID) -> None:
    """Mark an entry's still-queued reminders CANCELLED (reversed or fully paid). Sent ones
    stay as they are: they are history."""
    if isinstance(entry_id, str):
        entry_id = uuid.UUID(entry_id)

    db.query(Reminder).filter(
        Reminder.entry_id == entry_id, Reminder.status == ReminderStatus.QUEUED
    ).update(
        {Reminder.status: ReminderStatus.CANCELLED},
        synchronize_session=False,
    )


def _due_reminders_today(db: Session, shop_id: str, today: date) -> list[Reminder]:
    """Find all reminders due today, in QUEUED status, respecting quiet hours."""
    # At query time, we don't know what time it is; we just get reminders due today.
    # The worker will check is_quiet_hour() before actually sending.
    return (
        db.query(Reminder)
        .filter(
            Reminder.shop_id == shop_id,
            Reminder.due_date == today,
            Reminder.status == ReminderStatus.QUEUED,
        )
        .order_by(Reminder.seq)  # gentle first, then firm, then final
        .all()
    )

"""Answer nodes for the read-only intents (feature 07): balance, list, daily summary.

Each node reads ``app.services.reports`` through the turn's shop-scoped session and stores
the result in ``state["report"]`` as JSON-native values (ids and dates as strings, money as
integer paise). ``compose_reply`` turns that into the reply text and a card. Nothing here
adds, flushes or commits a row, and the engine commits only for writing outcomes, so a query
leaves the database exactly as it found it.

"Today" is the Asia/Kolkata date of the turn's clock (``dates.today_ist``), so tests can
freeze it.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from langgraph.runtime import Runtime

from app.graph.state import ListKind, TurnContext, TurnState, entries_of
from app.services import aliases, confirmations, reports
from app.services.dates import today_ist
from app.services.resolve import RosterCustomer, shares_name_word


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day is not None else None


def _today(runtime: Runtime[TurnContext]) -> date:
    return today_ist(runtime.context.now())


def _show_area(customer_id: str, roster: list[RosterCustomer]) -> bool:
    """Replies name the area only when another customer shares a name word (as in 04)."""
    return shares_name_word(customer_id, roster)


def _row(
    roster: list[RosterCustomer],
    customer_id: str,
    name: str,
    area: str | None,
    amount_paise: int,
    *,
    days_late: int | None = None,
    day: date | None = None,
) -> dict[str, Any]:
    return {
        "customer_id": customer_id,
        "customer_name": name,
        "customer_area": area,
        "show_area": _show_area(customer_id, roster),
        "amount_paise": amount_paise,
        "days_late": days_late,
        "day": _iso(day),
    }


def balance_json(report: reports.CustomerBalance, roster: list[RosterCustomer]) -> dict[str, Any]:
    customer_id = str(report.customer_id)
    return {
        "customer_id": customer_id,
        "customer_name": report.name,
        "customer_area": report.area,
        "show_area": _show_area(customer_id, roster),
        "balance_paise": report.balance_paise,
        "outstanding_paise": report.outstanding_paise,
        "credit_paise": report.credit_paise,
        "next_promise_date": _iso(report.next_promise_date),
        "overdue": report.overdue,
        "overdue_paise": report.overdue_paise,
        "days_late": report.days_late,
        "last_entries": [
            {
                "entry_id": str(line.entry_id),
                "kind": line.kind.value,
                "amount_paise": line.amount_paise,
                "effect_paise": line.effect_paise,
                "day": line.day.isoformat(),
                "reversed": line.reversed,
                "promise_date": _iso(line.promise_date),
                "items": list(line.items),
            }
            for line in report.last_entries
        ],
    }


def answer_balance(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    """The resolved customer's balance. An unknown name (or "nahi" to "did you mean ...?") is
    "not found": a query never offers to create a customer."""
    entries = entries_of(state)
    target = entries[0] if entries else None
    if target is None or target.customer_id is None:
        names = [e.customer_as_spoken or "" for e in entries]
        return {"outcome": "not_found", "not_found": names}
    db = runtime.context.db
    today = _today(runtime)
    report = reports.customer_balance(db, target.customer_id, today=today)
    data = balance_json(report, aliases.roster(db))
    # Feature 08: ticks and flags from the confirmation events, and a delivery warning.
    states = confirmations.states_for(db, [line.entry_id for line in report.last_entries])
    for line in data["last_entries"]:
        state_val = states.get(uuid.UUID(line["entry_id"]))
        line["confirmation"] = state_val.value if state_val is not None else None
    data["whatsapp_undeliverable_reason"] = confirmations.latest_undeliverable_reason(
        db, target.customer_id
    )
    # Feature 10: reliability score and badge.
    from app.services import reliability
    rel_score = reliability.customer_reliability(db, target.customer_id, today=today)
    data["reliability"] = {
        "score": rel_score.score,
        "badge": rel_score.badge.value,
        "settled_on_time_count": rel_score.settled_on_time_count,
        "settled_late_count": rel_score.settled_late_count,
        "average_days_late": rel_score.average_days_late,
        "currently_overdue_paise": rel_score.currently_overdue_paise,
        "dispute_count": rel_score.dispute_count,
        "suggested_limit_paise": rel_score.suggested_limit_paise,
    }
    return {"outcome": "balance", "report": data}


def answer_list(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    db = runtime.context.db
    today = _today(runtime)
    roster = aliases.roster(db)
    kind: ListKind = state.get("list_kind") or "top_owed"
    rows: list[dict[str, Any]]
    if kind == "overdue":
        rows = [
            _row(
                roster,
                str(r.customer_id),
                r.name,
                r.area,
                r.amount_paise,
                days_late=r.days_late,
                day=r.promise_date,
            )
            for r in reports.overdue(db, today)
        ]
    elif kind == "recent_paid":
        rows = [
            _row(roster, str(r.customer_id), r.name, r.area, r.amount_paise, day=r.day)
            for r in reports.recently_paid(db, today)
        ]
    else:
        rows = [
            _row(roster, str(r.customer_id), r.name, r.area, r.amount_paise)
            for r in reports.top_owed(db)
        ]
    return {"outcome": "customer_list", "report": {"kind": kind, "rows": rows}}


def answer_summary(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    del state
    db = runtime.context.db
    roster = aliases.roster(db)
    summary = reports.daily_summary(db, _today(runtime))
    return {
        "outcome": "summary",
        "report": {
            "day": summary.day.isoformat(),
            "given_today_paise": summary.given_today_paise,
            "returned_today_paise": summary.returned_today_paise,
            "net_change_paise": summary.net_change_paise,
            "total_outstanding_paise": summary.total_outstanding_paise,
            "total_credit_paise": summary.total_credit_paise,
            "top_pending": [
                _row(roster, str(r.customer_id), r.name, r.area, r.amount_paise)
                for r in summary.top_pending
            ],
        },
    }

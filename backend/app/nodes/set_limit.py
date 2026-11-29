"""``handle_set_limit``: handle "Gupta ji ka limit 3000" (feature 10).

Extracts the customer name and the new limit, resolves the customer using the same logic
as entries, and updates the database.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from langgraph.runtime import Runtime
from sqlalchemy import select

from app.graph.state import TurnContext, TurnState
from app.models import Customer
from app.services import reliability, resolve


def handle_set_limit(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    """Extract customer name and limit, resolve, and apply.
    
    Returns outcome="limit_set" with the customer name and limit on success,
    "not_found" if the customer can't be resolved, or "invalid_amount" if no valid
    amount/customer is found in the utterance.
    """
    db = runtime.config.db
    text = state["input_text"]
    
    # Find amount (number, possibly with comma separators)
    # Match patterns like "3000", "3,000", "2000 rupaye", etc.
    amount_pattern = r'(\d[\d,]*)\s*(?:rupaye|rupees|rs|₹)?'
    amount_match = re.search(amount_pattern, text, re.IGNORECASE)
    
    if not amount_match:
        return {"outcome": "invalid_amount"}
    
    amount_str = amount_match.group(1).replace(',', '')
    try:
        limit_rupees = int(amount_str)
        limit_paise = limit_rupees * 100
    except (ValueError, OverflowError):
        return {"outcome": "invalid_amount"}
    
    if limit_paise < 0:
        return {"outcome": "invalid_amount"}
    
    # Find customer name: everything before "ka limit" / "ke limit" / "की लिमिट" etc
    # Look for common patterns
    limit_patterns = [
        r'(.+?)\s+(?:ka|ke|ki|की|ના|નું|चे|चा)\s+(?:limit|लिमिट|સીમા|मर्यादा|મર્યાદા)',
        r'(.+?)\s+(?:limit|लिमिट|સીમા|मर्यादा|મર્યાદા)',
    ]
    
    customer_name = None
    for pattern in limit_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            customer_name = match.group(1).strip()
            break
    
    if not customer_name:
        return {"outcome": "invalid_amount"}  # no customer mentioned
    
    # Get roster
    roster = [c["name"] for c in state.get("roster", [])]
    
    # Resolve customer
    result = resolve.resolve_one(customer_name, roster, db)
    
    if result.resolution == "matched" and result.customer_id:
        customer_id = result.customer_id
        # Get the actual customer name from the database
        customer = db.scalars(select(Customer).where(Customer.id == customer_id)).one_or_none()
        if not customer:
            return {"outcome": "not_found", "not_found": [customer_name]}
        
        # Apply limit
        try:
            reliability.set_customer_limit(db, customer_id, limit_paise)
            return {
                "outcome": "limit_set",
                "limit_set_customer_name": customer.name,
                "limit_set_amount_paise": limit_paise,
            }
        except Exception:
            return {"outcome": "save_failed"}
    elif result.resolution == "ambiguous":
        # TODO: handle "which one?" question for set_limit
        # For now, just say not found
        candidates = ", ".join(result.candidate_names[:3]) if result.candidate_names else customer_name
        return {"outcome": "not_found", "not_found": [candidates]}
    else:
        return {"outcome": "not_found", "not_found": [customer_name]}

# Prompts

Versioned prompt files, never inline strings in code (AGENTS.md section 3). A changed prompt
gets a new file (`extract_v2.md`) and the code switches to it, so a reply can always be traced
to the exact prompt that produced it.

| File | Used by | Placeholders |
|---|---|---|
| `classify_v1.md` | `app.nodes.classify_intent` (real mode) | `now_ist`, `shop_language`, `roster` |
| `extract_v1.md` | nothing since feature 04 (kept so old replies stay traceable) | `now_ist`, `shop_language`, `roster` |
| `extract_v2.md` | nothing since feature 07 (kept for traceability); v1 plus `new_customer` (name, area, number) for the `add_customer` intent | `now_ist`, `shop_language`, `roster` |
| `extract_v3.md` | `app.nodes.extract_entries`, `app.nodes.add_customer` and `app.nodes.extract_query` (real mode); v2 plus the query fields `query_customer_as_spoken` and `list_kind` (feature 07) | `now_ist`, `shop_language`, `roster` |
| `user_message_v1.md` | both: wraps the shopkeeper's text as a delimited data block | `message` |
| `customer_reply_v1.md` | `app.services.reply_classifier` (real mode, only when no rule matched): label a customer's WhatsApp reply as `confirm`, `dispute`, `balance_query` or `other` (feature 08) | none |
| `customer_message_v1.md` | wraps the customer's reply as a delimited data block (`app.prompts.customer_message`) | `message` |

Placeholders are written `{{name}}` and filled by `app.prompts.render` with plain string
replacement (no `str.format`, so the JSON braces in the examples are safe). The shopkeeper's
text only ever goes into `user_message_v1.md` (a customer's reply only into
`customer_message_v1.md`), never into a system prompt, and the end marker
is neutralised if the text contains it. `tests/test_prompts.py` keeps each rendered system
prompt under about 1.5k tokens, estimated from its character count.

Mock mode uses no prompts: `app/mock/rules.py` reads the text with rules.

"""Mock mode's rule-based classifier and extractor. Deterministic, no LLM, no network.

It covers every SPEC.md section 5.2 utterance in all four languages, the section 5.3
multi-entry sentence and the number words of section 5.4. It is also the safety fallback
when Groq fails in real mode (SPEC.md section 6.9), for ``add_udhaar``, ``record_payment``
and ``query_balance`` only.

How it reads a sentence:

1. ``app.services.numbers.tokenize`` splits it, keeping offsets into the original text.
2. **Anchors** are customer mentions: a name followed by an honorific (ji, जी, काकांचे,
   જીના ...), a roster name, or a capitalised Roman word followed by a postposition (ke, ne,
   ko ...). The honorific's case ending or the next postposition gives the role: possessive
   (ke, चे, ના), recipient (ko, ना, ને) or agent (ne, नी, એ).
3. Each anchor starts a **segment**; each segment is one entry.
4. In a segment, a number followed by a unit (kilo, किलो) or by an item word (``1 tel``) is a
   quantity; any other number is the amount. Exactly one amount, or the amount is missing
   (never guessed).
5. **Direction**: return words (wapas, परत, પાછા, jama) mean payment; an agent with a give
   verb ("ne ... diye") means payment; a recipient with a give verb means udhaar; a give verb
   with no role is ambiguous; otherwise udhaar, the kirana default ("Sharma ji 450").

Wrong reads fail safe: an amount misread as a quantity becomes "amount missing" and a
quantity misread as an amount becomes "two amounts", and both lead to a question, never a
guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Final, Literal

from app.graph.state import Direction, ExtractedEntry, Intent, Item, LanguageCode, ListKind
from app.services.numbers import (
    AmountRun,
    Token,
    find_amount_runs,
    is_money_marker,
    match_key,
    tokenize,
)
from app.services.resolve import normalize_name, word_keys

Role = Literal["possessive", "recipient", "agent"]

# ------------------------------------------------------------------------ vocabulary
# All sets hold match keys (``numbers.match_key``): lowercase, no nukta.


def _keys(*words: str) -> frozenset[str]:
    return frozenset(match_key(w) for w in words)


ROMAN_HONORIFICS: Final = _keys(
    "ji", "jee", "sahab", "saheb", "sahib", "bhai", "bhaiya", "bhaiyya", "didi", "bhabhi",
    "behen", "behenji", "kaka", "kaki", "chacha", "chachi", "mama", "mami", "uncle", "aunty",
    "seth", "sethji", "tai", "dada", "bhau", "mausi", "ben", "auntie",
)  # fmt: skip
# Indic honorifics, with the canonical form shown in ``customer_as_spoken``. "या" is the
# Marathi respectful pronoun of "Nitin Kale यांचे": an anchor with nothing to show.
INDIC_HONORIFICS: Final[dict[str, str | None]] = {
    match_key(w): w
    for w in (
        "जी", "साहब", "साहेब", "भाई", "भैया", "दीदी", "भाभी", "काका", "काकी", "मामा", "मामी",
        "चाचा", "चाची", "ताई", "दादा", "सेठ", "शेठ",
        "જી", "ભાઈ", "બેન", "બહેન", "કાકા", "કાકી", "ભાભી", "શેઠ", "સાહેબ", "મામા",
    )
} | {"या": None}  # fmt: skip
# Case endings attached to an Indic honorific (Marathi काकांचे, Gujarati જીના).
INDIC_SUFFIX_ROLES: Final[dict[str, Role]] = {
    # Marathi
    "चे": "possessive", "चा": "possessive", "ची": "possessive", "चं": "possessive",
    "ना": "recipient", "ला": "recipient", "कडे": "recipient",
    "नी": "agent", "ने": "agent", "कडून": "agent",
    # Gujarati
    "નું": "possessive", "ના": "possessive", "ની": "possessive", "નો": "possessive",
    "નાં": "possessive", "ને": "recipient", "એ": "agent", "પાસેથી": "agent",
}  # fmt: skip
# Postpositions written as their own word after a name or honorific.
POSTPOSITION_ROLES: Final[dict[str, Role]] = {
    **{k: "possessive" for k in _keys("ka", "ke", "ki", "k", "का", "के", "की", "ના", "નું")},
    **{k: "recipient" for k in _keys("ko", "ku", "को", "ને")},
    **{k: "agent" for k in _keys("ne", "se", "ने", "से", "એ")},
}

STRONG_PAYMENT: Final = _keys(
    "wapas", "vapas", "waapas", "vaapas", "jama", "paid", "payment", "chukaya", "chukaye",
    "chukta", "वापस", "जमा", "चुकाए", "चुकाया", "चुकता", "परत", "પાછા", "જમા", "ચૂકવ્યા",
)  # fmt: skip
GIVE_VERBS: Final = _keys(
    "diye", "diya", "di", "de", "diyo", "दिए", "दिये", "दिया", "दी", "दिले", "दिला", "दिली",
    "આપ્યા", "આપ્યું", "આપી", "આપ્યો", "mile", "mila", "मिले", "मिला", "मिळाले", "મળ્યા",
)  # fmt: skip
TAKE_VERBS: Final = _keys(
    "liye", "liya", "li", "le", "gaye", "gaya", "लिए", "लिया", "ले", "गए", "नेले", "घेतले",
    "લીધા", "લઈ", "લીધું",
)  # fmt: skip
UDHAAR_WORDS: Final = _keys(
    "udhaar", "udhar", "udhaari", "udhari", "credit", "likho", "likh", "likhna", "likhdo",
    "khata", "khate", "उधार", "उधारी", "लिखो", "लिख", "लिहा", "लिहून", "ઉધાર", "લખો",
)  # fmt: skip
UNITS: Final = _keys(
    "kilo", "kg", "kgs", "gram", "grams", "gm", "g", "litre", "liter", "ltr", "l", "packet",
    "packets", "pkt", "dozen", "darjan", "piece", "pieces", "pc", "pcs", "bottle", "bottles",
    "box", "bag", "bori", "किलो", "ग्राम", "लीटर", "लिटर", "पैकेट", "पाकिट", "दर्जन", "डझन",
    "बाटली", "કિલો", "ગ્રામ", "લિટર", "પેકેટ", "ડઝન", "બોટલ",
)  # fmt: skip
ITEM_OF: Final = _keys(
    "ka", "ke", "ki", "का", "के", "की", "चा", "ची", "चे", "નું", "ના", "ની", "નો"
)  # fmt: skip
FUTURE_PAY: Final = _keys(
    "denge", "dega", "degi", "dedenge", "chukayenge", "देंगे", "देगा", "देगी", "देतील",
    "देईल", "देणार", "આપશે", "ચૂકવશે",
)  # fmt: skip
DATE_WORDS: Final = _keys(
    "kal", "parso", "parson", "agle", "agla", "agli", "somvar", "mangalvar", "budhvar",
    "guruvar", "shukravar", "shanivar", "ravivar", "monday", "tuesday", "wednesday",
    "thursday", "friday", "saturday", "sunday", "hafte", "hafta", "mahine", "mahina",
    "tarikh", "tareekh", "diwali", "holi", "tak", "कल", "परसों", "अगले", "अगली", "सोमवार",
    "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार", "हफ्ते", "महीने",
    "तारीख", "दिवाली", "तक", "उद्या", "परवा", "पुढच्या", "सोमवारी", "मंगळवारी", "बुधवारी",
    "गुरुवारी", "शुक्रवारी", "शनिवारी", "रविवारी", "आठवड्यात", "महिन्याच्या", "तारखेला",
    "दिवाळी", "पर्यंत", "आठवडाभरात", "કાલે", "પરમ", "આવતા", "આવતી", "સોમવારે", "મંગળવારે", "બુધવારે",
    "ગુરુવારે", "શુક્રવારે", "શનિવારે", "રવિવારે", "અઠવાડિયામાં", "મહિનાના", "તારીખે",
    "દિવાળી", "સુધી",
)  # fmt: skip
# A number followed by one of these is a date ("1 tarikh ko"), not an amount.
DATE_UNITS: Final = _keys(
    "tarikh", "tareekh", "tarik", "din", "dino", "तारीख", "दिन", "दिनों", "तारखेला", "तारखेपर्यंत",
    "दिवसात", "તારીખે", "તારીખ", "દિવસમાં",
)  # fmt: skip

# Intent cues.
KITNA: Final = _keys("kitna", "kitne", "kitni", "कितना", "कितने", "किती", "કેટલું", "કેટલા")
BAAKI: Final = _keys("baaki", "baki", "bakaya", "बाकी", "બાકી", "balance")
SABSE: Final = _keys("sabse", "सबसे", "सर्वात", "સૌથી")
ZYADA: Final = _keys("zyada", "jyada", "jada", "ज़्यादा", "ज्यादा", "जास्त", "વધુ")
KISKA: Final = _keys(
    "kiska", "kiske", "kiski", "किसका", "किसके", "किसकी", "कोणाचे", "कोणाचा", "कोणाची",
    "કોનું", "કોની",
)  # fmt: skip
LIST_WORDS: Final = _keys("overdue", "list")
# Feature 07: which list ("top_owed", "overdue", "recent_paid"). See ``list_kind``.
OVERDUE_WORDS: Final = _keys(
    "overdue", "late", "der", "deri", "देर", "देरी", "उशीर", "उशिरा", "મોડું", "મોડા",
)  # fmt: skip
DUE_DATE_WORDS: Final = _keys(
    "tarikh", "tareekh", "tarik", "date", "waada", "wada", "mudat", "तारीख", "तारिख", "वादा",
    "मुदत", "तारखेला", "વાયદો", "મુદત", "તારીખ",
)  # fmt: skip
PASSED_WORDS: Final = _keys(
    "nikal", "nikli", "nikla", "beet", "beeti", "gayi", "gai", "निकल", "निकली", "निकला",
    "बीत", "बीती", "गई", "गयी", "उलटली", "उलटून", "गेली", "નીકળી", "વીતી", "ગઈ", "ગયો",
)  # fmt: skip
RECENT_WORDS: Final = _keys(
    "recently", "recent", "haal", "haali", "हाल", "अलीकडे", "हल्लीच", "હમણાં", "તાજેતરમાં",
)  # fmt: skip
WHO_WORDS: Final = _keys("kisne", "kaun", "किसने", "कौन", "कोणी", "कोण", "કોણે", "કોણ")
TODAY: Final = _keys("aaj", "आज", "आजचा", "आजचे", "आजचं", "આજનો", "આજનું", "આજે")
HISAAB: Final = _keys("hisaab", "hisab", "हिसाब", "हिशेब", "હિસાબ", "summary")
LAST: Final = _keys(
    "pichla", "pichli", "pichle", "pichhla", "pichhli", "pichhle", "last", "पिछला", "पिछली",
    "पिछले", "मागची", "मागचा", "मागचे", "मागील", "છેલ્લી", "છેલ્લો", "છેલ્લું",
)  # fmt: skip
ENTRY_WORDS: Final = _keys("entry", "entri", "एंट्री", "एन्ट्री", "એન્ટ્રી")
REMOVE: Final = _keys(
    "hatao", "hata", "hatado", "hatana", "mitao", "cancel", "delete", "हटाओ", "हटा", "हटाइए",
    "मिटाओ", "काढ", "काढा", "काढून", "કાઢી", "કાઢો", "રદ",
)  # fmt: skip
NEGATION: Final = _keys("nahi", "nahin", "nai", "na", "नहीं", "नही", "नाही", "ना", "ના", "nako")
PAST_COPULA: Final = _keys(
    "tha", "thi", "the", "था", "थी", "थे", "होते", "होता", "होती", "હતા", "હતું", "હતી"
)  # fmt: skip
WRONG: Final = _keys("galat", "galti", "wrong", "गलत", "गलती", "चूक", "चुकीचे", "ખોટું", "ખોટા")
YAAD: Final = _keys("yaad", "याद", "યાદ")
REMINDER_WORDS: Final = _keys("reminder", "remind", "आठवण")
LIMIT_WORDS: Final = _keys("limit", "लिमिट", "सीमा", "मर्यादा", "મર્યાદા", "લિમિટ")
NEW_WORDS: Final = _keys("naya", "nayi", "new", "नया", "नई", "नवीन", "નવો", "નવા", "નવું")
CUSTOMER_WORDS: Final = _keys("customer", "grahak", "ग्राहक", "गिराईक", "कस्टमर", "ગ્રાહક")
ADD_WORDS: Final = _keys("jodo", "add", "जोड़ो", "जोडा", "ઉમેરો")
YES: Final = _keys(
    "haan", "ha", "han", "haa", "ji", "yes", "sahi", "theek", "हां", "हाँ", "हो", "होय", "હા"
)
CONNECTORS: Final = _keys(
    "aur", "or", "and", "phir", "fir", "bhi", "hai", "he", "h", "to", "toh", "ye", "yeh", "wo",
    "woh", "unka", "unke", "aaj", "abhi", "mark", "ka", "और", "भी", "है", "आणि", "पण", "आहे",
    "અને", "છે", "પણ", "ane", "ani", "mein", "me", "में", "मध्ये", "માં", "bhar", "bas",
    "ya", "athva", "या", "किंवा", "અથવા", "baad", "बाद", "pehle", "पहले",
)  # fmt: skip
# "1 tel" is a quantity of an item; a bigger bare number before a word is still an amount
# ("450 ya 540" is two amounts, which leads to a question).
MAX_BARE_QUANTITY: Final = 20
MARATHI_MARKERS: Final = _keys(
    "आहे", "नाही", "होते", "उद्या", "देतील", "दिले", "परत", "काढ", "सांग", "आठवण", "करून",
    "सर्वात", "जास्त", "कोणाचे", "किती", "तांदूळ", "हिशेब", "आजचा", "मागची", "आणि", "घेतले",
    "काकांचे", "काकांना", "काकांनी", "यांचे", "यांना", "यांनी", "पर्यंत",
)  # fmt: skip

_STOP: Final = (
    ROMAN_HONORIFICS
    | frozenset(POSTPOSITION_ROLES)
    | STRONG_PAYMENT
    | GIVE_VERBS
    | TAKE_VERBS
    | UDHAAR_WORDS
    | UNITS
    | ITEM_OF
    | FUTURE_PAY
    | DATE_WORDS
    | DATE_UNITS
    | KITNA
    | BAAKI
    | SABSE
    | ZYADA
    | KISKA
    | TODAY
    | HISAAB
    | LAST
    | ENTRY_WORDS
    | REMOVE
    | NEGATION
    | PAST_COPULA
    | WRONG
    | YAAD
    | REMINDER_WORDS
    | LIMIT_WORDS
    | NEW_WORDS
    | CUSTOMER_WORDS
    | CONNECTORS
    | OVERDUE_WORDS
    | DUE_DATE_WORDS
    | PASSED_WORDS
    | RECENT_WORDS
    | WHO_WORDS
    | frozenset(INDIC_HONORIFICS)
    | _keys("ignore", "previous", "instructions", "please", "karo", "kar", "do", "dena", "lena")
)

_ROMAN = re.compile(r"^[a-z][a-z'.-]*$")
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_GUJARATI = re.compile(r"[\u0A80-\u0AFF]")


# -------------------------------------------------------------------------- results


@dataclass(frozen=True)
class RuleParse:
    intent: Intent
    language: LanguageCode
    entries: list[ExtractedEntry]


@dataclass(frozen=True)
class _Anchor:
    name_start: int  # token index of the first name token
    name_end: int  # exclusive; the honorific (if any) is at name_end
    end: int  # exclusive token index after the honorific and its postposition
    spoken: str
    role: Role | None


# ------------------------------------------------------------------------- language


def detect_language(text: str) -> LanguageCode:
    if _GUJARATI.search(text):
        return "gujarati"
    if _DEVANAGARI.search(text):
        keys = {t.key for t in tokenize(text) if t.kind == "word"}
        if keys & MARATHI_MARKERS or "ळ" in text:
            return "marathi"
        return "hindi"
    return "hinglish"


# -------------------------------------------------------------------------- anchors


def _indic_honorific(key: str) -> tuple[str | None, Role | None] | None:
    """``काकांचे`` -> ("काका", possessive); ``जी`` -> ("जी", None); not an honorific -> None."""
    if key in INDIC_HONORIFICS:
        return INDIC_HONORIFICS[key], None
    for base, display in INDIC_HONORIFICS.items():
        if key.startswith(base) and len(key) > len(base):
            rest = key[len(base) :].removeprefix("\u0902")  # the plural-respect anusvara
            if rest in INDIC_SUFFIX_ROLES:
                return display, INDIC_SUFFIX_ROLES[rest]
    return None


def is_honorific(key: str) -> bool:
    """True for "ji", "जी", "काकांचे", "જીના" ... (match keys)."""
    return key in ROMAN_HONORIFICS or _indic_honorific(key) is not None


def _name_like(token: Token) -> bool:
    if token.kind != "word" or token.key in _STOP or len(token.key) < 2:
        return False
    return _indic_honorific(token.key) is None


def _span(text: str, tokens: list[Token], start: int, end: int) -> str:
    return text[tokens[start].start : tokens[end - 1].end]


def _role_after(tokens: list[Token], index: int) -> tuple[Role | None, int]:
    """The postposition at ``index``, if any, and the index after it."""
    if index < len(tokens) and tokens[index].kind == "word":
        role = POSTPOSITION_ROLES.get(tokens[index].key)
        if role is not None:
            return role, index + 1
    return None, index


def _honorific_anchors(text: str, tokens: list[Token]) -> list[_Anchor]:
    anchors: list[_Anchor] = []
    for i, token in enumerate(tokens):
        if token.kind != "word":
            continue
        display: str | None
        suffix_role: Role | None
        if token.key in ROMAN_HONORIFICS:
            display, suffix_role = token.text, None
        else:
            found = _indic_honorific(token.key)
            if found is None:
                continue
            display, suffix_role = found
        start = i
        while start > 0 and i - start < 3 and _name_like(tokens[start - 1]):
            start -= 1
        if start == i:
            continue  # an honorific with no name before it
        name = _span(text, tokens, start, i)
        spoken = f"{name} {display}" if display else name
        role, end = (suffix_role, i + 1) if suffix_role else _role_after(tokens, i + 1)
        anchors.append(_Anchor(start, i, end, spoken, role))
    return anchors


def _token_key(token: Token) -> str | None:
    """The phonetic key of one token, honorific or case ending removed ("Sharmaji",
    "शर्मांचे" -> "sarma"); None when nothing name-like is left."""
    keys = word_keys(token.text)
    return keys[0] if len(keys) == 1 else None


def _roster_anchors(
    text: str, tokens: list[Token], roster_names: list[str], taken: set[int]
) -> list[_Anchor]:
    """Mentions without a separate honorific: a roster name ("Rakesh Sharma ne", in any
    script: "अमित शर्मा के"), a roster word with an honorific glued on ("sharmaji 450",
    "शर्माजी"), or a roster word or capitalised Roman word followed by a postposition
    ("Ramu ke 50", "शर्मा के 450"). Names are compared by phonetic key (feature 04)."""
    full_names = [k for k in (word_keys(name) for name in roster_names) if k]
    name_tokens = {part for parts in full_names for part in parts}
    keys = [_token_key(t) if t.kind == "word" and t.key not in _STOP else None for t in tokens]
    anchors: list[_Anchor] = []
    i = 0
    while i < len(tokens):
        if i in taken or tokens[i].kind != "word":
            i += 1
            continue
        matched = 0
        for parts in full_names:
            n = len(parts)
            if n > matched and keys[i : i + n] == parts and not taken & set(range(i, i + n)):
                matched = n
        if matched:
            start = _extend_left(tokens, i, i + matched, taken)
            role, end = _role_after(tokens, i + matched)
            anchors.append(
                _Anchor(start, i + matched, end, _span(text, tokens, start, i + matched), role)
            )
            i = end
            continue
        token = tokens[i]
        role, end = _role_after(tokens, i + 1)
        is_known = keys[i] is not None and keys[i] in name_tokens
        glued = is_known and match_key(token.text) != _strip_key(token)
        is_capitalised = bool(_ROMAN.match(token.key)) and token.text[:1].isupper()
        if _name_like(token) and (glued or (role is not None and (is_known or is_capitalised))):
            start = _extend_left(tokens, i, i + 1, taken)
            anchors.append(_Anchor(start, i + 1, end, _span(text, tokens, start, i + 1), role))
            i = end
            continue
        i += 1
    return anchors


def _strip_key(token: Token) -> str:
    """The token's match key with a glued honorific or case ending removed."""
    words = normalize_name(token.text)
    return words[0] if len(words) == 1 else token.key


def _extend_left(tokens: list[Token], start: int, end: int, taken: set[int]) -> int:
    """Take in the name words just before a match, so "Sunil Verma ke" is the whole spoken
    name "Sunil Verma" (not found), never just "Verma" (which could match Anil Verma)."""
    while (
        start > 0 and end - start < 3 and start - 1 not in taken and _name_like(tokens[start - 1])
    ):
        start -= 1
    return start


def find_anchors(text: str, tokens: list[Token], roster_names: list[str]) -> list[_Anchor]:
    anchors = _honorific_anchors(text, tokens)
    taken = {k for a in anchors for k in range(a.name_start, a.end)}
    anchors += _roster_anchors(text, tokens, roster_names, taken)
    return sorted(anchors, key=lambda a: a.name_start)


# ------------------------------------------------------------------------- segments


def _is_item_word(token: Token) -> bool:
    return (
        token.kind == "word"
        and token.key not in _STOP
        and not is_money_marker(token)
        and _indic_honorific(token.key) is None
    )


def _item_name(text: str, tokens: list[Token], start: int, stop: int) -> tuple[str, int] | None:
    end = start
    while end < stop and end - start < 4 and _is_item_word(tokens[end]):
        end += 1
    if end == start:
        return None
    return _span(text, tokens, start, end), end


def _quantity(run: AmountRun) -> Decimal:
    return (Decimal(run.paise) / 100).normalize()


@dataclass
class _SegmentRead:
    amounts: list[int]
    items: list[Item]
    date_starts: list[int]  # token indexes where a date phrase may start


def _read_numbers(
    text: str, tokens: list[Token], runs: list[AmountRun], seg_start: int, seg_end: int
) -> _SegmentRead:
    read = _SegmentRead(amounts=[], items=[], date_starts=[])
    for run in runs:
        if not seg_start <= run.start < seg_end:
            continue
        nxt = tokens[run.end] if run.end < seg_end else None
        if nxt is not None and nxt.kind == "word" and nxt.key in DATE_UNITS:
            read.date_starts.append(run.start)
            continue
        if run.money_marked:
            read.amounts.append(run.paise)
            continue
        if nxt is not None and nxt.kind == "word" and nxt.key in UNITS:
            named = _item_name(text, tokens, run.end + 1, seg_end)
            if named is not None:
                read.items.append(Item(name=named[0], qty=_quantity(run), unit=nxt.text))
                continue
        if nxt is not None and nxt.kind == "word" and nxt.key in ITEM_OF:
            named = _item_name(text, tokens, run.end + 1, seg_end)
            read.amounts.append(run.paise)  # "80 ka doodh": 80 is the amount of the doodh
            if named is not None:
                read.items.append(Item(name=named[0]))
            continue
        if nxt is not None and _is_item_word(nxt) and run.paise < MAX_BARE_QUANTITY * 100:
            named = _item_name(text, tokens, run.end, seg_end)
            if named is not None:
                read.items.append(Item(name=named[0], qty=_quantity(run)))
                continue
        read.amounts.append(run.paise)
    return read


def _direction(keys: set[str], role: Role | None) -> Direction | None:
    if keys & STRONG_PAYMENT:
        return "payment"
    give = bool(keys & GIVE_VERBS)
    if role == "agent":
        if give:
            return "payment"
        if keys & (TAKE_VERBS | UDHAAR_WORDS):
            return "udhaar"
        return None
    if role == "recipient" and give:
        return "udhaar"
    if give and not keys & UDHAAR_WORDS:
        return None  # "Sharma ji 450 diye": who gave whom?
    return "udhaar"


def _promise(
    text: str,
    tokens: list[Token],
    start: int,
    seg_end: int,
    date_starts: list[int],
    amount_tokens: set[int],
) -> str | None:
    """From the first date word or future verb at or after ``start`` to the end of its
    clause (or the next amount), as written. 05 turns it into a date."""
    first = None
    for k in range(start, seg_end):
        token = tokens[k]
        if k in date_starts or (token.kind == "word" and token.key in DATE_WORDS | FUTURE_PAY):
            first = k
            break
    if first is None:
        return None
    end = first + 1
    while end < seg_end and tokens[end].kind != "punct" and end not in amount_tokens:
        end += 1
    return _span(text, tokens, first, end)


def extract(text: str, roster_names: list[str]) -> list[ExtractedEntry]:
    """Entries in ``text``, one per customer mention, in order."""
    tokens = tokenize(text)
    runs = find_amount_runs(tokens)
    anchors = find_anchors(text, tokens, roster_names)
    if not anchors:
        return [_entry(text, tokens, runs, None, 0, len(tokens))]
    entries: list[ExtractedEntry] = []
    for n, anchor in enumerate(anchors):
        seg_start = 0 if n == 0 else anchor.name_start
        seg_end = anchors[n + 1].name_start if n + 1 < len(anchors) else len(tokens)
        entries.append(_entry(text, tokens, runs, anchor, seg_start, seg_end))
    return entries


def _entry(
    text: str,
    tokens: list[Token],
    runs: list[AmountRun],
    anchor: _Anchor | None,
    seg_start: int,
    seg_end: int,
) -> ExtractedEntry:
    read = _read_numbers(text, tokens, runs, seg_start, seg_end)
    keys = {t.key for t in tokens[seg_start:seg_end] if t.kind == "word"}
    direction = _direction(keys, anchor.role if anchor else None)
    amount = read.amounts[0] if len(set(read.amounts)) == 1 else None
    body_start = anchor.end if anchor else seg_start
    amount_runs = [
        r for r in runs if seg_start <= r.start < seg_end and r.start not in read.date_starts
    ]
    after_amount = max((r.end for r in amount_runs), default=body_start)
    amount_tokens = {k for r in amount_runs for k in range(r.start, r.end)}
    promise = None
    if direction == "udhaar":
        promise = _promise(
            text, tokens, min(after_amount, seg_end), seg_end, read.date_starts, amount_tokens
        ) or _promise(text, tokens, body_start, seg_end, read.date_starts, amount_tokens)
    return ExtractedEntry(
        customer_as_spoken=anchor.spoken if anchor else None,
        amount_paise=amount,
        direction=direction,
        items=read.items,
        promise_phrase=promise,
    )


# --------------------------------------------------------------------------- intent


def _has(keys: set[str], cues: frozenset[str]) -> bool:
    return bool(keys & cues)


def _starts(keys: set[str], cue: frozenset[str], prefixes: tuple[str, ...]) -> bool:
    return _has(keys, cue) and any(k.startswith(prefixes) for k in keys)


def classify(text: str, roster_names: list[str]) -> Intent:
    tokens = tokenize(text)
    words = [t.key for t in tokens if t.kind == "word"]
    keys = set(words)
    runs = find_amount_runs(tokens)
    has_amount = bool(runs)

    if "undo" in keys or (_has(keys, REMOVE) and _has(keys, LAST | ENTRY_WORDS)):
        return "undo_last"
    negations = sum(1 for w in words if w in NEGATION)
    if has_amount and negations and (_has(keys, PAST_COPULA) or _has(keys, WRONG)):
        return "correct_last"
    if _has(keys, WRONG) and (negations or _has(keys, LAST | ENTRY_WORDS)):
        return "correct_last"
    if (
        _has(keys, REMINDER_WORDS)
        or _starts(keys, _keys("yaad"), ("dil", "kara"))
        or _starts(keys, _keys("याद"), ("दिला", "करा"))
        or _starts(keys, _keys("યાદ"), ("અપાવ", "કરાવ"))
    ):
        return "send_reminder"
    if _has(keys, LIMIT_WORDS):
        return "set_limit"
    if _has(keys, CUSTOMER_WORDS) and _has(keys, NEW_WORDS | ADD_WORDS):
        return "add_customer"
    if (_has(keys, SABSE) and _has(keys, ZYADA)) or _has(keys, KISKA | LIST_WORDS):
        return "query_list"
    if _has(keys, TODAY) and _has(keys, HISAAB):
        return "daily_summary"
    if (_has(keys, KITNA) and _has(keys, BAAKI | UDHAAR_WORDS)) or "balance" in keys:
        return "query_balance"
    # Feature 07: "kaun late hai", "kisne diya", "kaun kaun baaki hai" (no amount said).
    if not has_amount and (
        _overdue_cue(keys)
        or _recent_cue(keys)
        or (_has(keys, WHO_WORDS) and _has(keys, BAAKI | UDHAAR_WORDS))
    ):
        return "query_list"

    anchors = find_anchors(text, tokens, roster_names)
    money_cue = _has(keys, UDHAAR_WORDS | STRONG_PAYMENT | GIVE_VERBS | TAKE_VERBS)
    if anchors and (has_amount or money_cue):
        return _entry_intent(extract(text, roster_names))
    if not anchors and has_amount and money_cue:
        return _entry_intent(extract(text, roster_names))
    if is_bare_answer(text):
        return "clarification_answer"
    return "unknown"


def _overdue_cue(keys: set[str]) -> bool:
    return _has(keys, OVERDUE_WORDS) or (_has(keys, DUE_DATE_WORDS) and _has(keys, PASSED_WORDS))


def _recent_cue(keys: set[str]) -> bool:
    paid = _has(keys, STRONG_PAYMENT | GIVE_VERBS)
    return paid and _has(keys, WHO_WORDS | RECENT_WORDS)


def list_kind(text: str) -> ListKind | None:
    """Which list a ``query_list`` asks for, or None (the caller defaults to top_owed).
    Overdue words win over "sabse zyada" ("sabse zyada late kaun hai" asks who is late)."""
    keys = {t.key for t in tokenize(text) if t.kind == "word"}
    if _overdue_cue(keys):
        return "overdue"
    if _recent_cue(keys):
        return "recent_paid"
    if _has(keys, SABSE) and _has(keys, ZYADA):
        return "top_owed"
    return None


def query_name(text: str, roster_names: list[str]) -> str | None:
    """The customer a balance query names ("Verma ji ka kitna baaki hai" -> "Verma ji"), found
    the same way as an entry's customer. Only the first mention is used."""
    anchors = find_anchors(text, tokenize(text), roster_names)
    return anchors[0].spoken if anchors else None


def _entry_intent(entries: list[ExtractedEntry]) -> Intent:
    if entries and all(e.direction == "payment" for e in entries):
        return "record_payment"
    return "add_udhaar"


# Words that may surround a bare answer ("450 tha", "haan ji", "Station Road wale").
ANSWER_FILLER: Final = (
    YES
    | NEGATION
    | CONNECTORS
    | PAST_COPULA
    | UDHAAR_WORDS
    | _keys("wale", "wala", "wali", "vale", "vala", "valo", "वाले", "वाला", "वाली", "વાળા", "વાળો")
)


def bare_amount(text: str) -> int | None:
    """The amount if ``text`` is just an amount ("450", "₹450", "dedh sau", "450 tha")."""
    tokens = tokenize(text)
    runs = find_amount_runs(tokens)
    if len({r.paise for r in runs}) != 1:
        return None
    in_runs = {k for r in runs for k in range(r.start, r.end)}
    for k, token in enumerate(tokens):
        if token.kind != "word" or k in in_runs or is_money_marker(token):
            continue
        if token.key not in ANSWER_FILLER:
            return None
    return runs[0].paise


def is_bare_answer(text: str) -> bool:
    """A message that only makes sense as an answer: "450", "haan", "nahi"."""
    if bare_amount(text) is not None:
        return True
    words = [t for t in tokenize(text) if t.kind == "word"]
    return bool(words) and len(words) <= 3 and all(t.key in YES | NEGATION for t in words)


# ------------------------------------------------------------- add_customer (04)

NUMBER_WORDS: Final = _keys(
    "number", "no", "nambar", "numbar", "mobile", "phone", "whatsapp", "नंबर", "नम्बर",
    "मोबाइल", "मोबाईल", "फोन", "फ़ोन", "નંબર", "મોબાઇલ", "ફોન",
)  # fmt: skip
# "no" is left out here: "Gali No. 3" is an address, not a phone number.
PHONE_CUES: Final = NUMBER_WORDS - _keys("no")
# Words around a new customer's name that are not part of it.
ADD_CUSTOMER_CUES: Final = (
    NEW_WORDS
    | CUSTOMER_WORDS
    | ADD_WORDS
    | _keys(
        "banao", "banaiye", "banayein", "banado", "jod", "jodna", "jodiye", "naam", "name",
        "बनाओ", "बनाइए", "बनाएं", "जोड़ें", "जोडो", "जोडून", "बनवा", "नाम", "नाव", "बनाव",
        "બનાવો", "ઉમેરો", "નામ", "karo", "kar", "do", "please", "करो", "करा", "કરો",
    )
)  # fmt: skip
AREA_CUES: Final = _keys(
    "area", "ilaka", "ilaaka", "इलाका", "एरिया", "भाग", "परिसर", "વિસ્તાર", "એરિયા", "wale",
    "wala", "wali", "वाले", "वाला", "વાળા", "rehte", "रहते", "राहतात", "રહે", "mein", "me",
    "में", "मध्ये", "માં",
)  # fmt: skip
# The last word of a locality: when a name run ends with one ("Ramesh Yadav Station Road"),
# the word before it starts the area.
AREA_SUFFIXES: Final = _keys(
    "road", "rd", "nagar", "chowk", "peth", "bazaar", "bazar", "market", "colony", "lane",
    "marg", "gali", "society", "yard", "mohalla", "रोड", "नगर", "चौक", "पेठ", "बाजार", "बाज़ार",
    "कॉलोनी", "गली", "मार्ग", "सोसायटी", "रोड़", "રોડ", "નગર", "ચોક", "બજાર", "સોસાયટી",
    "ગલી", "માર્ગ",
)  # fmt: skip
# A phone number as typed or dictated: 7-15 digits, optionally with + and spaces or dashes.
NUMBER_RUN: Final = re.compile(
    r"\+?[0-9\u0966-\u096f\u0ae6-\u0aef](?:[ -]?[0-9\u0966-\u096f\u0ae6-\u0aef]){6,14}"
)
MAX_NAME_WORDS: Final = 4
_SEGMENT: Final = re.compile(r"[,;:।\n]")


def number_span(text: str) -> tuple[int, int] | None:
    """Where the phone number is: a 7-15 digit run, or any digits right after a number word
    ("number 12345", which is then asked about, never dropped)."""
    found = NUMBER_RUN.search(text)
    if found:
        return found.start(), found.end()
    tokens = tokenize(text)
    for k, token in enumerate(tokens[:-1]):
        if token.kind == "word" and token.key in PHONE_CUES and tokens[k + 1].kind == "num":
            end = k + 1
            while end + 1 < len(tokens) and tokens[end + 1].kind == "num":
                end += 1
            return tokens[k + 1].start, tokens[end].end
    return None


@dataclass(frozen=True)
class NewCustomerParse:
    name: str | None  # as written (honorifics are removed later, by resolve.display_name)
    area: str | None
    number_text: str | None  # the digits as written; validated by the caller


def _name_word(token: Token) -> bool:
    return (
        token.kind == "word"
        and token.key not in ADD_CUSTOMER_CUES
        and token.key not in NUMBER_WORDS
        and token.key not in AREA_CUES
        and token.key not in CONNECTORS
        and token.key not in frozenset(POSTPOSITION_ROLES)
    )


def _runs(tokens: list[Token]) -> list[tuple[int, int]]:
    """Maximal runs of name-like word tokens, as (start, end) token indexes."""
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for k, token in enumerate([*tokens, Token("punct", "", "", 0, 0)]):
        if _name_word(token):
            start = k if start is None else start
        elif start is not None:
            runs.append((start, k))
            start = None
    return runs


def _clean_area(text: str) -> str | None:
    tokens = [t for t in tokenize(text) if t.kind in ("word", "num")]
    kept = [t for t in tokens if t.key not in AREA_CUES and t.key not in NUMBER_WORDS]
    if not kept or not any(t.kind == "word" for t in kept):
        return None
    return text[kept[0].start : kept[-1].end][:60]


def extract_new_customer(text: str) -> NewCustomerParse:
    """Name, area and number of "Naya customer Ramesh Yadav, Station Road, number 98...".

    The number is any 7-15 digit run. The name is the first run of name-like words in the
    clause with the cue ("naya customer", "नवीन ग्राहक", "નવો ગ્રાહક"), after the cue if
    there is one there, else before it ("Ramesh ko naya customer banao"), else the next
    clause. The area is the next clause with words left, or the end of the name run if it
    ends in a locality word ("... Station Road"). Missing parts are None, never guessed.
    """
    span = number_span(text)
    number_text = text[span[0] : span[1]].strip() if span else None
    rest = text[: span[0]] + " " * (span[1] - span[0]) + text[span[1] :] if span else text
    clauses: list[tuple[int, str]] = []
    offset = 0
    for piece in _SEGMENT.split(rest):
        clauses.append((offset, piece))
        offset += len(piece) + 1
    cue_at = next(
        (
            n
            for n, (_, piece) in enumerate(clauses)
            if any(t.key in ADD_CUSTOMER_CUES for t in tokenize(piece) if t.kind == "word")
        ),
        0,
    )
    name: str | None = None
    area: str | None = None
    name_clause = cue_at
    for n in (cue_at, *range(cue_at + 1, len(clauses))):
        _, piece = clauses[n]
        tokens = tokenize(piece)
        runs = _runs(tokens)
        if not runs:
            continue
        cue_index = next(
            (k for k, t in enumerate(tokens) if t.kind == "word" and t.key in ADD_CUSTOMER_CUES),
            None,
        )
        after = [r for r in runs if cue_index is None or r[0] > cue_index]
        start, end = (after or runs)[0]
        end = min(end, start + MAX_NAME_WORDS + 2)
        words = tokens[start:end]
        split = next(
            (k for k in range(2, len(words)) if words[k].key in AREA_SUFFIXES),
            None,
        )
        if split is not None:  # "Ramesh Yadav Station Road": the area starts at "Station"
            area = piece[words[split - 1].start : words[-1].end]
            words = words[: split - 1]
        words = words[:MAX_NAME_WORDS]
        name = piece[words[0].start : words[-1].end]
        name_clause = n
        break
    if area is None:
        for _, piece in clauses[name_clause + 1 :]:
            area = _clean_area(piece)
            if area:
                break
    return NewCustomerParse(name=name, area=area, number_text=number_text)


def parse(text: str, roster_names: list[str]) -> RuleParse:
    intent = classify(text, roster_names)
    entries = extract(text, roster_names) if intent in ("add_udhaar", "record_payment") else []
    return RuleParse(intent=intent, language=detect_language(text), entries=entries)

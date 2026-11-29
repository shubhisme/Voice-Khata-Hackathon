"""The SPEC.md section 5.2 example utterances, copied verbatim (all four languages).

Generated from the table in SPEC.md; if the table changes, update this file too.
"""

from __future__ import annotations

UTTERANCES: list[tuple[str, str, str]] = [
    # (intent, language, text)
    ("add_udhaar", "hinglish", "Sharma ji ke 450 udhaar, kal denge"),
    ("add_udhaar", "hindi", "शर्मा जी के 450 उधार, कल देंगे"),
    ("add_udhaar", "marathi", "शर्मा काकांचे 450 उधार, उद्या देतील"),
    ("add_udhaar", "gujarati", "શર્મા જીના 450 ઉધાર, કાલે આપશે"),
    ("add_udhaar (items)", "hinglish", "Verma ji ko 2 kilo chawal aur 1 tel, 380 udhaar"),
    ("add_udhaar (items)", "hindi", "वर्मा जी को 2 किलो चावल, 380 उधार"),
    ("add_udhaar (items)", "marathi", "वर्मा काकांना 2 किलो तांदूळ, 380 उधार"),
    ("add_udhaar (items)", "gujarati", "વર્મા જીને 2 કિલો ચોખા, 380 ઉધાર"),
    ("record_payment", "hinglish", "Gupta ji ne 300 wapas diye"),
    ("record_payment", "hindi", "गुप्ता जी ने 300 वापस दिए"),
    ("record_payment", "marathi", "गुप्ता काकांनी 300 परत दिले"),
    ("record_payment", "gujarati", "ગુપ્તા જીએ 300 પાછા આપ્યા"),
    ("query_balance", "hinglish", "Sharma ji ka kitna baaki hai"),
    ("query_balance", "hindi", "शर्मा जी का कितना बाकी है"),
    ("query_balance", "marathi", "शर्मा काकांचे किती बाकी आहे"),
    ("query_balance", "gujarati", "શર્મા જીનું કેટલું બાકી છે"),
    ("daily_summary", "hinglish", "Aaj ka hisaab batao"),
    ("daily_summary", "hindi", "आज का हिसाब बताओ"),
    ("daily_summary", "marathi", "आजचा हिशेब सांग"),
    ("daily_summary", "gujarati", "આજનો હિસાબ કહો"),
    ("undo_last", "hinglish", "Pichla entry hatao"),
    ("undo_last", "hindi", "पिछली एंट्री हटाओ"),
    ("undo_last", "marathi", "मागची एंट्री काढ"),
    ("undo_last", "gujarati", "છેલ્લી એન્ટ્રી કાઢી નાખો"),
    ("correct_last", "hinglish", "Nahi nahi, 540 tha"),
    ("correct_last", "hindi", "नहीं नहीं, 540 था"),
    ("correct_last", "marathi", "नाही नाही, 540 होते"),
    ("correct_last", "gujarati", "ના ના, 540 હતા"),
    ("send_reminder", "hinglish", "Verma ji ko yaad dilao"),
    ("send_reminder", "hindi", "वर्मा जी को याद दिलाओ"),
    ("send_reminder", "marathi", "वर्मा काकांना आठवण करून दे"),
    ("send_reminder", "gujarati", "વર્મા જીને યાદ અપાવો"),
    ("query_list", "hinglish", "Sabse zyada udhaar kiska hai"),
    ("query_list", "hindi", "सबसे ज़्यादा उधार किसका है"),
    ("query_list", "marathi", "सर्वात जास्त उधार कोणाचे आहे"),
    ("query_list", "gujarati", "સૌથી વધુ ઉધાર કોનું છે"),
]

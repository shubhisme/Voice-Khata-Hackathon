"""User-facing messages in the shop's four languages, keyed by a stable message code.

UNREVIEWED: none of these strings has been checked by a native speaker (Hindi, Marathi,
Gujarati) or by a Hinglish-writing shopkeeper. They are plain, short, polite working
drafts. Tracker blocker B4 (docs/PROGRESS.md) is the review. Feature 13 moves this
catalogue into translation files; keep the keys stable so that move is mechanical.

Templates use ``str.format`` named fields. Only the template is parsed, never the values,
so a customer or shopkeeper text containing ``{`` or ``}`` is safe to pass in.
"""

from __future__ import annotations

from typing import Final

from app.models import Language

# Message codes. The API error codes (``error_code`` in the response) are the same strings.
STUB_REPLY: Final = "stub_reply"
TEXT_EMPTY: Final = "text_empty"
TEXT_TOO_LONG: Final = "text_too_long"
STT_UNAVAILABLE: Final = "stt_unavailable"
STT_FAILED: Final = "stt_failed"
TRANSCRIPT_EMPTY: Final = "transcript_empty"
AUDIO_TOO_LARGE: Final = "audio_too_large"
AUDIO_EMPTY: Final = "audio_empty"
AUDIO_UNSUPPORTED_TYPE: Final = "audio_unsupported_type"
REQUEST_HEADER_MISSING: Final = "request_header_missing"
MIC_DISABLED: Final = "mic_disabled"
# Shown by the web app itself (never returned by the API): the browser said no, or the
# server could not be reached. Mirrored in web/lib/messages.json, pinned by a test.
MIC_PERMISSION_DENIED: Final = "mic_permission_denied"
MIC_UNSUPPORTED: Final = "mic_unsupported"
NETWORK_ERROR: Final = "network_error"

# Turn replies (feature 03). Built only from structured facts (customer, kind, amount, and a
# balance from settle()); amounts arrive already formatted by numbers.format_inr.
SAVED_UDHAAR: Final = "saved_udhaar"
SAVED_PAYMENT: Final = "saved_payment"
BALANCE_DUE: Final = "balance_due"
BALANCE_ADVANCE: Final = "balance_advance"
BALANCE_CLEAR: Final = "balance_clear"
PROMISE_NOTED: Final = "promise_noted"
PROMISE_NO_DATE: Final = "promise_no_date"
ASK_DATE: Final = "ask_date"
ASK_AMOUNT: Final = "ask_amount"
ASK_AMOUNT_CONFIRM: Final = "ask_amount_confirm"
ASK_DIRECTION: Final = "ask_direction"
ASK_CUSTOMER: Final = "ask_customer"
ASK_CORRECT_AMOUNT: Final = "ask_correct_amount"
CUSTOMER_NOT_FOUND: Final = "customer_not_found"
NO_CUSTOMER: Final = "no_customer"
NOT_YET: Final = "not_yet"
UNKNOWN_REPLY: Final = "unknown_reply"
AI_UNAVAILABLE: Final = "ai_unavailable"
UNDONE: Final = "undone"
CORRECTED: Final = "corrected"
NOTHING_TO_UNDO: Final = "nothing_to_undo"
CORRECT_SAME: Final = "correct_same"
INVALID_AMOUNT: Final = "invalid_amount"
CANCELLED: Final = "cancelled"
NO_PENDING: Final = "no_pending"
SAVE_FAILED: Final = "save_failed"
QUESTION_DROPPED: Final = "question_dropped"
QUESTION_EXPIRED: Final = "question_expired"
KIND_UDHAAR: Final = "kind_udhaar"
KIND_PAYMENT: Final = "kind_payment"
# What a not-yet intent is, for NOT_YET ("Samajh gaya: <label>").
INTENT_QUERY_BALANCE: Final = "intent_query_balance"
INTENT_QUERY_LIST: Final = "intent_query_list"
INTENT_DAILY_SUMMARY: Final = "intent_daily_summary"
INTENT_SEND_REMINDER: Final = "intent_send_reminder"
INTENT_SET_LIMIT: Final = "intent_set_limit"
INTENT_ADD_CUSTOMER: Final = "intent_add_customer"
# Customer resolution and new customers (feature 04).
ASK_CUSTOMER_CONFIRM: Final = "ask_customer_confirm"
ASK_NEW_CUSTOMER: Final = "ask_new_customer"
ASK_CUSTOMER_NUMBER: Final = "ask_customer_number"
ASK_DUPLICATE_CUSTOMER: Final = "ask_duplicate_customer"
CUSTOMER_CREATED: Final = "customer_created"
CUSTOMER_NUMBER_LATER: Final = "customer_number_later"
CUSTOMER_NUMBER_SAVED: Final = "customer_number_saved"
ADD_CUSTOMER_NO_NAME: Final = "add_customer_no_name"
NUMBER_TAKEN: Final = "number_taken"
OPTION_LAST_ITEM: Final = "option_last_item"
OPTION_BALANCE_DUE: Final = "option_balance_due"
OPTION_BALANCE_ADVANCE: Final = "option_balance_advance"
OPTION_BALANCE_CLEAR: Final = "option_balance_clear"
# Queries and the daily summary (feature 07). Every amount is computed by code
# (app.services.reports, from settle()) and arrives already formatted.
QUERY_BALANCE_DUE: Final = "query_balance_due"
QUERY_BALANCE_ADVANCE: Final = "query_balance_advance"
QUERY_BALANCE_CLEAR: Final = "query_balance_clear"
QUERY_NEXT_PROMISE: Final = "query_next_promise"
QUERY_OVERDUE: Final = "query_overdue"
QUERY_CUSTOMER_NOT_FOUND: Final = "query_customer_not_found"
QUERY_NO_CUSTOMER: Final = "query_no_customer"
LIST_TOP_OWED: Final = "list_top_owed"
LIST_OVERDUE: Final = "list_overdue"
LIST_RECENT_PAID: Final = "list_recent_paid"
ROW_DAYS_LATE: Final = "row_days_late"
EMPTY_TOP_OWED: Final = "empty_top_owed"
EMPTY_OVERDUE: Final = "empty_overdue"
EMPTY_RECENT_PAID: Final = "empty_recent_paid"
SUMMARY_TODAY: Final = "summary_today"
SUMMARY_QUIET: Final = "summary_quiet"
SUMMARY_NET_UP: Final = "summary_net_up"
SUMMARY_NET_DOWN: Final = "summary_net_down"
SUMMARY_NET_ZERO: Final = "summary_net_zero"
SUMMARY_TOTALS: Final = "summary_totals"
SUMMARY_CREDIT: Final = "summary_credit"
# Feature 10: credit limit warnings and set_limit replies.
LIMIT_SET: Final = "limit_set"
OVER_LIMIT_WARNING: Final = "over_limit_warning"
# WhatsApp messages to customers (feature 08). Sent in the customer's language (their own,
# else the shop's). Amounts and balances arrive formatted (numbers.format_inr) and come from
# settle(); dates are "28 Nov, Sat" (dates.format_promise_date). Feature 13 adds LLM phrasing.
WA_CONFIRM_UDHAAR: Final = "wa_confirm_udhaar"
WA_CONFIRM_PAYMENT: Final = "wa_confirm_payment"
WA_BALANCE_DUE: Final = "wa_balance_due"
WA_BALANCE_ADVANCE: Final = "wa_balance_advance"
WA_BALANCE_CLEAR: Final = "wa_balance_clear"
WA_REPLY_HINT: Final = "wa_reply_hint"
WA_CORRECTION_UNDONE: Final = "wa_correction_undone"
WA_CORRECTION_REPLACED: Final = "wa_correction_replaced"
WA_BALANCE_REPLY: Final = "wa_balance_reply"
WA_DISPUTE_ACK: Final = "wa_dispute_ack"
WA_DEFAULT_REPLY: Final = "wa_default_reply"

CATALOGUE: Final[dict[str, dict[Language, str]]] = {
    STUB_REPLY: {
        Language.HINGLISH: ('Mil gaya: "{text}". Isko samajhne wala hissa abhi ban raha hai.'),
        Language.HINDI: 'मिल गया: "{text}". इसे समझने वाला हिस्सा अभी बन रहा है।',
        Language.MARATHI: 'मिळाले: "{text}". हे समजून घेणारा भाग अजून तयार होत आहे.',
        Language.GUJARATI: 'મળ્યું: "{text}". આને સમજવાનો ભાગ હજી બની રહ્યો છે.',
    },
    TEXT_EMPTY: {
        Language.HINGLISH: "Kuch likhiye ya boliye, phir bhejiye.",
        Language.HINDI: "कुछ लिखिए या बोलिए, फिर भेजिए।",
        Language.MARATHI: "काहीतरी लिहा किंवा बोला, मग पाठवा.",
        Language.GUJARATI: "કંઈક લખો અથવા બોલો, પછી મોકલો.",
    },
    TEXT_TOO_LONG: {
        Language.HINGLISH: "Yeh bahut lamba hai. Ek baar mein 500 akshar tak hi bhej sakte hain.",
        Language.HINDI: "यह बहुत लंबा है। एक बार में 500 अक्षर तक ही भेज सकते हैं।",
        Language.MARATHI: "हे खूप मोठे आहे. एका वेळी फक्त 500 अक्षरांपर्यंत पाठवता येते.",
        Language.GUJARATI: "આ બહુ લાંબુ છે. એક વારમાં 500 અક્ષર સુધી જ મોકલી શકાય.",
    },
    STT_UNAVAILABLE: {
        Language.HINGLISH: "Mic abhi chalu nahi hai. Aap type karke bhej sakte hain.",
        Language.HINDI: "माइक अभी चालू नहीं है। आप टाइप करके भेज सकते हैं।",
        Language.MARATHI: "माइक सध्या सुरू नाही. तुम्ही टाइप करून पाठवू शकता.",
        Language.GUJARATI: "માઇક હમણાં ચાલુ નથી. તમે ટાઇપ કરીને મોકલી શકો છો.",
    },
    STT_FAILED: {
        Language.HINGLISH: "Awaaz samajh nahi aayi. Dobara try kijiye ya type kar dijiye.",
        Language.HINDI: "आवाज़ समझ नहीं आई। दोबारा कोशिश कीजिए या टाइप कर दीजिए।",
        Language.MARATHI: "आवाज समजला नाही. पुन्हा प्रयत्न करा किंवा टाइप करा.",
        Language.GUJARATI: "અવાજ સમજાયો નહીં. ફરી પ્રયાસ કરો અથવા ટાઇપ કરો.",
    },
    TRANSCRIPT_EMPTY: {
        Language.HINGLISH: "Kuch sunai nahi diya. Dobara boliye.",
        Language.HINDI: "कुछ सुनाई नहीं दिया। दोबारा बोलिए।",
        Language.MARATHI: "काही ऐकू आले नाही. पुन्हा बोला.",
        Language.GUJARATI: "કંઈ સંભળાયું નહીં. ફરી બોલો.",
    },
    AUDIO_TOO_LARGE: {
        Language.HINGLISH: "Recording bahut badi hai. Chhoti recording bhejiye.",
        Language.HINDI: "रिकॉर्डिंग बहुत बड़ी है। छोटी रिकॉर्डिंग भेजिए।",
        Language.MARATHI: "रेकॉर्डिंग खूप मोठे आहे. लहान रेकॉर्डिंग पाठवा.",
        Language.GUJARATI: "રેકોર્ડિંગ બહુ મોટું છે. નાનું રેકોર્ડિંગ મોકલો.",
    },
    AUDIO_EMPTY: {
        Language.HINGLISH: "Recording khali thi. Dobara boliye.",
        Language.HINDI: "रिकॉर्डिंग खाली थी। दोबारा बोलिए।",
        Language.MARATHI: "रेकॉर्डिंग रिकामे होते. पुन्हा बोला.",
        Language.GUJARATI: "રેકોર્ડિંગ ખાલી હતું. ફરી બોલો.",
    },
    AUDIO_UNSUPPORTED_TYPE: {
        Language.HINGLISH: "Yeh recording ka format chalta nahi. Type karke bhej dijiye.",
        Language.HINDI: "इस रिकॉर्डिंग का फ़ॉर्मेट नहीं चलता। टाइप करके भेज दीजिए।",
        Language.MARATHI: "या रेकॉर्डिंगचा फॉरमॅट चालत नाही. टाइप करून पाठवा.",
        Language.GUJARATI: "આ રેકોર્ડિંગનું ફોર્મેટ ચાલતું નથી. ટાઇપ કરીને મોકલો.",
    },
    REQUEST_HEADER_MISSING: {
        Language.HINGLISH: "Yeh request sahi jagah se nahi aayi. Page dobara kholiye.",
        Language.HINDI: "यह अनुरोध सही जगह से नहीं आया। पेज दोबारा खोलिए।",
        Language.MARATHI: "ही विनंती योग्य ठिकाणाहून आली नाही. पेज पुन्हा उघडा.",
        Language.GUJARATI: "આ વિનંતી સાચી જગ્યાએથી આવી નથી. પેજ ફરી ખોલો.",
    },
    MIC_DISABLED: {
        Language.HINGLISH: "Mic ke liye Groq key chahiye. Abhi type karke bhejiye.",
        Language.HINDI: "माइक के लिए Groq key चाहिए। अभी टाइप करके भेजिए।",
        Language.MARATHI: "माइकसाठी Groq key लागते. सध्या टाइप करून पाठवा.",
        Language.GUJARATI: "માઇક માટે Groq key જોઈએ. હમણાં ટાઇપ કરીને મોકલો.",
    },
    MIC_PERMISSION_DENIED: {
        Language.HINGLISH: (
            "Mic ki ijazat nahi mili. Browser settings mein mic allow kijiye, ya type kar dijiye."
        ),
        Language.HINDI: (
            "माइक की अनुमति नहीं मिली। ब्राउज़र सेटिंग में माइक की अनुमति दीजिए, या टाइप कर दीजिए।"
        ),
        Language.MARATHI: (
            "माइकची परवानगी मिळाली नाही. ब्राउझर सेटिंगमध्ये माइकला परवानगी द्या, किंवा टाइप करा."
        ),
        Language.GUJARATI: (
            "માઇકની પરવાનગી મળી નથી. બ્રાઉઝર સેટિંગમાં માઇકને પરવાનગી આપો, અથવા ટાઇપ કરો."
        ),
    },
    MIC_UNSUPPORTED: {
        Language.HINGLISH: "Is browser mein recording nahi chalti. Type karke bhej dijiye.",
        Language.HINDI: "इस ब्राउज़र में रिकॉर्डिंग नहीं चलती। टाइप करके भेज दीजिए।",
        Language.MARATHI: "या ब्राउझरमध्ये रेकॉर्डिंग चालत नाही. टाइप करून पाठवा.",
        Language.GUJARATI: "આ બ્રાઉઝરમાં રેકોર્ડિંગ ચાલતું નથી. ટાઇપ કરીને મોકલો.",
    },
    NETWORK_ERROR: {
        Language.HINGLISH: (
            "Server se judna nahi ho paya. Internet dekhiye aur dobara bhejiye. "
            "Aapka likha hua yahin hai."
        ),
        Language.HINDI: ("सर्वर से जुड़ नहीं पाया। इंटरनेट देखिए और दोबारा भेजिए। आपका लिखा हुआ यहीं है।"),
        Language.MARATHI: (
            "सर्व्हरशी जोडता आले नाही. इंटरनेट तपासा आणि पुन्हा पाठवा. तुम्ही लिहिलेले इथेच आहे."
        ),
        Language.GUJARATI: ("સર્વર સાથે જોડાઈ શકાયું નહીં. ઇન્ટરનેટ તપાસો અને ફરી મોકલો. તમે લખેલું અહીં જ છે."),
    },
    SAVED_UDHAAR: {
        Language.HINGLISH: "{name}: {amount} udhaar likh liya.",
        Language.HINDI: "{name}: {amount} उधार लिख लिया।",
        Language.MARATHI: "{name}: {amount} उधार लिहून घेतले.",
        Language.GUJARATI: "{name}: {amount} ઉધાર લખી લીધું.",
    },
    SAVED_PAYMENT: {
        Language.HINGLISH: "{name}: {amount} jama kar liye.",
        Language.HINDI: "{name}: {amount} जमा कर लिए।",
        Language.MARATHI: "{name}: {amount} जमा केले.",
        Language.GUJARATI: "{name}: {amount} જમા કર્યા.",
    },
    BALANCE_DUE: {
        Language.HINGLISH: "Ab baaki {balance}.",
        Language.HINDI: "अब बाकी {balance}।",
        Language.MARATHI: "आता बाकी {balance}.",
        Language.GUJARATI: "હવે બાકી {balance}.",
    },
    BALANCE_ADVANCE: {
        Language.HINGLISH: "Ab {balance} advance jama hai.",
        Language.HINDI: "अब {balance} एडवांस जमा है।",
        Language.MARATHI: "आता {balance} आगाऊ जमा आहेत.",
        Language.GUJARATI: "હવે {balance} એડવાન્સ જમા છે.",
    },
    BALANCE_CLEAR: {
        Language.HINGLISH: "Ab hisaab barabar.",
        Language.HINDI: "अब हिसाब बराबर।",
        Language.MARATHI: "आता हिशेब पूर्ण.",
        Language.GUJARATI: "હવે હિસાબ બરાબર.",
    },
    PROMISE_NOTED: {
        Language.HINGLISH: 'Waada: "{phrase}" ({date}).',
        Language.HINDI: 'वादा: "{phrase}" ({date})।',
        Language.MARATHI: 'वचन: "{phrase}" ({date}).',
        Language.GUJARATI: 'વાયદો: "{phrase}" ({date}).',
    },
    PROMISE_NO_DATE: {
        Language.HINGLISH: 'Waada likha: "{phrase}" (tareekh nahi likhi).',
        Language.HINDI: 'वादा लिखा: "{phrase}" (तारीख नहीं लिखी)।',
        Language.MARATHI: 'वचन लिहिले: "{phrase}" (तारीख लिहिली नाही).',
        Language.GUJARATI: 'વાયદો લખ્યો: "{phrase}" (તારીખ લખી નથી).',
    },
    ASK_DATE: {
        Language.HINGLISH: (
            '{name} ka "{phrase}" kab tak hai? Jaise "kal" ya "agle somvar" boliye, ya "pata nahi".'
        ),
        Language.HINDI: (
            '{name} का "{phrase}" कब तक है? जैसे "कल" या "अगले सोमवार" बोलिए, या "पता नहीं"।'
        ),
        Language.MARATHI: (
            '{name} यांचे "{phrase}" कधीपर्यंत आहे? जसे "उद्या" किंवा "पुढच्या सोमवारी" सांगा, '
            'किंवा "माहीत नाही".'
        ),
        Language.GUJARATI: (
            '{name} નું "{phrase}" ક્યારે સુધી છે? જેમ કે "કાલે" અથવા "આવતા સોમવારે" કહો, અથવા "ખબર નથી".'
        ),
    },
    ASK_AMOUNT: {
        Language.HINGLISH: "{name} ka kitna amount likhun? Sirf amount boliye, jaise 450.",
        Language.HINDI: "{name} का कितना अमाउंट लिखूं? सिर्फ़ अमाउंट बोलिए, जैसे 450।",
        Language.MARATHI: "{name} यांचे किती पैसे लिहू? फक्त रक्कम सांगा, जसे 450.",
        Language.GUJARATI: "{name} ના કેટલા રૂપિયા લખું? ફક્ત રકમ બોલો, જેમ કે 450.",
    },
    ASK_AMOUNT_CONFIRM: {
        Language.HINGLISH: (
            '{name}: maine {amount} samjha, par pakka nahi hai. Sahi hai to "haan" boliye, '
            "warna sahi amount boliye."
        ),
        Language.HINDI: (
            '{name}: मैंने {amount} समझा, पर पक्का नहीं है। सही है तो "हां" बोलिए, वरना सही अमाउंट बोलिए।'
        ),
        Language.MARATHI: (
            '{name}: मला {amount} समजले, पण खात्री नाही. बरोबर असेल तर "हो" म्हणा, नाहीतर '
            "योग्य रक्कम सांगा."
        ),
        Language.GUJARATI: (
            '{name}: મેં {amount} સમજ્યું, પણ પાકું નથી. સાચું હોય તો "હા" બોલો, નહીં તો સાચી રકમ બોલો.'
        ),
    },
    ASK_DIRECTION: {
        Language.HINGLISH: (
            '{name} ke {amount}: udhaar diya ya paise wapas mile? "udhaar" ya "jama" boliye.'
        ),
        Language.HINDI: '{name} के {amount}: उधार दिया या पैसे वापस मिले? "उधार" या "जमा" बोलिए।',
        Language.MARATHI: (
            '{name} यांचे {amount}: उधार दिले की पैसे परत मिळाले? "उधार" किंवा "जमा" सांगा.'
        ),
        Language.GUJARATI: (
            '{name} ના {amount}: ઉધાર આપ્યા કે પૈસા પાછા મળ્યા? "ઉધાર" અથવા "જમા" બોલો.'
        ),
    },
    ASK_CUSTOMER: {
        Language.HINGLISH: "Kaun se {name}? {options}. Number, naam ya area boliye.",
        Language.HINDI: "कौन से {name}? {options}। नंबर, नाम या एरिया बोलिए।",
        Language.MARATHI: "कोणते {name}? {options}. नंबर, नाव किंवा भाग सांगा.",
        Language.GUJARATI: "કયા {name}? {options}. નંબર, નામ અથવા વિસ્તાર બોલો.",
    },
    ASK_CORRECT_AMOUNT: {
        Language.HINGLISH: "Sahi amount kitna tha? Sirf amount boliye, jaise 540.",
        Language.HINDI: "सही अमाउंट कितना था? सिर्फ़ अमाउंट बोलिए, जैसे 540।",
        Language.MARATHI: "योग्य रक्कम किती होती? फक्त रक्कम सांगा, जसे 540.",
        Language.GUJARATI: "સાચી રકમ કેટલી હતી? ફક્ત રકમ બોલો, જેમ કે 540.",
    },
    CUSTOMER_NOT_FOUND: {
        Language.HINGLISH: (
            '"{names}" naam theek se samajh nahi aaya, isliye kuch save nahi kiya. Naam ke '
            "saath dobara boliye."
        ),
        Language.HINDI: (
            '"{names}" नाम ठीक से समझ नहीं आया, इसलिए कुछ सेव नहीं किया। नाम के साथ दोबारा बोलिए।'
        ),
        Language.MARATHI: (
            '"{names}" नाव नीट समजले नाही, म्हणून काहीही सेव्ह केले नाही. नावासह पुन्हा सांगा.'
        ),
        Language.GUJARATI: ('"{names}" નામ બરાબર સમજાયું નહીં, એટલે કંઈ સેવ કર્યું નથી. નામ સાથે ફરી બોલો.'),
    },
    NO_CUSTOMER: {
        Language.HINGLISH: (
            "Kiske naam par? Naam ke saath dobara boliye, jaise: Sharma ji ke 450 udhaar."
        ),
        Language.HINDI: "किसके नाम पर? नाम के साथ दोबारा बोलिए, जैसे: शर्मा जी के 450 उधार।",
        Language.MARATHI: "कोणाच्या नावावर? नावासह पुन्हा सांगा, जसे: शर्मा काकांचे 450 उधार.",
        Language.GUJARATI: "કોના નામે? નામ સાથે ફરી બોલો, જેમ કે: શર્મા જીના 450 ઉધાર.",
    },
    NOT_YET: {
        Language.HINGLISH: (
            "Samajh gaya: {action}. Yeh kaam step {step} mein aayega, abhi kuch nahi kiya."
        ),
        Language.HINDI: "समझ गया: {action}। यह काम स्टेप {step} में आएगा, अभी कुछ नहीं किया।",
        Language.MARATHI: ("समजले: {action}. हे काम स्टेप {step} मध्ये येईल, सध्या काहीही केले नाही."),
        Language.GUJARATI: "સમજાયું: {action}. આ કામ સ્ટેપ {step} માં આવશે, હમણાં કંઈ કર્યું નથી.",
    },
    UNKNOWN_REPLY: {
        Language.HINGLISH: "Samajh nahi aaya. Dobara boliye, jaise: Sharma ji ke 450 udhaar.",
        Language.HINDI: "समझ नहीं आया। दोबारा बोलिए, जैसे: शर्मा जी के 450 उधार।",
        Language.MARATHI: "समजले नाही. पुन्हा सांगा, जसे: शर्मा काकांचे 450 उधार.",
        Language.GUJARATI: "સમજાયું નહીં. ફરી બોલો, જેમ કે: શર્મા જીના 450 ઉધાર.",
    },
    AI_UNAVAILABLE: {
        Language.HINGLISH: (
            "AI abhi uplabdh nahi hai, kuch save nahi kiya. Abhi sirf seedhe udhaar aur "
            "jama wale vaakya samajh sakta hoon, jaise: Sharma ji ke 450 udhaar."
        ),
        Language.HINDI: (
            "AI अभी उपलब्ध नहीं है, कुछ सेव नहीं किया। अभी सिर्फ़ सीधे उधार और जमा वाले "
            "वाक्य समझ सकता हूं, जैसे: शर्मा जी के 450 उधार।"
        ),
        Language.MARATHI: (
            "AI सध्या उपलब्ध नाही, काहीही सेव्ह केले नाही. सध्या फक्त साधी उधार आणि जमा "
            "वाक्ये समजतात, जसे: शर्मा काकांचे 450 उधार."
        ),
        Language.GUJARATI: (
            "AI હમણાં ઉપલબ્ધ નથી, કંઈ સેવ કર્યું નથી. હમણાં ફક્ત સીધા ઉધાર અને જમા વાળા "
            "વાક્યો સમજાય છે, જેમ કે: શર્મા જીના 450 ઉધાર."
        ),
    },
    UNDONE: {
        Language.HINGLISH: "{name} ki {amount} {kind} wali entry hata di.",
        Language.HINDI: "{name} की {amount} {kind} वाली एंट्री हटा दी।",
        Language.MARATHI: "{name} यांची {amount} {kind} ची एंट्री काढली.",
        Language.GUJARATI: "{name} ની {amount} {kind} વાળી એન્ટ્રી કાઢી નાખી.",
    },
    CORRECTED: {
        Language.HINGLISH: "{name}: {old} ki jagah {new} kar diya.",
        Language.HINDI: "{name}: {old} की जगह {new} कर दिया।",
        Language.MARATHI: "{name}: {old} ऐवजी {new} केले.",
        Language.GUJARATI: "{name}: {old} ને બદલે {new} કર્યું.",
    },
    NOTHING_TO_UNDO: {
        Language.HINGLISH: "Hatane ya badalne ke liye koi entry nahi hai.",
        Language.HINDI: "हटाने या बदलने के लिए कोई एंट्री नहीं है।",
        Language.MARATHI: "काढण्यासाठी किंवा बदलण्यासाठी कोणतीही एंट्री नाही.",
        Language.GUJARATI: "કાઢવા કે બદલવા માટે કોઈ એન્ટ્રી નથી.",
    },
    CORRECT_SAME: {
        Language.HINGLISH: "Pichhli entry pehle se {amount} ki hai. Kuch nahi badla.",
        Language.HINDI: "पिछली एंट्री पहले से {amount} की है। कुछ नहीं बदला।",
        Language.MARATHI: "मागची एंट्री आधीच {amount} ची आहे. काहीही बदलले नाही.",
        Language.GUJARATI: "છેલ્લી એન્ટ્રી પહેલેથી {amount} ની છે. કંઈ બદલાયું નથી.",
    },
    INVALID_AMOUNT: {
        Language.HINGLISH: "Yeh amount sahi nahi lag raha, kuch save nahi kiya. Dobara boliye.",
        Language.HINDI: "यह अमाउंट सही नहीं लग रहा, कुछ सेव नहीं किया। दोबारा बोलिए।",
        Language.MARATHI: "ही रक्कम बरोबर वाटत नाही, काहीही सेव्ह केले नाही. पुन्हा सांगा.",
        Language.GUJARATI: "આ રકમ સાચી લાગતી નથી, કંઈ સેવ કર્યું નથી. ફરી બોલો.",
    },
    CANCELLED: {
        Language.HINGLISH: "Theek hai, kuch save nahi kiya.",
        Language.HINDI: "ठीक है, कुछ सेव नहीं किया।",
        Language.MARATHI: "ठीक आहे, काहीही सेव्ह केले नाही.",
        Language.GUJARATI: "ઠીક છે, કંઈ સેવ કર્યું નથી.",
    },
    NO_PENDING: {
        Language.HINGLISH: (
            "Kis sawaal ka jawab hai, samajh nahi aaya. Poora boliye, jaise: Sharma ji ke "
            "450 udhaar."
        ),
        Language.HINDI: ("किस सवाल का जवाब है, समझ नहीं आया। पूरा बोलिए, जैसे: शर्मा जी के 450 उधार।"),
        Language.MARATHI: ("कोणत्या प्रश्नाचे उत्तर आहे ते समजले नाही. पूर्ण सांगा, जसे: शर्मा काकांचे 450 उधार."),
        Language.GUJARATI: ("કયા સવાલનો જવાબ છે તે સમજાયું નહીં. પૂરું બોલો, જેમ કે: શર્મા જીના 450 ઉધાર."),
    },
    SAVE_FAILED: {
        Language.HINGLISH: "Save nahi ho paya, kuch bhi save nahi kiya. Dobara boliye.",
        Language.HINDI: "सेव नहीं हो पाया, कुछ भी सेव नहीं किया। दोबारा बोलिए।",
        Language.MARATHI: "सेव्ह झाले नाही, काहीही सेव्ह केले नाही. पुन्हा सांगा.",
        Language.GUJARATI: "સેવ થઈ શક્યું નહીં, કંઈ સેવ કર્યું નથી. ફરી બોલો.",
    },
    QUESTION_DROPPED: {
        Language.HINGLISH: "(Pichhla sawaal chhod diya.)",
        Language.HINDI: "(पिछला सवाल छोड़ दिया।)",
        Language.MARATHI: "(मागचा प्रश्न सोडून दिला.)",
        Language.GUJARATI: "(પાછલો સવાલ છોડી દીધો.)",
    },
    QUESTION_EXPIRED: {
        Language.HINGLISH: "(Pichhla sawaal 10 minute se purana tha, chhod diya.)",
        Language.HINDI: "(पिछला सवाल 10 मिनट से पुराना था, छोड़ दिया।)",
        Language.MARATHI: "(मागचा प्रश्न 10 मिनिटांपेक्षा जुना होता, सोडून दिला.)",
        Language.GUJARATI: "(પાછલો સવાલ 10 મિનિટથી જૂનો હતો, છોડી દીધો.)",
    },
    KIND_UDHAAR: {
        Language.HINGLISH: "udhaar",
        Language.HINDI: "उधार",
        Language.MARATHI: "उधार",
        Language.GUJARATI: "ઉધાર",
    },
    KIND_PAYMENT: {
        Language.HINGLISH: "jama",
        Language.HINDI: "जमा",
        Language.MARATHI: "जमा",
        Language.GUJARATI: "જમા",
    },
    INTENT_QUERY_BALANCE: {
        Language.HINGLISH: "baaki poochhna",
        Language.HINDI: "बाकी पूछना",
        Language.MARATHI: "बाकी विचारणे",
        Language.GUJARATI: "બાકી પૂછવું",
    },
    INTENT_QUERY_LIST: {
        Language.HINGLISH: "udhaar ki list",
        Language.HINDI: "उधार की सूची",
        Language.MARATHI: "उधारीची यादी",
        Language.GUJARATI: "ઉધારની યાદી",
    },
    INTENT_DAILY_SUMMARY: {
        Language.HINGLISH: "aaj ka hisaab",
        Language.HINDI: "आज का हिसाब",
        Language.MARATHI: "आजचा हिशेब",
        Language.GUJARATI: "આજનો હિસાબ",
    },
    INTENT_SEND_REMINDER: {
        Language.HINGLISH: "yaad dilana",
        Language.HINDI: "याद दिलाना",
        Language.MARATHI: "आठवण करून देणे",
        Language.GUJARATI: "યાદ અપાવવું",
    },
    INTENT_SET_LIMIT: {
        Language.HINGLISH: "udhaar ki seema",
        Language.HINDI: "उधार की सीमा",
        Language.MARATHI: "उधारीची मर्यादा",
        Language.GUJARATI: "ઉધારની મર્યાદા",
    },
    INTENT_ADD_CUSTOMER: {
        Language.HINGLISH: "naya customer jodna",
        Language.HINDI: "नया ग्राहक जोड़ना",
        Language.MARATHI: "नवीन ग्राहक जोडणे",
        Language.GUJARATI: "નવો ગ્રાહક ઉમેરવો",
    },
    ASK_CUSTOMER_CONFIRM: {
        Language.HINGLISH: 'Kya aap {option} ki baat kar rahe hain? "haan" ya "nahi" boliye.',
        Language.HINDI: 'क्या आप {option} की बात कर रहे हैं? "हां" या "नहीं" बोलिए।',
        Language.MARATHI: 'तुम्ही {option} यांच्याबद्दल बोलत आहात का? "हो" किंवा "नाही" सांगा.',
        Language.GUJARATI: 'શું તમે {option} ની વાત કરો છો? "હા" અથવા "ના" બોલો.',
    },
    ASK_NEW_CUSTOMER: {
        Language.HINGLISH: (
            '"{name}" naam ka koi customer nahi hai. Naya customer banayein? "haan" ya "nahi" '
            "boliye."
        ),
        Language.HINDI: '"{name}" नाम का कोई ग्राहक नहीं है। नया ग्राहक बनाएं? "हां" या "नहीं" बोलिए।',
        Language.MARATHI: (
            '"{name}" नावाचा कोणताही ग्राहक नाही. नवीन ग्राहक बनवायचा? "हो" किंवा "नाही" सांगा.'
        ),
        Language.GUJARATI: '"{name}" નામનો કોઈ ગ્રાહક નથી. નવો ગ્રાહક બનાવીએ? "હા" અથવા "ના" બોલો.',
    },
    ASK_CUSTOMER_NUMBER: {
        Language.HINGLISH: (
            'Yeh number sahi nahi laga. 10 ankon ka mobile number boliye, ya "bina number" boliye.'
        ),
        Language.HINDI: ('यह नंबर सही नहीं लगा। 10 अंकों का मोबाइल नंबर बोलिए, या "बिना नंबर" बोलिए।'),
        Language.MARATHI: (
            'हा नंबर बरोबर वाटला नाही. 10 अंकी मोबाइल नंबर सांगा, किंवा "नंबरशिवाय" सांगा.'
        ),
        Language.GUJARATI: ('આ નંબર સાચો લાગ્યો નહીં. 10 અંકનો મોબાઇલ નંબર બોલો, અથવા "નંબર વગર" બોલો.'),
    },
    ASK_DUPLICATE_CUSTOMER: {
        Language.HINGLISH: (
            '{existing} pehle se hai. Phir bhi naya customer "{name}" banayein? "haan" ya '
            '"nahi" boliye.'
        ),
        Language.HINDI: (
            '{existing} पहले से है। फिर भी नया ग्राहक "{name}" बनाएं? "हां" या "नहीं" बोलिए।'
        ),
        Language.MARATHI: (
            '{existing} आधीच आहेत. तरीही नवीन ग्राहक "{name}" बनवायचा? "हो" किंवा "नाही" सांगा.'
        ),
        Language.GUJARATI: (
            '{existing} પહેલેથી છે. છતાં નવો ગ્રાહક "{name}" બનાવીએ? "હા" અથવા "ના" બોલો.'
        ),
    },
    CUSTOMER_CREATED: {
        Language.HINGLISH: "{name}: naya customer bana diya.",
        Language.HINDI: "{name}: नया ग्राहक बना दिया।",
        Language.MARATHI: "{name}: नवीन ग्राहक तयार केला.",
        Language.GUJARATI: "{name}: નવો ગ્રાહક બનાવ્યો.",
    },
    CUSTOMER_NUMBER_LATER: {
        Language.HINGLISH: "WhatsApp number baad mein jod sakte hain.",
        Language.HINDI: "WhatsApp नंबर बाद में जोड़ सकते हैं।",
        Language.MARATHI: "WhatsApp नंबर नंतर जोडता येईल.",
        Language.GUJARATI: "WhatsApp નંબર પછી ઉમેરી શકાય.",
    },
    CUSTOMER_NUMBER_SAVED: {
        Language.HINGLISH: "WhatsApp number {number} save kiya.",
        Language.HINDI: "WhatsApp नंबर {number} सेव किया।",
        Language.MARATHI: "WhatsApp नंबर {number} सेव्ह केला.",
        Language.GUJARATI: "WhatsApp નંબર {number} સેવ કર્યો.",
    },
    ADD_CUSTOMER_NO_NAME: {
        Language.HINGLISH: (
            "Naye customer ka naam samajh nahi aaya, kuch save nahi kiya. Aise boliye: Naya "
            "customer Ramesh Yadav, Station Road."
        ),
        Language.HINDI: (
            "नए ग्राहक का नाम समझ नहीं आया, कुछ सेव नहीं किया। ऐसे बोलिए: नया ग्राहक रमेश यादव, स्टेशन रोड।"
        ),
        Language.MARATHI: (
            "नवीन ग्राहकाचे नाव समजले नाही, काहीही सेव्ह केले नाही. असे सांगा: नवीन ग्राहक रमेश "
            "यादव, स्टेशन रोड."
        ),
        Language.GUJARATI: (
            "નવા ગ્રાહકનું નામ સમજાયું નહીં, કંઈ સેવ કર્યું નથી. આમ બોલો: નવો ગ્રાહક રમેશ યાદવ, સ્ટેશન રોડ."
        ),
    },
    NUMBER_TAKEN: {
        Language.HINGLISH: (
            "Yeh WhatsApp number pehle se {name} ke paas hai, isliye kuch save nahi kiya."
        ),
        Language.HINDI: "यह WhatsApp नंबर पहले से {name} के पास है, इसलिए कुछ सेव नहीं किया।",
        Language.MARATHI: "हा WhatsApp नंबर आधीच {name} यांचा आहे, म्हणून काहीही सेव्ह केले नाही.",
        Language.GUJARATI: "આ WhatsApp નંબર પહેલેથી {name} નો છે, એટલે કંઈ સેવ કર્યું નથી.",
    },
    OPTION_LAST_ITEM: {
        Language.HINGLISH: "pichhli baar {item}",
        Language.HINDI: "पिछली बार {item}",
        Language.MARATHI: "मागच्या वेळी {item}",
        Language.GUJARATI: "છેલ્લે {item}",
    },
    OPTION_BALANCE_DUE: {
        Language.HINGLISH: "baaki {balance}",
        Language.HINDI: "बाकी {balance}",
        Language.MARATHI: "बाकी {balance}",
        Language.GUJARATI: "બાકી {balance}",
    },
    OPTION_BALANCE_ADVANCE: {
        Language.HINGLISH: "{balance} advance",
        Language.HINDI: "{balance} एडवांस",
        Language.MARATHI: "{balance} आगाऊ",
        Language.GUJARATI: "{balance} એડવાન્સ",
    },
    OPTION_BALANCE_CLEAR: {
        Language.HINGLISH: "hisaab barabar",
        Language.HINDI: "हिसाब बराबर",
        Language.MARATHI: "हिशेब पूर्ण",
        Language.GUJARATI: "હિસાબ બરાબર",
    },
    QUERY_BALANCE_DUE: {
        Language.HINGLISH: "{name} ka baaki {balance}.",
        Language.HINDI: "{name} का बाकी {balance}।",
        Language.MARATHI: "{name} यांचे बाकी {balance}.",
        Language.GUJARATI: "{name} નું બાકી {balance}.",
    },
    QUERY_BALANCE_ADVANCE: {
        Language.HINGLISH: "{name} ka {balance} advance jama hai.",
        Language.HINDI: "{name} का {balance} एडवांस जमा है।",
        Language.MARATHI: "{name} यांचे {balance} आगाऊ जमा आहेत.",
        Language.GUJARATI: "{name} ના {balance} એડવાન્સ જમા છે.",
    },
    QUERY_BALANCE_CLEAR: {
        Language.HINGLISH: "{name} ka hisaab barabar hai, kuch baaki nahi.",
        Language.HINDI: "{name} का हिसाब बराबर है, कुछ बाकी नहीं।",
        Language.MARATHI: "{name} यांचा हिशेब पूर्ण आहे, काही बाकी नाही.",
        Language.GUJARATI: "{name} નો હિસાબ બરાબર છે, કંઈ બાકી નથી.",
    },
    QUERY_NEXT_PROMISE: {
        Language.HINGLISH: "Agla waada: {date}.",
        Language.HINDI: "अगला वादा: {date}।",
        Language.MARATHI: "पुढचे वचन: {date}.",
        Language.GUJARATI: "આગલો વાયદો: {date}.",
    },
    QUERY_OVERDUE: {
        Language.HINGLISH: "Waade ki tarikh nikal gayi: {amount}, {days} din late.",
        Language.HINDI: "वादे की तारीख निकल गई: {amount}, {days} दिन लेट।",
        Language.MARATHI: "वचनाची तारीख उलटून गेली: {amount}, {days} दिवस उशीर.",
        Language.GUJARATI: "વાયદાની તારીખ વીતી ગઈ: {amount}, {days} દિવસ મોડું.",
    },
    QUERY_CUSTOMER_NOT_FOUND: {
        Language.HINGLISH: '"{names}" naam ka koi customer nahi mila. Naam dobara boliye.',
        Language.HINDI: '"{names}" नाम का कोई ग्राहक नहीं मिला। नाम दोबारा बोलिए।',
        Language.MARATHI: '"{names}" नावाचा कोणताही ग्राहक सापडला नाही. नाव पुन्हा सांगा.',
        Language.GUJARATI: '"{names}" નામનો કોઈ ગ્રાહક મળ્યો નથી. નામ ફરી બોલો.',
    },
    QUERY_NO_CUSTOMER: {
        Language.HINGLISH: "Kiska baaki dekhna hai? Naam ke saath poochhiye.",
        Language.HINDI: "किसका बाकी देखना है? नाम के साथ पूछिए।",
        Language.MARATHI: "कोणाचे बाकी पाहायचे आहे? नावासह विचारा.",
        Language.GUJARATI: "કોનું બાકી જોવું છે? નામ સાથે પૂછો.",
    },
    LIST_TOP_OWED: {
        Language.HINGLISH: "Sabse zyada baaki: {rows}.",
        Language.HINDI: "सबसे ज़्यादा बाकी: {rows}।",
        Language.MARATHI: "सर्वात जास्त बाकी: {rows}.",
        Language.GUJARATI: "સૌથી વધુ બાકી: {rows}.",
    },
    LIST_OVERDUE: {
        Language.HINGLISH: "Waade ki tarikh nikal chuki: {rows}.",
        Language.HINDI: "वादे की तारीख निकल चुकी: {rows}।",
        Language.MARATHI: "वचनाची तारीख उलटून गेली: {rows}.",
        Language.GUJARATI: "વાયદાની તારીખ વીતી ગઈ: {rows}.",
    },
    LIST_RECENT_PAID: {
        Language.HINGLISH: "Haal mein jama (pichhle 7 din): {rows}.",
        Language.HINDI: "हाल में जमा (पिछले 7 दिन): {rows}।",
        Language.MARATHI: "अलीकडे जमा (मागील 7 दिवस): {rows}.",
        Language.GUJARATI: "તાજેતરમાં જમા (છેલ્લા 7 દિવસ): {rows}.",
    },
    ROW_DAYS_LATE: {
        Language.HINGLISH: "{days} din late",
        Language.HINDI: "{days} दिन लेट",
        Language.MARATHI: "{days} दिवस उशीर",
        Language.GUJARATI: "{days} દિવસ મોડું",
    },
    EMPTY_TOP_OWED: {
        Language.HINGLISH: "Abhi koi udhaar baaki nahi 🎉",
        Language.HINDI: "अभी कोई उधार बाकी नहीं 🎉",
        Language.MARATHI: "सध्या कोणतेही उधार बाकी नाही 🎉",
        Language.GUJARATI: "હમણાં કોઈ ઉધાર બાકી નથી 🎉",
    },
    EMPTY_OVERDUE: {
        Language.HINGLISH: "Kisi ka waada late nahi hai 👍",
        Language.HINDI: "किसी का वादा लेट नहीं है 👍",
        Language.MARATHI: "कोणाचेही वचन उशिरा नाही 👍",
        Language.GUJARATI: "કોઈનો વાયદો મોડો નથી 👍",
    },
    EMPTY_RECENT_PAID: {
        Language.HINGLISH: "Pichhle 7 din mein koi payment nahi aaya.",
        Language.HINDI: "पिछले 7 दिन में कोई पेमेंट नहीं आया।",
        Language.MARATHI: "मागील 7 दिवसांत कोणतेही पेमेंट आले नाही.",
        Language.GUJARATI: "છેલ્લા 7 દિવસમાં કોઈ પેમેન્ટ આવ્યું નથી.",
    },
    SUMMARY_TODAY: {
        Language.HINGLISH: "Aaj ka hisaab: udhaar diya {given}, wapas aaya {returned}.",
        Language.HINDI: "आज का हिसाब: उधार दिया {given}, वापस आया {returned}।",
        Language.MARATHI: "आजचा हिशेब: उधार दिले {given}, परत आले {returned}.",
        Language.GUJARATI: "આજનો હિસાબ: ઉધાર આપ્યું {given}, પાછા આવ્યા {returned}.",
    },
    SUMMARY_QUIET: {
        Language.HINGLISH: "Aaj abhi tak koi len-den nahi hua.",
        Language.HINDI: "आज अभी तक कोई लेन-देन नहीं हुआ।",
        Language.MARATHI: "आज अजून कोणताही व्यवहार झाला नाही.",
        Language.GUJARATI: "આજે હજી સુધી કોઈ લેવડદેવડ થઈ નથી.",
    },
    SUMMARY_NET_UP: {
        Language.HINGLISH: "Baaki {net} badha.",
        Language.HINDI: "बाकी {net} बढ़ा।",
        Language.MARATHI: "बाकी {net} ने वाढले.",
        Language.GUJARATI: "બાકી {net} વધ્યું.",
    },
    SUMMARY_NET_DOWN: {
        Language.HINGLISH: "Baaki {net} ghata.",
        Language.HINDI: "बाकी {net} घटा।",
        Language.MARATHI: "बाकी {net} ने कमी झाले.",
        Language.GUJARATI: "બાકી {net} ઘટ્યું.",
    },
    SUMMARY_NET_ZERO: {
        Language.HINGLISH: "Baaki mein koi badlav nahi.",
        Language.HINDI: "बाकी में कोई बदलाव नहीं।",
        Language.MARATHI: "बाकीत काही बदल नाही.",
        Language.GUJARATI: "બાકીમાં કોઈ ફેરફાર નથી.",
    },
    SUMMARY_TOTALS: {
        Language.HINGLISH: "Kul baaki {outstanding}.",
        Language.HINDI: "कुल बाकी {outstanding}।",
        Language.MARATHI: "एकूण बाकी {outstanding}.",
        Language.GUJARATI: "કુલ બાકી {outstanding}.",
    },
    SUMMARY_CREDIT: {
        Language.HINGLISH: "Advance jama {credit}.",
        Language.HINDI: "एडवांस जमा {credit}।",
        Language.MARATHI: "आगाऊ जमा {credit}.",
        Language.GUJARATI: "એડવાન્સ જમા {credit}.",
    },
    LIMIT_SET: {
        Language.HINGLISH: "{name} ki limit {limit} set kar di.",
        Language.HINDI: "{name} की लिमिट {limit} सेट कर दी।",
        Language.MARATHI: "{name} ची मर्यादा {limit} सेट केली.",
        Language.GUJARATI: "{name} ની મર્યાદા {limit} સેટ કરી.",
    },
    OVER_LIMIT_WARNING: {
        Language.HINGLISH: "Limit {limit} paar. Abhi {balance}.",
        Language.HINDI: "लिमिट {limit} पार। अभी {balance}।",
        Language.MARATHI: "मर्यादा {limit} ओलांडली. आता {balance}.",
        Language.GUJARATI: "મર્યાદા {limit} પાર. હમણાં {balance}.",
    },
    WA_CONFIRM_UDHAAR: {
        Language.HINGLISH: (
            "Namaste {name} ji, {date} ko aapke {amount} udhaar {shop} mein darj hue. {balance}"
        ),
        Language.HINDI: (
            "नमस्ते {name} जी, {date} को आपके {amount} उधार"
            " {shop} में दर्ज हुए। {balance}"
        ),
        Language.MARATHI: (
            "नमस्कार {name}, {date} रोजी तुमचे {amount} उधार {shop} मध्ये नोंदवले. {balance}"
        ),
        Language.GUJARATI: (
            "નમસ્તે {name} જી, {date} ના રોજ તમારા {amount} ઉધાર {shop} માં નોંધાયા. {balance}"
        ),
    },
    WA_CONFIRM_PAYMENT: {
        Language.HINGLISH: (
            "Namaste {name} ji, {date} ko aapke {amount} {shop} mein jama hue. {balance}"
        ),
        Language.HINDI: "नमस्ते {name} जी, {date} को आपके {amount} {shop} में जमा हुए। {balance}",
        Language.MARATHI: (
            "नमस्कार {name}, {date} रोजी तुमचे {amount}"
            " {shop} मध्ये जमा झाले. {balance}"
        ),
        Language.GUJARATI: (
            "નમસ્તે {name} જી, {date} ના રોજ તમારા {amount} {shop} માં જમા થયા. {balance}"
        ),
    },
    WA_BALANCE_DUE: {
        Language.HINGLISH: "Kul baaki: {balance}.",
        Language.HINDI: "कुल बाकी: {balance}।",
        Language.MARATHI: "एकूण बाकी: {balance}.",
        Language.GUJARATI: "કુલ બાકી: {balance}.",
    },
    WA_BALANCE_ADVANCE: {
        Language.HINGLISH: "Aapka advance jama: {balance}.",
        Language.HINDI: "आपका एडवांस जमा: {balance}।",
        Language.MARATHI: "तुमचे आगाऊ जमा: {balance}.",
        Language.GUJARATI: "તમારું એડવાન્સ જમા: {balance}.",
    },
    WA_BALANCE_CLEAR: {
        Language.HINGLISH: "Ab koi baaki nahi.",
        Language.HINDI: "अब कोई बाकी नहीं।",
        Language.MARATHI: "आता काहीही बाकी नाही.",
        Language.GUJARATI: "હવે કંઈ બાકી નથી.",
    },
    WA_REPLY_HINT: {
        Language.HINGLISH: "Sahi hai to OK bhejiye, galat ho to \"Galat hai\".",
        Language.HINDI: "सही है तो ठीक भेजिए, गलत हो तो \"गलत है\"।",
        Language.MARATHI: "बरोबर असेल तर बरोबर पाठवा, चुकीचे असेल तर \"चूक आहे\".",
        Language.GUJARATI: "બરાબર હોય તો બરાબર મોકલો, ખોટું હોય તો \"ખોટું\".",
    },
    WA_CORRECTION_UNDONE: {
        Language.HINGLISH: (
            "Namaste {name} ji, {shop}: {date} ka {amount} {kind} radd kar diya gaya. {balance}"
        ),
        Language.HINDI: (
            "नमस्ते {name} जी, {shop}: {date} का {amount}"
            " {kind} रद्द कर दिया गया। {balance}"
        ),
        Language.MARATHI: "नमस्कार {name}, {shop}: {date} चे {amount} {kind} रद्द केले. {balance}",
        Language.GUJARATI: (
            "નમસ્તે {name} જી, {shop}: {date} ના {amount}"
            " {kind} રદ કર્યા. {balance}"
        ),
    },
    WA_CORRECTION_REPLACED: {
        Language.HINGLISH: (
            "Namaste {name} ji, {shop}: {date} ka {amount} {kind} galat likha gaya tha,"
            " sahi rakam {new} hai. {balance}"
        ),
        Language.HINDI: (
            "नमस्ते {name} जी, {shop}: {date} का {amount} {kind} गलत लिखा गया था,"
            " सही रकम {new} है। {balance}"
        ),
        Language.MARATHI: (
            "नमस्कार {name}, {shop}: {date} चे {amount} {kind} चुकीचे लिहिले होते,"
            " बरोबर रक्कम {new} आहे. {balance}"
        ),
        Language.GUJARATI: (
            "નમસ્તે {name} જી, {shop}: {date} ના {amount} {kind} ખોટા લખાયા હતા,"
            " સાચી રકમ {new} છે. {balance}"
        ),
    },
    WA_BALANCE_REPLY: {
        Language.HINGLISH: "Namaste {name} ji, {shop} ka hisaab: {balance}",
        Language.HINDI: "नमस्ते {name} जी, {shop} का हिसाब: {balance}",
        Language.MARATHI: "नमस्कार {name}, {shop} चा हिशेब: {balance}",
        Language.GUJARATI: "નમસ્તે {name} જી, {shop} નો હિસાબ: {balance}",
    },
    WA_DISPUTE_ACK: {
        Language.HINGLISH: "Dukaandaar ko bata diya gaya hai.",
        Language.HINDI: "दुकानदार को बता दिया गया है।",
        Language.MARATHI: "दुकानदारांना कळवले आहे.",
        Language.GUJARATI: "દુકાનદારને જણાવી દીધું છે.",
    },
    WA_DEFAULT_REPLY: {
        Language.HINGLISH: (
            "Namaste {name} ji. Yahan aap OK, \"Galat hai\" ya \"Mera kitna baaki hai\""
            " bhej sakte hain. Baaki baat ke liye {shop} se seedhe baat karein."
        ),
        Language.HINDI: (
            "नमस्ते {name} जी। यहाँ आप ठीक, \"गलत है\" या \"मेरा कितना बाकी है\" भेज सकते हैं।"
            " बाकी बात के लिए {shop} से सीधे बात करें।"
        ),
        Language.MARATHI: (
            "नमस्कार {name}. इथे तुम्ही बरोबर, \"चूक आहे\" किंवा \"माझे किती बाकी\" पाठवू शकता."
            " इतर गोष्टींसाठी {shop} शी थेट बोला."
        ),
        Language.GUJARATI: (
            "નમસ્તે {name} જી. અહીં તમે બરાબર, \"ખોટું\" અથવા \"મારું કેટલું બાકી\" મોકલી શકો છો."
            " બાકી વાત માટે {shop} સાથે સીધી વાત કરો."
        ),
    },
}


def message(code: str, language: Language, /, **fields: str) -> str:
    """The message for ``code`` in ``language``, with ``{name}`` fields filled in."""
    return CATALOGUE[code][language].format(**fields)

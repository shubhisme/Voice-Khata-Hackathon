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
        Language.HINGLISH: 'Waada likha: "{phrase}". Tareekh nikalna step 05 mein aayega.',
        Language.HINDI: 'वादा लिखा: "{phrase}"। तारीख निकालना स्टेप 05 में आएगा।',
        Language.MARATHI: 'वचन लिहिले: "{phrase}". तारीख काढणे स्टेप 05 मध्ये येईल.',
        Language.GUJARATI: 'વાયદો લખ્યો: "{phrase}". તારીખ કાઢવાનું સ્ટેપ 05 માં આવશે.',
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
            '"{names}" naam ka customer nahi mila, isliye kuch save nahi kiya. Abhi naam '
            "list jaisa hi boliye; behtar naam pehchaan step 04 mein aayegi."
        ),
        Language.HINDI: (
            '"{names}" नाम का ग्राहक नहीं मिला, इसलिए कुछ सेव नहीं किया। अभी नाम सूची जैसा '
            "ही बोलिए; बेहतर नाम पहचान स्टेप 04 में आएगी।"
        ),
        Language.MARATHI: (
            '"{names}" नावाचा ग्राहक सापडला नाही, म्हणून काहीही सेव्ह केले नाही. सध्या नाव '
            "यादीतल्यासारखेच सांगा; चांगली नाव ओळख स्टेप 04 मध्ये येईल."
        ),
        Language.GUJARATI: (
            '"{names}" નામનો ગ્રાહક મળ્યો નહીં, એટલે કંઈ સેવ કર્યું નથી. હમણાં નામ યાદી '
            "જેવું જ બોલો; સારી નામ ઓળખ સ્ટેપ 04 માં આવશે."
        ),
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
}


def message(code: str, language: Language, /, **fields: str) -> str:
    """The message for ``code`` in ``language``, with ``{name}`` fields filled in."""
    return CATALOGUE[code][language].format(**fields)

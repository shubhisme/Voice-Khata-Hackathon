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
}


def message(code: str, language: Language, /, **fields: str) -> str:
    """The message for ``code`` in ``language``, with ``{name}`` fields filled in."""
    return CATALOGUE[code][language].format(**fields)

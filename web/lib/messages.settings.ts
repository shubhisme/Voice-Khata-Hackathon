// UI strings for the "settings" area (owned by that area's agent). Same keys in all four languages,
// prefixed "settings.". DRAFT translations: not reviewed by a native speaker yet (tracker B4).

import type { Language } from "./api";
import type { StringTable } from "./messages.types";

function s(
  hinglish: string,
  hindi: string,
  marathi: string,
  gujarati: string,
): Record<Language, string> {
  return { hinglish, hindi, marathi, gujarati };
}

export const settingsStrings: StringTable = {
  "settings.card.title": s("Dukaan ki jaankari", "दुकान की जानकारी", "दुकानाची माहिती", "દુકાનની માહિતી"),
  "settings.email.hint": s(
    "Email badla nahi ja sakta.",
    "ईमेल बदला नहीं जा सकता।",
    "ईमेल बदलता येत नाही.",
    "ઈમેલ બદલી શકાતો નથી.",
  ),
  "settings.field.upi": s("UPI ID", "UPI ID", "UPI ID", "UPI ID"),
  "settings.upi.hint": s(
    "Payment link ke liye, jaise name@okaxis. Khaali chhodein to koi UPI nahi.",
    "पेमेंट लिंक के लिए, जैसे name@okaxis। खाली छोड़ें तो कोई UPI नहीं।",
    "पेमेंट लिंकसाठी, जसे name@okaxis. रिकामे ठेवल्यास UPI नाही.",
    "પેમેન્ટ લિંક માટે, જેમ કે name@okaxis. ખાલી છોડો તો UPI નથી.",
  ),
  "settings.field.limit": s(
    "Default udhaar limit (₹, poore rupaye)",
    "डिफ़ॉल्ट उधार सीमा (₹, पूरे रुपये)",
    "डिफॉल्ट उधार मर्यादा (₹, पूर्ण रुपये)",
    "ડિફોલ્ટ ઉધાર મર્યાદા (₹, પૂરા રૂપિયા)",
  ),
  "settings.limit.hint": s(
    "Naye customers ke liye. Abhi: {amount}",
    "नए ग्राहकों के लिए। अभी: {amount}",
    "नवीन ग्राहकांसाठी. सध्या: {amount}",
    "નવા ગ્રાહકો માટે. હાલ: {amount}",
  ),
  "settings.limit.invalid": s(
    "Poore rupaye likhein (paise nahi), jaise 2000.",
    "पूरे रुपये लिखें (पैसे नहीं), जैसे 2000।",
    "पूर्ण रुपये लिहा (पैसे नाही), जसे 2000.",
    "પૂરા રૂપિયા લખો (પૈસા નહીં), જેમ કે 2000.",
  ),
  "settings.lang.hint": s(
    "Customer ko jaane wale WhatsApp sandesh aur replies ki bhasha. App ki bhasha header se badlein.",
    "ग्राहक को जाने वाले WhatsApp संदेश और जवाबों की भाषा। ऐप की भाषा हेडर से बदलें।",
    "ग्राहकाला जाणाऱ्या WhatsApp संदेश आणि उत्तरांची भाषा. ॲपची भाषा हेडरमधून बदला.",
    "ગ્રાહકને જતા WhatsApp સંદેશ અને જવાબની ભાષા. એપની ભાષા હેડરથી બદલો.",
  ),
  "settings.ui.note": s(
    "Theme aur app ki bhasha sidebar aur header se badalti hain, yahan se nahi.",
    "थीम और ऐप की भाषा साइडबार और हेडर से बदलती हैं, यहाँ से नहीं।",
    "थीम आणि ॲपची भाषा साइडबार आणि हेडरमधून बदलते, येथून नाही.",
    "થીમ અને એપની ભાષા સાઇડબાર અને હેડરથી બદલાય છે, અહીંથી નહીં.",
  ),
  "settings.timezone": s(
    "Samay kshetra: {tz} (tay hai)",
    "समय क्षेत्र: {tz} (तय है)",
    "वेळ क्षेत्र: {tz} (निश्चित आहे)",
    "સમય ક્ષેત્ર: {tz} (નક્કી છે)",
  ),
  "settings.saving": s("Save ho raha hai…", "सेव हो रहा है…", "सेव्ह होत आहे…", "સેવ થઈ રહ્યું છે…"),
  "settings.toast.saved": s("Settings save ho gayi", "सेटिंग्स सेव हो गईं", "सेटिंग्ज सेव्ह झाल्या", "સેટિંગ્સ સેવ થઈ ગઈ"),
  "settings.toast.noChanges": s("Koi badlav nahi", "कोई बदलाव नहीं", "कोणताही बदल नाही", "કોઈ ફેરફાર નથી"),
  // Used by the Dashboard when signup finished but the UPI / limit save failed (?notice=settings_retry).
  "settings.retryNotice": s(
    "Settings mein dobara try karein",
    "सेटिंग्स में दोबारा कोशिश करें",
    "सेटिंग्जमध्ये पुन्हा प्रयत्न करा",
    "સેટિંગ્સમાં ફરી પ્રયત્ન કરો",
  ),
  "settings.err.network": s(
    "Server tak nahi pahunch paaye. Dobara koshish karein.",
    "सर्वर तक नहीं पहुँच पाए। दोबारा कोशिश करें।",
    "सर्व्हरपर्यंत पोहोचता आले नाही. पुन्हा प्रयत्न करा.",
    "સર્વર સુધી પહોંચી શક્યા નથી. ફરી પ્રયત્ન કરો.",
  ),
};

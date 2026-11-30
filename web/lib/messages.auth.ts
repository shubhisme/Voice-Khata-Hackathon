// UI strings for the "auth" area (owned by that area's agent). Same keys in all four languages,
// prefixed "auth.". DRAFT translations: not reviewed by a native speaker yet (tracker B4).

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

export const authStrings: StringTable = {
  // --- tabs and brand panel ---
  "auth.tabs.label": s("Sign in ya Sign up", "साइन इन या साइन अप", "साइन इन किंवा साइन अप", "સાઇન ઇન અથવા સાઇન અપ"),
  "auth.tab.signin": s("Sign in", "साइन इन", "साइन इन", "સાઇન ઇન"),
  "auth.tab.signup": s("Sign up", "साइन अप", "साइन अप", "સાઇન અપ"),
  "auth.brand.benefitsLabel": s("Voice Khata ke fayde", "Voice खाता के फायदे", "Voice खाता चे फायदे", "Voice ખાતાના ફાયદા"),
  "auth.brand.benefit1": s("Bolkar udhaar likhein", "बोलकर उधार लिखें", "बोलून उधार लिहा", "બોલીને ઉધાર લખો"),
  "auth.brand.benefit2": s(
    "Customer ko WhatsApp confirm",
    "ग्राहक को WhatsApp पर पुष्टि",
    "ग्राहकाला WhatsApp वर पुष्टी",
    "ગ્રાહકને WhatsApp પર પુષ્ટિ",
  ),
  "auth.brand.benefit3": s("Yaad dilana aur UPI link", "याद दिलाना और UPI लिंक", "आठवण आणि UPI लिंक", "યાદ અપાવવું અને UPI લિંક"),

  // --- shared fields ---
  "auth.field.email": s("Email", "ईमेल", "ईमेल", "ઈમેલ"),
  "auth.field.password": s("Password", "पासवर्ड", "पासवर्ड", "પાસવર્ડ"),
  "auth.field.passwordHint": s(
    "Kam se kam 8 akshar",
    "कम से कम 8 अक्षर",
    "किमान 8 अक्षरे",
    "ઓછામાં ઓછા 8 અક્ષર",
  ),
  "auth.field.confirm": s("Password dobara likhein", "पासवर्ड दोबारा लिखें", "पासवर्ड पुन्हा लिहा", "પાસવર્ડ ફરી લખો"),
  "auth.field.ownerName": s("Maalik ka naam", "मालिक का नाम", "मालकाचे नाव", "માલિકનું નામ"),
  "auth.field.shopName": s("Dukaan ka naam", "दुकान का नाम", "दुकानाचे नाव", "દુકાનનું નામ"),
  "auth.field.upi": s("UPI ID (optional)", "UPI ID (वैकल्पिक)", "UPI ID (ऐच्छिक)", "UPI ID (વૈકલ્પિક)"),
  "auth.field.limit": s(
    "Default udhaar limit, ₹ (optional)",
    "डिफ़ॉल्ट उधार सीमा, ₹ (वैकल्पिक)",
    "डिफॉल्ट उधार मर्यादा, ₹ (ऐच्छिक)",
    "ડિફોલ્ટ ઉધાર મર્યાદા, ₹ (વૈકલ્પિક)",
  ),

  // --- language cards ---
  "auth.lang.legend": s("Sandesh ki bhasha", "संदेश की भाषा", "संदेशाची भाषा", "સંદેશની ભાષા"),
  "auth.lang.hint": s(
    "Customer ko jaane wale WhatsApp sandesh aur replies isi bhasha mein honge.",
    "ग्राहक को जाने वाले WhatsApp संदेश और जवाब इसी भाषा में होंगे।",
    "ग्राहकाला जाणारे WhatsApp संदेश आणि उत्तरे याच भाषेत असतील.",
    "ગ્રાહકને જતા WhatsApp સંદેશ અને જવાબ આ જ ભાષામાં હશે.",
  ),

  // --- sign in ---
  "auth.signin.heading": s("Wapas swagat hai", "वापस स्वागत है", "पुन्हा स्वागत आहे", "ફરી સ્વાગત છે"),
  "auth.signin.submit": s("Andar aayein", "अंदर आइए", "आत या", "અંદર આવો"),
  "auth.signin.newShop": s("Naya khata kholein", "नया खाता खोलें", "नवीन खाते उघडा", "નવું ખાતું ખોલો"),
  "auth.signin.error": s(
    "Email ya password galat hai.",
    "ईमेल या पासवर्ड गलत है।",
    "ईमेल किंवा पासवर्ड चुकीचा आहे.",
    "ઈમેલ અથવા પાસવર્ડ ખોટો છે.",
  ),
  "auth.err.required": s(
    "Email aur password dono bharein.",
    "ईमेल और पासवर्ड दोनों भरें।",
    "ईमेल आणि पासवर्ड दोन्ही भरा.",
    "ઈમેલ અને પાસવર્ડ બંને ભરો.",
  ),
  "auth.err.network": s(
    "Server tak nahi pahunch paaye. Dobara koshish karein.",
    "सर्वर तक नहीं पहुँच पाए। दोबारा कोशिश करें।",
    "सर्व्हरपर्यंत पोहोचता आले नाही. पुन्हा प्रयत्न करा.",
    "સર્વર સુધી પહોંચી શક્યા નથી. ફરી પ્રયત્ન કરો.",
  ),
  "auth.demo.title": s("Demo dukaan (judges)", "डेमो दुकान (जजों के लिए)", "डेमो दुकान (परीक्षकांसाठी)", "ડેમો દુકાન (જજ માટે)"),
  "auth.demo.hint": s(
    "Yeh sirf email aur password bharta hai. Phir Andar aayein dabayein.",
    "यह सिर्फ ईमेल और पासवर्ड भरता है। फिर अंदर आइए दबाएँ।",
    "हे फक्त ईमेल आणि पासवर्ड भरते. मग आत या दाबा.",
    "આ ફક્ત ઈમેલ અને પાસવર્ડ ભરે છે. પછી અંદર આવો દબાવો.",
  ),

  // --- sign up ---
  "auth.signup.heading": s("Naya khata kholein", "नया खाता खोलें", "नवीन खाते उघडा", "નવું ખાતું ખોલો"),
  "auth.signup.submit": s("Khata shuru karein", "खाता शुरू करें", "खाते सुरू करा", "ખાતું શરૂ કરો"),
  "auth.signup.haveAccount": s("Pehle se khata hai?", "पहले से खाता है?", "आधीच खाते आहे?", "પહેલેથી ખાતું છે?"),
  "auth.step.of": s("{n} / 2", "{n} / 2", "{n} / 2", "{n} / 2"),
  "auth.step.account": s("Account", "अकाउंट", "अकाउंट", "એકાઉન્ટ"),
  "auth.step.shop": s("Aapki dukaan", "आपकी दुकान", "तुमची दुकान", "તમારી દુકાન"),
  "auth.err.emailInvalid": s(
    "Sahi email likhein, jaise naam@example.com",
    "सही ईमेल लिखें, जैसे naam@example.com",
    "बरोबर ईमेल लिहा, जसे naam@example.com",
    "સાચો ઈમેલ લખો, જેમ કે naam@example.com",
  ),
  "auth.err.passwordShort": s(
    "Password kam se kam 8 akshar ka rakhein.",
    "पासवर्ड कम से कम 8 अक्षर का रखें।",
    "पासवर्ड किमान 8 अक्षरांचा ठेवा.",
    "પાસવર્ડ ઓછામાં ઓછા 8 અક્ષરનો રાખો.",
  ),
  "auth.err.confirmMismatch": s(
    "Dono password same nahi hain.",
    "दोनों पासवर्ड एक जैसे नहीं हैं।",
    "दोन्ही पासवर्ड सारखे नाहीत.",
    "બંને પાસવર્ડ સરખા નથી.",
  ),
  "auth.err.emailTaken": s(
    "Is email se khata pehle se hai. Sign in karein ya doosra email dein.",
    "इस ईमेल से खाता पहले से है। साइन इन करें या दूसरा ईमेल दें।",
    "या ईमेलने खाते आधीच आहे. साइन इन करा किंवा दुसरा ईमेल द्या.",
    "આ ઈમેલથી ખાતું પહેલેથી છે. સાઇન ઇન કરો અથવા બીજો ઈમેલ આપો.",
  ),
  "auth.err.nameRequired": s("Yeh naam bharna zaroori hai.", "यह नाम भरना ज़रूरी है।", "हे नाव भरणे आवश्यक आहे.", "આ નામ ભરવું જરૂરી છે."),
  "auth.err.limitInvalid": s(
    "Poore rupaye likhein (paise nahi), jaise 2000.",
    "पूरे रुपये लिखें (पैसे नहीं), जैसे 2000।",
    "पूर्ण रुपये लिहा (पैसे नाही), जसे 2000.",
    "પૂરા રૂપિયા લખો (પૈસા નહીં), જેમ કે 2000.",
  ),
  "auth.upi.hint": s(
    "Payment link ke liye, jaise name@okaxis",
    "पेमेंट लिंक के लिए, जैसे name@okaxis",
    "पेमेंट लिंकसाठी, जसे name@okaxis",
    "પેમેન્ટ લિંક માટે, જેમ કે name@okaxis",
  ),
  "auth.upi.skip": s("Baad mein dalunga", "बाद में डालूँगा", "नंतर टाकेन", "પછી નાખીશ"),
  "auth.upi.add": s("Abhi dalna hai", "अभी डालना है", "आत्ता टाकायचे आहे", "હમણાં નાખવું છે"),
  "auth.upi.skipped": s(
    "Theek hai. Settings mein baad mein dal sakte hain.",
    "ठीक है। सेटिंग्स में बाद में डाल सकते हैं।",
    "ठीक आहे. सेटिंग्जमध्ये नंतर टाकता येईल.",
    "ઠીક છે. સેટિંગ્સમાં પછી નાખી શકાય છે.",
  ),
  "auth.limit.hint": s(
    "Khaali chhodein to {amount} rahega.",
    "खाली छोड़ें तो {amount} रहेगा।",
    "रिकामे ठेवल्यास {amount} राहील.",
    "ખાલી છોડો તો {amount} રહેશે.",
  ),
};

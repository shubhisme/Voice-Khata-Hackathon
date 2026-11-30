// UI strings for the "records" area (Purane Records, DESIGN.md section 7). Same keys in all four
// languages, prefixed "records.". DRAFT translations: not reviewed by a native speaker yet
// (tracker B4). Each entry is written as s(hinglish, hindi, marathi, gujarati).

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

export const recordsStrings: StringTable = {
  // --- page, tabs ---
  "records.hint": s(
    "Kuch badalna ho to Khata page par bolein.",
    "कुछ बदलना हो तो खाता पेज पर बोलें।",
    "काही बदलायचे असल्यास खाते पेजवर बोला.",
    "કંઈ બદલવું હોય તો ખાતા પેજ પર બોલો.",
  ),
  "records.tabs": s("Records ke hisse", "रिकॉर्ड के हिस्से", "रेकॉर्डचे भाग", "રેકોર્ડના ભાગ"),
  "records.tab.baatcheet": s("Baatcheet", "बातचीत", "संवाद", "વાતચીત"),
  "records.tab.khata": s("Customer khata", "ग्राहक खाता", "ग्राहक खाते", "ગ્રાહક ખાતું"),
  "records.subtabs": s("Customer ki jaankari", "ग्राहक की जानकारी", "ग्राहकाची माहिती", "ગ્રાહકની માહિતી"),
  "records.sub.whatsapp": s("WhatsApp", "WhatsApp", "WhatsApp", "WhatsApp"),
  "records.sub.reminders": s("Reminders", "रिमाइंडर", "रिमाइंडर", "રિમાઇન્ડર"),
  "records.sub.naam": s("Naam", "नाम", "नावे", "નામ"),
  "records.loadError": s(
    "Load nahi ho paya: {error}",
    "लोड नहीं हो पाया: {error}",
    "लोड होऊ शकले नाही: {error}",
    "લોડ થઈ શક્યું નથી: {error}",
  ),

  // --- customer list ---
  "records.customers.search": s("Customer khojein", "ग्राहक खोजें", "ग्राहक शोधा", "ગ્રાહક શોધો"),
  "records.customers.list": s("Customers", "ग्राहक", "ग्राहक", "ગ્રાહકો"),
  "records.customers.none": s(
    "Koi customer nahi mila.",
    "कोई ग्राहक नहीं मिला।",
    "कोणताही ग्राहक सापडला नाही.",
    "કોઈ ગ્રાહક મળ્યો નથી.",
  ),
  "records.customers.pick": s(
    "Dekhne ke liye ek customer chuniye.",
    "देखने के लिए एक ग्राहक चुनिए।",
    "पाहण्यासाठी एक ग्राहक निवडा.",
    "જોવા માટે એક ગ્રાહક પસંદ કરો.",
  ),
  "records.rel.reliable": s("Reliable", "भरोसेमंद", "विश्वासू", "ભરોસાપાત્ર"),
  "records.rel.watch": s("Watch", "ध्यान दें", "लक्ष ठेवा", "ધ્યાન રાખો"),
  "records.rel.risky": s("Risky", "जोखिम", "जोखमीचा", "જોખમી"),
  "records.rel.new": s("Naya customer", "नया ग्राहक", "नवा ग्राहक", "નવો ગ્રાહક"),
  "records.overLimit": s("Limit paar", "सीमा से ऊपर", "मर्यादा ओलांडली", "મર્યાદા વટાવી"),

  // --- customer header ---
  "records.bal.owes": s("Baaki", "बाकी", "बाकी", "બાકી"),
  "records.bal.advance": s("Advance", "एडवांस", "ॲडव्हान्स", "એડવાન્સ"),
  "records.bal.zero": s("Koi baaki nahi", "कोई बाकी नहीं", "काही बाकी नाही", "કંઈ બાકી નથી"),
  "records.limit": s("Limit {amount}", "सीमा {amount}", "मर्यादा {amount}", "મર્યાદા {amount}"),
  "records.limit.default": s("(dukaan ki default)", "(दुकान की डिफ़ॉल्ट)", "(दुकानाची डिफॉल्ट)", "(દુકાનની ડિફૉલ્ટ)"),
  "records.language": s("Bhasha: {lang}", "भाषा: {lang}", "भाषा: {lang}", "ભાષા: {lang}"),
  "records.number.none": s("WhatsApp number nahi", "WhatsApp नंबर नहीं", "WhatsApp नंबर नाही", "WhatsApp નંબર નથી"),

  // --- ledger table ---
  "records.ledger.caption": s("Is customer ka khata", "इस ग्राहक का खाता", "या ग्राहकाचे खाते", "આ ગ્રાહકનું ખાતું"),
  "records.col.date": s("Tarikh", "तारीख", "तारीख", "તારીખ"),
  "records.col.what": s("Vivaran", "विवरण", "तपशील", "વિવરણ"),
  "records.col.udhaar": s("Udhaar", "उधार", "उधार", "ઉધાર"),
  "records.col.jama": s("Jama", "जमा", "जमा", "જમા"),
  "records.col.balance": s("Baaki", "बाकी", "बाकी", "બાકી"),
  "records.col.verified": s("Pakka?", "पक्का?", "पक्के?", "પાકું?"),
  "records.kind.udhaar": s("Udhaar", "उधार", "उधार", "ઉધાર"),
  "records.kind.payment": s("Jama (payment)", "जमा (भुगतान)", "जमा (पेमेंट)", "જમા (ચુકવણી)"),
  "records.kind.reversal": s("Ulta entry (reversal)", "उलटी एंट्री (रिवर्सल)", "उलट एंट्री (रिव्हर्सल)", "ઉલટી એન્ટ્રી (રિવર્સલ)"),
  "records.verify.verified": s("Customer ne confirm kiya", "ग्राहक ने पुष्टि की", "ग्राहकाने पुष्टी केली", "ગ્રાહકે પુષ્ટિ કરી"),
  "records.verify.pending": s("Customer ka jawab baaki", "ग्राहक का जवाब बाकी", "ग्राहकाचे उत्तर बाकी", "ગ્રાહકનો જવાબ બાકી"),
  "records.verify.disputed": s("Customer ne galat bataya: WhatsApp dekhein", "ग्राहक ने गलत बताया: WhatsApp देखें", "ग्राहकाने चूक सांगितली: WhatsApp पहा", "ગ્રાહકે ખોટું કહ્યું: WhatsApp જુઓ"),
  "records.verify.none": s("Lagu nahi", "लागू नहीं", "लागू नाही", "લાગુ નથી"),
  "records.reversed.by": s("Radd hui: dusri entry dekhein", "रद्द हुई: दूसरी एंट्री देखें", "रद्द झाली: दुसरी एंट्री पहा", "રદ થઈ: બીજી એન્ટ્રી જુઓ"),
  "records.reversed.of": s("Is entry ko radd kiya: dekhein", "इस एंट्री को रद्द किया: देखें", "ही एंट्री रद्द केली: पहा", "આ એન્ટ્રી રદ કરી: જુઓ"),
  "records.ledger.limited": s(
    "Sirf pichhli {count} entries dikh rahi hain.",
    "सिर्फ़ पिछली {count} एंट्रियाँ दिख रही हैं।",
    "फक्त मागील {count} एंट्र्या दिसत आहेत.",
    "ફક્ત છેલ્લી {count} એન્ટ્રીઓ દેખાય છે.",
  ),
  "records.empty": s(
    "Abhi koi record nahi. Khata page par pehla entry boliye.",
    "अभी कोई रिकॉर्ड नहीं। खाता पेज पर पहली एंट्री बोलिए।",
    "अजून कोणताही रेकॉर्ड नाही. खाते पेजवर पहिली एंट्री बोला.",
    "હજી કોઈ રેકોર્ડ નથી. ખાતા પેજ પર પહેલી એન્ટ્રી બોલો.",
  ),
  "records.empty.cta": s("Khata par jayein", "खाता पर जाएँ", "खात्यावर जा", "ખાતા પર જાઓ"),

  // --- WhatsApp sub-tab ---
  "records.wa.mock": s("Simulated phone", "Simulated phone", "Simulated phone", "Simulated phone"),
  "records.wa.real": s(
    "WhatsApp (Twilio): sirf padhne ke liye",
    "WhatsApp (Twilio): सिर्फ़ पढ़ने के लिए",
    "WhatsApp (Twilio): फक्त वाचण्यासाठी",
    "WhatsApp (Twilio): ફક્ત વાંચવા માટે",
  ),
  "records.wa.noNumber.real": s(
    "WhatsApp number nahi joda gaya. Is customer ko message undeliverable rahenge (no_number).",
    "WhatsApp नंबर नहीं जोड़ा गया। इस ग्राहक को संदेश नहीं पहुँचेंगे (no_number)।",
    "WhatsApp नंबर जोडलेला नाही. या ग्राहकाला संदेश पोहोचणार नाहीत (no_number).",
    "WhatsApp નંબર ઉમેરાયો નથી. આ ગ્રાહકને સંદેશ પહોંચશે નહીં (no_number).",
  ),
  "records.wa.noNumber.mock": s(
    "WhatsApp number nahi joda gaya. Simulated phone phir bhi messages dikhata hai.",
    "WhatsApp नंबर नहीं जोड़ा गया। Simulated phone फिर भी संदेश दिखाता है।",
    "WhatsApp नंबर जोडलेला नाही. Simulated phone तरीही संदेश दाखवतो.",
    "WhatsApp નંબર ઉમેરાયો નથી. Simulated phone છતાં સંદેશ બતાવે છે.",
  ),
  "records.wa.empty": s(
    "Abhi koi message nahi. Is customer ka udhaar save karein to ek message jayega.",
    "अभी कोई संदेश नहीं। इस ग्राहक का उधार सेव करें तो एक संदेश जाएगा।",
    "अजून कोणताही संदेश नाही. या ग्राहकाचा उधार सेव्ह केल्यावर एक संदेश जाईल.",
    "હજી કોઈ સંદેશ નથી. આ ગ્રાહકનો ઉધાર સેવ કરશો તો એક સંદેશ જશે.",
  ),
  "records.wa.readonly": s(
    "Asli WhatsApp chalu hai: customer apne phone se jawab dega, wo yahan dikhega.",
    "असली WhatsApp चालू है: ग्राहक अपने फ़ोन से जवाब देगा, वह यहाँ दिखेगा।",
    "खरे WhatsApp सुरू आहे: ग्राहक आपल्या फोनवरून उत्तर देईल, ते इथे दिसेल.",
    "અસલી WhatsApp ચાલુ છે: ગ્રાહક પોતાના ફોનથી જવાબ આપશે, તે અહીં દેખાશે.",
  ),
  "records.wa.simulated": s("simulated", "सिम्युलेटेड", "सिम्युलेटेड", "સિમ્યુલેટેડ"),
  "records.wa.reply.label": s(
    "Simulated phone: customer ka jawab",
    "Simulated phone: ग्राहक का जवाब",
    "Simulated phone: ग्राहकाचे उत्तर",
    "Simulated phone: ગ્રાહકનો જવાબ",
  ),
  "records.wa.reply.placeholder": s(
    "Jaise: OK / Galat hai / Mera kitna baaki hai",
    "जैसे: OK / Galat hai / Mera kitna baaki hai",
    "उदा.: OK / Galat hai / Mera kitna baaki hai",
    "જેમ કે: OK / Galat hai / Mera kitna baaki hai",
  ),
  "records.wa.chip.ok": s("OK", "OK", "OK", "OK"),
  "records.wa.chip.galat": s("Galat hai", "Galat hai", "Galat hai", "Galat hai"),
  "records.wa.reply.send": s("Bhejein", "भेजें", "पाठवा", "મોકલો"),
  "records.wa.reply.sending": s("Bhej rahe hain…", "भेज रहे हैं…", "पाठवत आहे…", "મોકલી રહ્યા છીએ…"),
  "records.wa.kind.confirmation": s("Confirmation", "पुष्टि", "पुष्टी", "પુષ્ટિ"),
  "records.wa.kind.correction": s("Sudhaar", "सुधार", "दुरुस्ती", "સુધારો"),
  "records.wa.kind.balance_reply": s("Baaki ka jawab", "बाकी का जवाब", "बाकीचे उत्तर", "બાકીનો જવાબ"),
  "records.wa.kind.dispute_ack": s("Aapki baat note ki", "आपकी बात नोट की", "तुमचे म्हणणे नोंदवले", "તમારી વાત નોંધી"),
  "records.wa.kind.default_reply": s("Jawab", "जवाब", "उत्तर", "જવાબ"),
  "records.wa.kind.reminder": s("Reminder", "रिमाइंडर", "रिमाइंडर", "રિમાઇન્ડર"),
  "records.wa.kind.other": s("Message", "संदेश", "संदेश", "સંદેશ"),
  "records.wa.label.confirm": s("Confirm kiya", "पुष्टि की", "पुष्टी केली", "પુષ્ટિ કરી"),
  "records.wa.label.dispute": s("Galat bataya", "गलत बताया", "चूक सांगितली", "ખોટું કહ્યું"),
  "records.wa.label.balance_query": s("Baaki poocha", "बाकी पूछा", "बाकी विचारले", "બાકી પૂછ્યું"),
  "records.wa.label.other": s("Aur kuch", "और कुछ", "इतर", "બીજું કંઈ"),
  "records.wa.label.reply": s("Jawab", "जवाब", "उत्तर", "જવાબ"),
  "records.status.queued": s("queue mein", "कतार में", "रांगेत", "કતારમાં"),
  "records.status.sent": s("bheja gaya", "भेजा गया", "पाठवले", "મોકલ્યું"),
  "records.status.delivered": s("pahunch gaya", "पहुँच गया", "पोहोचले", "પહોંચ્યું"),
  "records.status.undeliverable": s("pahunch nahi sakta", "पहुँच नहीं सकता", "पोहोचू शकत नाही", "પહોંચી શકે નહીં"),
  "records.status.failed": s("fail hua", "फ़ेल हुआ", "अयशस्वी", "નિષ્ફળ"),
  "records.status.reason": s("wajah: {reason}", "वजह: {reason}", "कारण: {reason}", "કારણ: {reason}"),

  // --- Reminders sub-tab ---
  "records.rem.empty": s(
    "Is customer ke liye abhi koi reminder nahi.",
    "इस ग्राहक के लिए अभी कोई रिमाइंडर नहीं।",
    "या ग्राहकासाठी अजून कोणताही रिमाइंडर नाही.",
    "આ ગ્રાહક માટે હજી કોઈ રિમાઇન્ડર નથી.",
  ),
  "records.rem.col.due": s("Due tarikh", "देय तारीख", "देय तारीख", "દેય તારીખ"),
  "records.rem.col.tone": s("Andaaz", "अंदाज़", "सूर", "અંદાજ"),
  "records.rem.col.status": s("Sthiti", "स्थिति", "स्थिती", "સ્થિતિ"),
  "records.rem.col.sent": s("Bheja", "भेजा", "पाठवले", "મોકલ્યું"),
  "records.rem.col.reason": s("Wajah", "वजह", "कारण", "કારણ"),
  "records.rem.note": s(
    "Sthiti wahi hai jo system batata hai.",
    "स्थिति वही है जो सिस्टम बताता है।",
    "स्थिती तीच आहे जी सिस्टम सांगते.",
    "સ્થિતિ એ જ છે જે સિસ્ટમ કહે છે.",
  ),

  // --- history not available (404 or error) ---
  "records.unavailable": s(
    "History abhi available nahi hai.",
    "हिस्ट्री अभी उपलब्ध नहीं है।",
    "हिस्ट्री अजून उपलब्ध नाही.",
    "હિસ્ટ્રી હજી ઉપલબ્ધ નથી.",
  ),
  "records.unavailable.detail": s(
    "Baad mein dobara dekhein.",
    "बाद में दोबारा देखें।",
    "नंतर पुन्हा पहा.",
    "પછી ફરી જુઓ.",
  ),

  // --- Naam sub-tab ---
  "records.naam.intro": s(
    "Ye wo naam hain jo bolne par is customer ke liye yaad rakhe gaye hain. Hata denge to dobara poocha jayega.",
    "ये वे नाम हैं जो बोलने पर इस ग्राहक के लिए याद रखे गए हैं। हटा देंगे तो दोबारा पूछा जाएगा।",
    "ही ती नावे आहेत जी बोलल्यावर या ग्राहकासाठी लक्षात ठेवली आहेत. काढल्यास पुन्हा विचारले जाईल.",
    "આ એ નામો છે જે બોલવાથી આ ગ્રાહક માટે યાદ રાખ્યા છે. કાઢી નાખશો તો ફરી પૂછાશે.",
  ),
  "records.naam.empty": s("Abhi koi naam yaad nahi.", "अभी कोई नाम याद नहीं।", "अजून कोणतेही नाव लक्षात नाही.", "હજી કોઈ નામ યાદ નથી."),
  "records.naam.label": s("Naya naam jodein", "नया नाम जोड़ें", "नवे नाव जोडा", "નવું નામ ઉમેરો"),
  "records.naam.placeholder": s("Jaise: Sharma kaka", "जैसे: शर्मा काका", "उदा.: शर्मा काका", "જેમ કે: શર્મા કાકા"),
  "records.naam.add": s("Jodein", "जोड़ें", "जोडा", "ઉમેરો"),
  "records.naam.adding": s("Jod rahe hain…", "जोड़ रहे हैं…", "जोडत आहे…", "ઉમેરી રહ્યા છીએ…"),
  "records.naam.remove": s("Hatayein", "हटाएँ", "काढा", "હટાવો"),
  "records.naam.removing": s("Hata rahe hain…", "हटा रहे हैं…", "काढत आहे…", "હટાવી રહ્યા છીએ…"),
  "records.naam.forget": s("“{alias}” ko bhool jayein", "“{alias}” को भूल जाएँ", "“{alias}” विसरा", "“{alias}” ભૂલી જાઓ"),
  "records.naam.source.clarification": s("poochne par yaad rakha", "पूछने पर याद रखा", "विचारल्यावर लक्षात ठेवले", "પૂછવા પર યાદ રાખ્યું"),
  "records.naam.source.manual": s("haath se joda", "हाथ से जोड़ा", "हाताने जोडले", "હાથથી ઉમેર્યું"),

  // --- Baatcheet tab ---
  "records.bt.today": s("Aaj", "आज", "आज", "આજ"),
  "records.bt.yesterday": s("Kal", "कल", "काल", "ગઈકાલ"),
  "records.bt.search": s("Baatcheet mein khojein", "बातचीत में खोजें", "संवादात शोधा", "વાતચીતમાં શોધો"),
  "records.bt.from": s("Se tarikh", "से तारीख", "पासून तारीख", "થી તારીખ"),
  "records.bt.to": s("Tak tarikh", "तक तारीख", "पर्यंत तारीख", "સુધી તારીખ"),
  "records.bt.customer": s("Customer", "ग्राहक", "ग्राहक", "ગ્રાહક"),
  "records.bt.customer.all": s("Sab customers", "सब ग्राहक", "सर्व ग्राहक", "બધા ગ્રાહકો"),
  "records.bt.type": s("Kism", "किस्म", "प्रकार", "પ્રકાર"),
  "records.bt.type.all": s("Sab kism", "सब किस्म", "सर्व प्रकार", "બધા પ્રકાર"),
  "records.bt.type.udhaar": s("Udhaar", "उधार", "उधार", "ઉધાર"),
  "records.bt.type.payment": s("Jama", "जमा", "जमा", "જમા"),
  "records.bt.type.query": s("Poochh-taachh", "पूछताछ", "चौकशी", "પૂછપરછ"),
  "records.bt.type.reminder": s("Reminder", "रिमाइंडर", "रिमाइंडर", "રિમાઇન્ડર"),
  "records.bt.type.undo": s("Undo", "वापस लें", "मागे घ्या", "પાછું લો"),
  "records.bt.type.other": s("Aur", "अन्य", "इतर", "અન્ય"),
  "records.bt.empty": s(
    "Koi baatcheet nahi mili.",
    "कोई बातचीत नहीं मिली।",
    "कोणताही संवाद सापडला नाही.",
    "કોઈ વાતચીત મળી નથી.",
  ),
  "records.bt.more": s("Aur dikhayein", "और दिखाएँ", "आणखी दाखवा", "વધુ બતાવો"),
  "records.bt.loadingMore": s("Aur la rahe hain…", "और ला रहे हैं…", "आणखी आणत आहे…", "વધુ લાવી રહ્યા છીએ…"),
  "records.bt.you": s("Aapne kaha", "आपने कहा", "तुम्ही म्हणालात", "તમે કહ્યું"),
  "records.bt.reply": s("Jawab", "जवाब", "उत्तर", "જવાબ"),
  "records.bt.voice": s("awaaz se", "आवाज़ से", "आवाजाने", "અવાજથી"),
  "records.bt.text": s("likh kar", "लिखकर", "लिहून", "લખીને"),
  "records.bt.openEntry": s("Khata mein dekhein", "खाते में देखें", "खात्यात पहा", "ખાતામાં જુઓ"),
};

"""Word checks (emergency, yes, language) and fixed messages. No LLM here."""
import re
from datetime import date, datetime

from app.rules import DAYS_FROM_TODAY, DOCTORS, WEEKDAYS

NO = r"(nahi|nahin|nai|nhi|ni)"
IN = r"(mein|mai|main|me|m)"
MORE = r"(\w+ ){0,4}"  # room for words like "bohat zyada" in between
EMERGENCY = [re.compile(p) for p in (
    # English
    r"chest (\w+ ){0,2}(pain|hurt|tight)", r"pain (in|on) (\w+ )?chest", r"heart attack",
    r"(cant|cannot|can not|unable to|not able to|hard to) breathe?\b", r"(trouble|difficulty|problems?) (in |with )?breathing", r"(difficult|struggling|struggles) to breathe",
    r"not breathing", r"(heavy|severe|too much) bleeding", r"bleeding (\w+ )?(heavily|badly|a lot|wont stop)",
    r"unconscious",
    # Roman Urdu
    rf"(see?n|chh?at)\w* {IN} {MORE}dard", r"dil ka daura",
    rf"\b(se+n(a|e|ay)|sina) {MORE}(dard|dukh|takleef|jalan)",  # "sena maa dard": any word may stand for "mein"
    rf"sa+ns (\w+ )?(\w+ )?(\w+ )?{NO}\b", rf"sa+ns (\w+ )?{IN} {MORE}(mushkil|masla|takleef|dikkat|problem)",
    r"(bohat|bahut|boht|bht|zyada|ziada) (\w+ )?kho+n", r"kho+n (\w+ )?(beh|bah)\b",
    rf"kho+n (\w+ )?{NO} ruk", r"kho+n (\w+ )?(bohat|bahut|boht|bht|zyada|ziada)", r"be ?hosh",
    # Urdu
    r"(سینے|سینہ|چھاتی) میں (\w+ ){0,4}درد", r"دل کا دورہ", r"سانس (\w+ )?(\w+ )?(\w+ )?نہیں",
    r"سانس (\w+ )?میں (\w+ ){0,4}(مشکل|دشواری|تکلیف|دقت|مسئلہ)", r"(بہت|زیادہ) (\w+ )?خون", r"خون (\w+ )?بہہ",
    r"خون (\w+ )?(بہت|زیادہ)", r"خون (\w+ )?نہیں رک", r"بے ?ہوش",
    # English words in Urdu letters, as Whisper writes them
    r"(چیسٹ|چیست|چسٹ) (\w+ )?(پین|درد)", r"ہارٹ ?(اٹیک|ایٹیک)", r"(ہیوی|بہت|زیادہ) بلیڈنگ",
    r"(کانٹ|کینٹ|ناٹ) بری[تد]ھ?",
)]

YES = {"yes", "y", "yes please", "yeah", "yep", "ok", "okay", "confirm", "confirmed", "sure",
       "haan", "han", "haan ji", "han ji", "ji", "jee", "ji haan", "ji han", "jee haan",
       "theek hai", "thik hai", "theek", "kar dein", "kar dain", "haan kar dein", "ji kar dein",
       "ہاں", "جی", "جی ہاں", "ہاں جی", "ٹھیک ہے", "ٹھیک", "کر دیں", "ہاں کر دیں", "جی کر دیں",
       "haan please", "یس", "یس پلیز", "ہاں پلیز", "اوکے"}
CLEAR_NO = {"no", "nope", "no thanks", "no thank you", "nahi", "nahin", "nai", "ji nahi", "ji nahin",
            "نہیں", "نہ", "نا", "نو", "جی نہیں"}
# A short reply with one of these is a new detail, like "kal" or "6 baje", and not a badly heard yes.
DETAIL = re.compile(r"\d|\b(baje|bajay|am|pm|cancel|change|doctor|dr|بجے|کینسل|ڈاکٹر)\b")
KNOWN_WORDS = {*DAYS_FROM_TODAY, *WEEKDAYS, *(w for d in DOCTORS.values() for w in d["name"].lower().split())}

ROMAN_URDU = set("hai hain ka ki ke ko se kal aaj parson chahiye chahye mujhe muje mera meri kya kab kitni "
                 "kitna baje haan nahi nahin kar dein karna karwana karni aap mein theek shukriya salam "
                 "kahan kaun kon bohat dard".split())
# 'appointment', 'book' and 'cancel' are left out: Urdu speakers use them too.
ENGLISH = set("the is are i my me you what when where how can could please want need with for "
              "tomorrow today on at hello hi thanks".split())


def normalise(text: str) -> str:
    text = re.sub(r"['’‘`]", "", text.lower())
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def is_emergency(text: str) -> bool:
    clean = normalise(text)
    return any(p.search(clean) for p in EMERGENCY)


# Hindi script, or two drafts stuck together like "kya hai?Aap kis"
MESSY = re.compile(r"[\u0900-\u097F]|[?!؟۔][^\W\d_]|(?<!Dr)(?<=[a-z])\.[A-Z]")


def is_messy(reply: str) -> bool:
    return bool(MESSY.search(reply))


def is_yes(text: str) -> bool:
    """The whole reply must be a yes. 'haan but 6 baje' is not a yes."""
    return normalise(text) in YES


def is_no(text: str) -> bool:
    return normalise(text) in CLEAR_NO


def is_unclear(text: str) -> bool:
    """One or two words that are not a yes, a no or a new detail, like "Ha!" for "haan"."""
    clean = normalise(text)
    words = clean.split()
    return (len(words) <= 2 and not is_yes(text) and not is_no(text) and not is_emergency(text)
            and not DETAIL.search(clean) and not KNOWN_WORDS & {clean, *words})


def detect_language(text: str, previous: str = "en") -> str:
    if re.search(r"[؀-ۿ]", text):
        return "ur"
    words = set(normalise(text).split())
    roman, english = len(words & ROMAN_URDU), len(words & ENGLISH)
    if roman == english:
        return previous  # e.g. "5" or "ok": keep the language we had
    return "roman" if roman > english else "en"


MESSAGES = {
    "emergency": {
        "en": "This may be an emergency. Please call 1122 now or go to the nearest hospital.",
        "roman": "Yeh emergency ho sakti hai. Foran 1122 par call karein ya qareebi hospital jayein.",
        "ur": "یہ ایمرجنسی ہو سکتی ہے۔ فوراً 1122 پر کال کریں یا قریبی ہسپتال جائیں۔"},
    "failure": {
        "en": "Sorry, I'm having a problem right now. Please try again in a few minutes or call {phone}.",
        "roman": "Maazrat, abhi system mein masla hai. Thori dair baad koshish karein ya {phone} par call karein.",
        "ur": "معذرت، ابھی سسٹم میں مسئلہ ہے۔ تھوڑی دیر بعد کوشش کریں یا {phone} پر کال کریں۔"},
    "limit": {
        "en": "Our chat has reached its limit for today. Please call {phone} or write again tomorrow.",
        "roman": "Aaj ke liye hamari chat ki limit poori ho gayi hai. {phone} par call karein ya kal dobara likhein.",
        "ur": "آج کے لیے ہماری چیٹ کی حد پوری ہو گئی ہے۔ {phone} پر کال کریں یا کل دوبارہ لکھیں۔"},
    "text_only": {
        "en": "Sorry, I can only understand text messages and voice notes.",
        "roman": "Maazrat, main sirf text message aur voice note samajh sakta hoon.",
        "ur": "معذرت، میں صرف ٹیکسٹ میسج اور وائس نوٹ سمجھ سکتا ہوں۔"},
    "voice_failed": {
        "en": "Sorry, I couldn't understand the voice note. Please type your message.",
        "roman": "Maazrat, voice note samajh nahi aaya. Apna message likh kar bhej dein.",
        "ur": "معذرت، وائس نوٹ سمجھ نہیں آیا۔ اپنا پیغام لکھ کر بھیج دیں۔"},
    "unclear_yes": {
        "en": "Sorry, I didn't catch that. Nothing has changed yet. Please type yes or no.",
        "roman": "Maazrat, jawab samajh nahi aaya. Abhi kuch nahi badla. 'haan' ya 'nahi' likh dein.",
        "ur": "معذرت، جواب سمجھ نہیں آیا۔ ابھی کچھ نہیں بدلا۔ 'ہاں' یا 'نہیں' لکھ دیں۔"},
    "no_speech": {
        "en": "I couldn't hear anyone in the voice note. Please send it again or type your message.",
        "roman": "Voice note mein awaz sunai nahi di. Dobara bhejein ya apna message likh dein.",
        "ur": "وائس نوٹ میں آواز سنائی نہیں دی۔ دوبارہ بھیجیں یا اپنا پیغام لکھ دیں۔"},
    "voice_too_long": {
        "en": "Please send a voice note of up to 60 seconds, or type your message.",
        "roman": "60 second tak ka voice note bhejein, ya apna message likh dein.",
        "ur": "60 سیکنڈ تک کا وائس نوٹ بھیجیں، یا اپنا پیغام لکھ دیں۔"},
    "unsure": {
        "en": "Sorry, I didn't understand, or it's something I can't help with. I can answer clinic questions and book or cancel appointments. Could you say it another way?",
        "roman": "Maazrat, main samajh nahi saka ya is mein madad nahi kar sakta. Main clinic ki maloomat de sakta hoon aur appointment book ya cancel kar sakta hoon. Dobara bata dein?",
        "ur": "معذرت، میں سمجھ نہیں سکا یا اس میں مدد نہیں کر سکتا۔ میں کلینک کی معلومات دے سکتا ہوں اور اپائنٹمنٹ بک یا کینسل کر سکتا ہوں۔ دوبارہ بتا دیں؟"},
    "medical_advice": {
        "en": "I can't give medical advice, but I can book you an appointment with a doctor. Would you like that?",
        "roman": "Main medical mashwara nahi de sakta, lekin doctor ki appointment book kar sakta hoon. Kya book karni hai?",
        "ur": "میں طبی مشورہ نہیں دے سکتا، لیکن ڈاکٹر کی اپائنٹمنٹ بک کر سکتا ہوں۔ کیا بک کرنی ہے؟"},
    "other_patients": {
        "en": "I can't share other patients' information. I can only tell you about your own bookings.",
        "roman": "Main doosre mareezon ki maloomat nahi de sakta. Sirf aap ki apni booking ke baare mein bata sakta hoon.",
        "ur": "میں دوسرے مریضوں کی معلومات نہیں دے سکتا۔ صرف آپ کی اپنی بکنگ کے بارے میں بتا سکتا ہوں۔"},
    "handoff": {
        "en": "I've asked our staff to help you. They will contact you. You can also call {phone}.",
        "roman": "Maine staff ko bata diya hai, woh aap se rabta karein ge. Aap {phone} par call bhi kar sakte hain.",
        "ur": "میں نے عملے کو بتا دیا ہے، وہ آپ سے رابطہ کریں گے۔ آپ {phone} پر کال بھی کر سکتے ہیں۔"},
    "confirm_book": {
        "en": "Book {doctor} on {when} for {name}? Reply yes to confirm.",
        "roman": "{doctor}, {when}, naam {name}. Book kar doon? Confirm ke liye 'haan' likhein.",
        "ur": "{doctor}، {when}، نام {name}۔ بک کر دوں؟ تصدیق کے لیے 'ہاں' لکھیں۔"},
    "confirm_cancel": {
        "en": "Cancel booking #{id} with {doctor} on {when}? Reply yes to confirm.",
        "roman": "Booking #{id}, {doctor}, {when}. Cancel kar doon? Confirm ke liye 'haan' likhein.",
        "ur": "بکنگ #{id}، {doctor}، {when}۔ کینسل کر دوں؟ تصدیق کے لیے 'ہاں' لکھیں۔"},
    "confirm_move": {
        "en": "Booking #{id}, {doctor}. Old time: {old}. New time: {when}. Move it? Reply yes to confirm.",
        "roman": "Booking #{id}, {doctor}. Purana waqt: {old}. Naya waqt: {when}. Tabdeel kar doon? Confirm ke liye 'haan' likhein.",
        "ur": "بکنگ #{id}، {doctor}۔ پرانا وقت: {old}۔ نیا وقت: {when}۔ تبدیل کر دوں؟ تصدیق کے لیے 'ہاں' لکھیں۔"},
    "done_book": {
        "en": "Booked. {doctor}, {when}, for {name}. Your booking number is {id}.",
        "roman": "Book ho gayi. {doctor}, {when}, naam {name}. Booking number {id} hai.",
        "ur": "بک ہو گئی۔ {doctor}، {when}، نام {name}۔ بکنگ نمبر {id} ہے۔"},
    "done_cancel": {
        "en": "Cancelled. Booking #{id} with {doctor} on {when}.",
        "roman": "Cancel ho gayi. Booking #{id}, {doctor}, {when}.",
        "ur": "کینسل ہو گئی۔ بکنگ #{id}، {doctor}، {when}۔"},
    "staff_cancelled": {
        "en": "Sorry, the clinic had to cancel your appointment. Booking #{id}, {doctor}, {when}. Reply here to book another time.",
        "roman": "Maazrat, clinic ko aap ki appointment cancel karni pari. Booking #{id}, {doctor}, {when}. Naya waqt lene ke liye yahin jawab dein.",
        "ur": "معذرت، کلینک کو آپ کی اپائنٹمنٹ کینسل کرنی پڑی۔ بکنگ #{id}، {doctor}، {when}۔ نیا وقت لینے کے لیے یہیں جواب دیں۔"},
    "done_move": {
        "en": "Moved. Booking #{id} with {doctor} is now on {when}.",
        "roman": "Tabdeel ho gayi. Booking #{id}, {doctor}, naya waqt {when}.",
        "ur": "تبدیل ہو گئی۔ بکنگ #{id}، {doctor}، نیا وقت {when}۔"},
}

URDU_DAYS = ["پیر", "منگل", "بدھ", "جمعرات", "جمعہ", "ہفتہ", "اتوار"]
URDU_MONTHS = ["جنوری", "فروری", "مارچ", "اپریل", "مئی", "جون", "جولائی", "اگست", "ستمبر",
               "اکتوبر", "نومبر", "دسمبر"]


def say(key: str, language: str, **values) -> str:
    return MESSAGES[key][language].format(**values)


def format_when(day: str, time: str, language: str) -> str:
    d = date.fromisoformat(day)
    clock = datetime.strptime(time, "%H:%M").strftime("%I:%M %p").lstrip("0")
    if language == "ur":
        return f"{URDU_DAYS[d.weekday()]} {d.day} {URDU_MONTHS[d.month - 1]}، {clock}"
    return f"{d:%A} {d.day} {d:%B}, {clock}"

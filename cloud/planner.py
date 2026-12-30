"""Local, deterministic proposals. No network access or tool execution."""
import re
from ad_service import captions

CALCULATORS = {
    "الخصم": "حاسبة الخصم | السعر | نسبة الخصم | x*(1-y/100)",
    "مساحة المستطيل": "مساحة المستطيل | الطول | العرض | x*y",
    "محيط المستطيل": "محيط المستطيل | الطول | العرض | 2*(x+y)",
    "السعر مع الضريبة": "السعر مع الضريبة | السعر | نسبة الضريبة | x*(1+y/100)",
    "المتوسط": "متوسط عددين | العدد الأول | العدد الثاني | (x+y)/2",
}
PREFIX = re.compile(r"^(?:(?:بدي|أريد|اريد|ممكن|لو سمحت|أنشئ|انشئ|اعمل|إعمل|اعملي|اعمللي|صمم|صمّم|سوي|سويلي|سوّي|لي|مشروع|برنامج|تطبيق) +){0,8}")


def propose(text):
    if len(text)>400 or not text.isprintable():
        return None
    request = PREFIX.sub("", " ".join(text.split())).rstrip(".")
    if request in ("حاسبة","صور","صورة","فيديو إعلاني","فيديو اعلاني"):
        return "clarify", "أضف موضوع الطلب، مثل حاسبة الخصم أو ثلاث صور عن البحر أو فيديو إعلاني لمقهى."
    match = re.fullmatch(r"حاسبة (.+)", request)
    if match:
        name = match[1]
        spec = CALCULATORS.get(name) or CALCULATORS.get("ال"+name)
        if spec:
            return "calculator", spec
        return "clarify", "أي حاسبة تريد؟ أدعم الخصم ومساحة المستطيل ومحيطه والسعر مع الضريبة ومتوسط عددين."
    if request.startswith("صورة "):
        return "images", request[5:]
    match = re.fullmatch(r"(?:(?:3|٣|ثلاث|ثلاثة) )?صور (?:مختلفة )?(?:عن |لـ |ل )?(.+)",request)
    if match:
        if match[1] in (".",".."):
            return "clarify", "ما موضوع الصور؟"
        return "images", match[1]
    match = re.fullmatch(r"(?:فيديو (?:إعلاني|اعلاني)|إعلان فيديو|اعلان فيديو) (?:عربي )?(?:(?:مدته )?(?:30|٣٠) ثانية )?(?:عن |لـ? ?)(.+)",request)
    if match:
        subject = match[1].strip()
        if not re.fullmatch(r"[ء-غف-ي ]{2,24}", subject) or "ثانية" in subject:
            return "clarify", "اكتب موضوعاً عربياً قصيراً، مثلاً اعملي فيديو إعلاني لمقهى على البحر. المدة المتاحة ٣٠ ثانية."
        lines = subject+" | اكتشف التفاصيل | تواصل معنا اليوم"
        captions(lines)
        visual = {
            "رحلات بحرية": "A white sailing yacht on turquoise sea at sunset, scenic travel photography, wide shot, no people, no text",
            "مقهى": "A ceramic cup of coffee on a wooden cafe table in warm morning light, no people, no text",
            "مقهى على البحر": "A cup of coffee on a cafe terrace overlooking the sea, morning sunlight, no people, no text",
        }.get(subject, subject+"، تصوير إعلاني، ضوء طبيعي، بدون كتابة")
        return "campaign", visual+"\n"+lines
    return None

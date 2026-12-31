"""Local, deterministic proposals. No network access or tool execution."""
import re
import invoice
from ad_service import captions
from scene_check import TEMPLATES, IMAGE_PLANS

CALCULATORS = {
    "الخصم": "حاسبة الخصم | السعر | نسبة الخصم | x*(1-y/100)",
    "مساحة المستطيل": "مساحة المستطيل | الطول | العرض | x*y",
    "محيط المستطيل": "محيط المستطيل | الطول | العرض | 2*(x+y)",
    "السعر مع الضريبة": "السعر مع الضريبة | السعر | نسبة الضريبة | x*(1+y/100)",
    "المتوسط": "متوسط عددين | العدد الأول | العدد الثاني | (x+y)/2",
}
PREFIX = re.compile(r"^(?:(?:بدي|أريد|اريد|ممكن|لو سمحت|أنشئ|انشئ|اعمل|إعمل|اعملي|اعمللي|صمم|صمّم|سوي|سويلي|سوّي|لي|مشروع|برنامج|تطبيق) +){0,8}")


OPERATIONS = {
    "زائد": "x+y", "ناقص": "x-y", "ضرب": "x*y", "في": "x*y",
    "تقسيم": "x/y", "مقسوم على": "x/y", "مقسومة على": "x/y",
}
SEPARATOR = re.compile(r" (تساوي|يساوي|من|=) ")
OPERATOR = re.compile(r" (" + "|".join(OPERATIONS) + r") ")


def custom_calculator(name):
    # Only emit a fixed expression. Never translate a free-form suffix into code.
    parts = SEPARATOR.split(name)
    if len(parts) != 3:
        return None
    title, _, formula = parts
    terms = OPERATOR.split(formula)
    if len(terms) != 3:
        return None
    first, operation, second = terms
    labels = ("حاسبة " + title, first, second)
    if first == second or any(not re.fullmatch(r"[ء-غف-ي ]{1,28}", label) for label in labels):
        return None
    if any(set(label.split()) & {"ثم","بعد","قبل","و","أو","او","بالمئة","بالمائة","نسبة","ناقص","زائد","ضرب","تقسيم","مقسوم","مقسومة"}
           for label in (first, second)):
        return None
    return " | ".join((*labels, OPERATIONS[operation]))


def propose(text):
    if len(text)>400 or not text.isprintable():
        return None
    request = PREFIX.sub("", " ".join(text.split())).rstrip(".")
    proposal = invoice.propose(request)
    if proposal:
        return proposal
    if request in ("حاسبة","صور","صورة","فيديو إعلاني","فيديو اعلاني"):
        return "clarify", "أضف موضوع الطلب، مثل حاسبة الخصم أو ثلاث صور عن البحر أو فيديو إعلاني لمقهى."
    match = re.fullmatch(r"حاسبة (.+)", request)
    if match:
        name = match[1]
        spec = CALCULATORS.get(name) or CALCULATORS.get("ال"+name) or custom_calculator(name)
        if spec:
            return "calculator", spec
        return "clarify", "ما اسم الحاسبة وكيف أحسب النتيجة؟ مثال «حاسبة الربح تساوي سعر البيع ناقص سعر الشراء». استخدم مدخلين وعملية واحدة من زائد وناقص وضرب وتقسيم."
    if request.startswith("صورة "):
        return "images", request[5:]
    match = re.fullmatch(r"(?:(?:3|٣|ثلاث|ثلاثة) )?صور (?:مختلفة )?(?:عن |لـ |ل )?(.+)",request)
    if match:
        if match[1] in (".",".."):
            return "clarify", "ما موضوع الصور؟"
        description = match[1]
        if description in IMAGE_PLANS:
            return "images", IMAGE_PLANS[description][1]
        return "images", description
    match = re.fullmatch(r"(?:فيديو (?:إعلاني|اعلاني)|إعلان فيديو|اعلان فيديو) (?:عربي )?(?:(?:مدته )?(?:30|٣٠) ثانية )?(?:عن |لـ? ?)(.+)",request)
    if match:
        subject, delimiter, custom = match[1].partition("|")
        subject = subject.strip()
        if not re.fullmatch(r"[ء-غف-ي ]{2,24}", subject) or "ثانية" in subject:
            return "clarify", "اكتب موضوعاً عربياً قصيراً، مثلاً اعملي فيديو إعلاني لمقهى على البحر. المدة المتاحة ٣٠ ثانية."
        if subject not in TEMPLATES:
            return "clarify", "أستطيع التحقق تلقائياً من مشاهد هذه الإعلانات فقط. اختر " + "، ".join(TEMPLATES) + " أو اختر صورك يدوياً من السجل."
        lines = subject+" | اكتشف التفاصيل | تواصل معنا اليوم"
        if delimiter:
            try:
                lines = " | ".join(captions(subject + "|" + custom))
            except ValueError:
                return "clarify", "أضف عبارتين عربيتين تفصل بينهما | بطول 24 حرفاً لكل عبارة كحد أقصى."
        captions(lines)
        return "campaign", TEMPLATES[subject][1]+"\n"+lines
    return None

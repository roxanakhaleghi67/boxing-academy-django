"""AI assistant = local LLM + RAG over the site's own content.

Flow: retrieve the most relevant passages (RAG), then ask the local model to
answer grounded ONLY in those passages. If the model is unavailable, fall back
to a short extractive answer, and finally to the canned replies, so the widget
always answers. No external API and no per-call cost.
"""
from django.conf import settings

from .llm import generate
from .rag import get_index

SYSTEM = (
    "تو «دستیار آکادمی بوکس خالقی» هستی. فقط و فقط بر پایهٔ «متن مرجع» پاسخ بده. "
    "اگر پاسخ در متن مرجع نبود، صادقانه بگو که در اطلاعات آکادمی نیست و کوتاه راهنمایی کن. "
    "پاسخ را کوتاه، دقیق و فارسی بنویس و از حاشیه‌روی پرهیز کن."
)

RULES = [
    (("ثبت نام", "ثبت‌نام", "عضویت"), "برای ثبت‌نام از دکمهٔ «ثبت‌نام» بالای سایت یا بخش «کلاس‌ها و ثبت‌نام» استفاده کنید."),
    (("قوانین", "داوری", "مستندات"), "قوانین داوری و مقررات باشگاه در بخش «مستندات» در دسترس است."),
    (("انتقاد", "پیشنهاد", "بازخورد"), "از بخش «انتقاد و پیشنهاد» می‌توانید پیام‌تان را ثبت کنید."),
]
FALLBACK = (
    "این بخش با هوش مصنوعی محلی (LLM + RAG) کار می‌کند؛ الان مدل در دسترس نیست. "
    "می‌توانید دربارهٔ ترم‌ها، تست‌ها، تمرین، تغذیه، کلاس‌ها، رکورد المپیک و فروشگاه بپرسید یا با مربی تماس بگیرید."
)


def _canned(text):
    for keys, reply in RULES:
        if any(k in text for k in keys):
            return reply
    return FALLBACK


def _extractive(passages):
    if not passages:
        return None
    top = passages[0]
    body = top["text"].strip().replace("\n", " ")
    snippet = body[:280].rsplit(" ", 1)[0]
    return f"بر پایهٔ «{top['title']}»: {snippet}…"


def answer(text):
    text = (text or "").strip()
    if not text:
        return FALLBACK
    passages = get_index().retrieve(text, k=getattr(settings, "AI_RAG_TOPK", 4))
    context = "\n\n".join(f"[{p['title']}]\n{p['text'][:700]}" for p in passages)
    if context:
        user = f"متن مرجع:\n{context}\n\nسؤال کاربر: {text}\n\nپاسخ:"
        out = generate(SYSTEM, user, timeout=getattr(settings, "AI_CHAT_TIMEOUT", 8))
        if out:
            return out
        ex = _extractive(passages)
        if ex:
            return ex
    return _canned(text)

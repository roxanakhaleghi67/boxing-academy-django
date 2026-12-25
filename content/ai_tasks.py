"""کارهای هوش مصنوعی محتوا: ترجمهٔ کامل فارسی و تحلیل و نتیجه‌گیری.

همه‌چیز با مدل محلی (Ollama) انجام می‌شود؛ هیچ سرویس بیرونی و هیچ هزینه‌ای
ندارد. چون مدل محلی کند است، کار در یک نخ پس‌زمینه اجرا می‌شود و وضعیتش در
دیتابیس ذخیره می‌شود تا صفحه بتواند نتیجه را بعداً نشان دهد.

قاعده‌های مهم:
- متن بلند تکه‌تکه ترجمه می‌شود (مدل محلی متن کوتاه را دقیق‌تر ترجمه می‌کند).
- تحلیلگر فقط از متن خودِ مطلب استفاده می‌کند و اجازه ندارد عدد یا واقعیت
  تازه بسازد؛ اگر چیزی در متن نبود، همان را می‌گوید.
- در هر لحظه فقط یک کار روی مدل اجرا می‌شود (قفل سراسری) تا حافظهٔ سرور
  با تکه‌تکه‌شدن مدل پر نشود.
"""
import re
import threading

from django.db import close_old_connections

from .mt import numbers_kept

_LOCK = threading.Lock()
CHUNK = 1100
MAX_CHARS = 14000

TRANSLATE_SYSTEM = (
    "تو یک مترجم فارسی دقیق هستی. متن انگلیسی داده‌شده را به فارسی روان و "
    "روزنامه‌ای ترجمه کن. قواعد: عددها، نام‌ها، واحدها و نقل‌قول‌ها را "
    "دست‌نخورده نگه دار. چیزی اضافه یا کم نکن. فقط ترجمه را بنویس و هیچ "
    "توضیح یا مقدمه‌ای اضافه نکن."
)

ANALYSE_SYSTEM = (
    "تو تحلیلگر ارشد بوکس در آکادمی خالقی هستی و بر پایهٔ روش سرمربی باشگاه "
    "حرف می‌زنی. فقط از متن داده‌شده تحلیل کن؛ اگر چیزی در متن نبود بگو «در "
    "متن مطلب نبود». هیچ عدد، نام یا واقعیت تازه‌ای از خودت نساز. خروجی را "
    "دقیقاً در این چهار بخش بنویس و برای هر بخش یک خط تیتر بگذار:\n"
    "چکیده: دو تا سه خط، دقیقاً بگو موضوع چیست و چه نتیجه‌ای دارد.\n"
    "نکات کلیدی: سه تا پنج خط، هر خط با «- ».\n"
    "تحلیل: چهار تا شش خط، دلیل‌ها و پیامدها.\n"
    "نتیجه‌گیری برای ورزشکار: دو تا چهار خط، کار عملی که بوکسور یا مربی "
    "می‌تواند انجام دهد.\n"
    "از نشانه‌های مارک‌داون مثل **، # و جدول استفاده نکن."
)


def clean_output(text):
    """حذف نشانه‌های مارک‌داون تا متن در سایت تمیز دیده شود."""
    t = (text or "").replace("**", "").replace("*", "")
    t = re.sub(r"^\s*#+\s*", "", t, flags=re.M)
    t = re.sub(r"[ \t]+\n", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _split(text, size=CHUNK):
    """تقسیم متن در مرز پاراگراف/جمله تا ترجمهٔ روان‌تری بگیریم."""
    text = re.sub(r"\s+\n", "\n", (text or "").strip())
    parts, current = [], ""
    for piece in re.split(r"(?<=[.!?])\s+|\n{2,}", text):
        piece = piece.strip()
        if not piece:
            continue
        if len(current) + len(piece) + 1 > size and current:
            parts.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    if current:
        parts.append(current)
    return parts


def translate_long(text):
    """ترجمهٔ کل متن؛ در صورت خطای یک تکه، بقیه ادامه پیدا می‌کند."""
    from chat.llm import generate

    text = (text or "").strip()
    if not text:
        return ""
    parts = _split(text[:MAX_CHARS])
    out = []
    for index, part in enumerate(parts, 1):
        prompt = f"متن انگلیسی:\n{part}\n\nترجمهٔ فارسی:"
        got = generate(TRANSLATE_SYSTEM, prompt, timeout=600,
                       options={"num_predict": 500, "temperature": 0.3})
        if got and got.strip():
            out.append(clean_output(got))
    return "\n\n".join(out)


def analyse(title, text):
    from chat.llm import generate

    body = (text or "").strip()[:6000]
    prompt = f"عنوان مطلب: {title}\n\nمتن مطلب:\n{body}\n\nتحلیل:"
    out = generate(ANALYSE_SYSTEM, prompt, timeout=600,
                   options={"num_predict": 700, "temperature": 0.35})
    return clean_output(out or "")


def _model(kind):
    from .models import Article, Document, NewsItem

    return {"article": Article, "news": NewsItem, "document": Document}.get(kind)


def _source_text(kind, obj):
    if kind == "document":
        return obj.body or obj.description or ""
    return obj.body or obj.summary or ""


def start(kind, obj_id, task):
    """کار را در پس‌زمینه شروع می‌کند. task یکی از full یا analysis."""
    model = _model(kind)
    if not model or task not in {"full", "analysis"}:
        return False
    field = f"{task}_status"
    model.objects.filter(pk=obj_id).update(**{field: "running"})
    threading.Thread(target=_run, args=(kind, obj_id, task), daemon=True).start()
    return True


def _run(kind, obj_id, task):
    close_old_connections()
    model = _model(kind)
    field = f"{task}_status"
    try:
        obj = model.objects.get(pk=obj_id)
        text = _source_text(kind, obj)
        if not text.strip():
            model.objects.filter(pk=obj_id).update(**{field: "failed"})
            return
        with _LOCK:
            if task == "full":
                out = translate_long(text)
                if out and not numbers_kept(text, out):
                    # اگر عددهای متن اصلی در ترجمه گم شده باشند، نتیجه را رد می‌کنیم
                    model.objects.filter(pk=obj_id).update(**{field: "check"})
                    _notify_coach(kind, obj, task, "عددهای متن با ترجمه نمی‌خواند")
                    return
            else:
                out = analyse(getattr(obj, "title_fa", "") or obj.title, text)
    except Exception:  # noqa: BLE001
        model.objects.filter(pk=obj_id).update(**{field: "failed"})
        return
    from django.utils import timezone

    if out:
        update = {field: "done", f"{task}_fa": out, "ai_at": timezone.now()}
    else:
        update = {field: "failed"}
    model.objects.filter(pk=obj_id).update(**update)


def _notify_coach(kind, obj, task, reason):
    """کار ناموفق را در لاگ روتین ثبت می‌کند (بدون پیام مستقیم به کاربر)."""
    try:
        from content.models import Feedback

        Feedback.objects.create(name="سیستم هوش مصنوعی", kind="report",
                                message=f"کنترل کیفیت {task} برای {kind} #{obj.pk} "
                                        f"({obj.title}) ناموفق بود: {reason}")
    except Exception:  # noqa: BLE001
        pass


STATUS_LABELS = {
    "": "شروع نشده",
    "running": "در حال آماده‌سازی",
    "done": "آماده",
    "failed": "ناموفق",
    "check": "نیاز به بازبینی مربی",
}

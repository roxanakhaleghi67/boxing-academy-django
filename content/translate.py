"""خلاصهٔ فارسی مقاله‌ها و ترجمهٔ فارسی اخبار.

روش: عنوان و دو جملهٔ اول متن با مترجم رایگان (Argos محلی یا MyMemory) فارسی
می‌شود، بعد عددها و فارسی‌بودن خروجی بررسی می‌شود. متن اصلی همیشه کنار ترجمه
در سایت می‌ماند تا خواننده بتواند دقیق‌بودن را ببیند. اگر هیچ موتوری جواب نداد،
هیچ چیز جعلی ذخیره نمی‌شود و خبر در صف ترجمه می‌ماند.
"""
import html
import re

from content.mt import first_sentences, numbers_kept, translate_fa

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_FA = re.compile(r"[\u0600-\u06FF]")
_SENT = re.compile(r"(?<=[.!?؟。])\s+")


def clean(text, limit=4500):
    text = _TAG.sub(" ", text or "")
    text = html.unescape(text)
    text = _SPACE.sub(" ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:end + 1] if end > limit * 0.5 else cut


def looks_persian(text):
    return bool(_FA.search(text or ""))


def _trim(text, limit):
    text = _SPACE.sub(" ", (text or "").strip().strip("\"'«»"))
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(" "), cut.rfind("،"))
    return (cut[:end] if end > 0 else cut).strip() + "…"


def summarise(title, body, timeout=None):
    """Return {'title_fa', 'summary_fa'} or None when translation is not trustworthy."""
    title = clean(title, 300)
    body = clean(body, 2500)
    if not title and not body:
        return None
    title_fa = translate_fa(title)
    if not title_fa:
        return None
    source_for_summary = body or title
    summary_fa = translate_fa(first_sentences(source_for_summary, 400))
    if not summary_fa:
        summary_fa = title_fa
    if not (looks_persian(title_fa) and looks_persian(summary_fa)):
        return None
    if not numbers_kept(f"{title} {source_for_summary}", f"{title_fa} {summary_fa}"):
        return None
    return {"title_fa": _trim(title_fa, 190), "summary_fa": _trim(summary_fa, 380)}


def extractive(text, limit=380):
    """Free, extractive summary of Persian text: first sentences, no invention."""
    text = clean(text, 2000)
    if not text or not looks_persian(text):
        return ""
    parts = _SENT.split(text)
    out = ""
    for part in parts:
        if not part:
            continue
        candidate = (out + " " + part).strip()
        if len(candidate) > limit:
            break
        out = candidate
        if len(out) > 140:
            break
    return _trim(out or text, limit)

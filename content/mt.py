"""ترجمهٔ رایگان و بدون کلید برای متن‌های کوتاه خبری و علمی.

موتور اصلی: MyMemory، سرویس ترجمهٔ رایگان با سهمیهٔ روزانه و بدون کلید.
متن ترجمه‌شده همیشه با بررسی حفظ عددها اعتبارسنجی می‌شود و متن اصلی در سایت
کنار ترجمه می‌ماند. اگر سهمیه تمام شود یا شبکه جواب ندهد، رشتهٔ خالی برمی‌گردد
و خبر در صف ترجمه می‌ماند؛ هیچ متن جعلی ساخته نمی‌شود.
"""
import json
import re
import urllib.parse
import urllib.request

_UA = "OpenBot-BoxingAcademy/1.0"
_FA = re.compile(r"[\u0600-\u06FF]")
_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_MYMEMORY = "https://api.mymemory.translated.net/get?q={q}&langpair=en|fa"


def _mymemory(text):
    url = _MYMEMORY.format(q=urllib.parse.quote(text[:480]))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return ""
    if data.get("quotaFinished"):
        return ""
    out = ((data.get("responseData") or {}).get("translatedText") or "").strip()
    upper = out.upper()
    if not out or "MYMEMORY WARNING" in upper or "QUERY LENGTH LIMIT" in upper or "INVALID" in upper:
        return ""
    return out


def translate_fa(text):
    """Return Persian text, or '' when no engine worked."""
    text = (text or "").strip()
    if not text:
        return ""
    if _FA.search(text):
        return text  # already Persian
    return _mymemory(text).strip()


def numbers_kept(source, output):
    """Numbers must survive translation; a summary that drops them is not usable."""
    src = {x.replace(",", ".") for x in _NUM.findall(source or "")}
    if not src:
        return True
    out = {x.replace(",", ".") for x in _NUM.findall((output or "").translate(_FA_DIGITS))}
    return len(src & out) / len(src) >= 0.8


def first_sentences(text, limit=400):
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:end + 1] if end > 120 else cut

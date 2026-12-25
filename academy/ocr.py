"""Read a photographed test sheet with Tesseract (free, local on the server).

The sheet is preprocessed with Pillow (grayscale, upscale, contrast) and read
with the Persian + English models. Every line that holds a number becomes a
candidate score, with the closest test name guessed from the label on that
line. The coach reviews and confirms before anything is saved.
"""
import os
import re
import shutil
import subprocess
import tempfile

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789.")
NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")
ZWNJ = "\u200c"

# Extra keywords for tests whose label is often written shorter or in English.
EXTRA = {
    "3000": ["3000", "3 کیلومتر", "سه کیلومتر"],
    "شنا": ["شنا", "push up", "pushup", "پرس"],
    "اسکات": ["اسکات", "squat"],
    "انعطاف": ["انعطاف", "flex"],
    "ددلیفت": ["ددلیفت", "deadlift"],
    "پلانک": ["پلانک", "plank"],
    "پرش": ["پرش", "vertical", "sargent"],
    "دوی 30": ["دوی 30", "30 متر", "30m", "sprint"],
    "چابکی": ["چابکی", "ایلینوی", "illinois"],
    "واکنش": ["واکنش", "reaction"],
    "تکنیک": ["تکنیک", "technique"],
    "دقت": ["دقت", "accuracy"],
    "کار پیوسته": ["پیوسته", "راند کار"],
    "بازیابی": ["بازیابی", "recovery", "ضربان"],
    "توان": ["توان", "power"],
    "تنوع": ["تنوع", "ترکیب"],
    "اینتروال": ["اینتروال", "interval"],
    "قدرت مشت": ["قدرت", "مشت", "punch"],
    "دفاع": ["دفاع", "ضدحمله", "counter"],
    "رینگ": ["رینگ", "مدیریت"],
    "اسپارینگ": ["اسپارینگ", "sparring"],
    "تمرکز": ["تمرکز", "تصمیم", "focus"],
    "رکورد": ["رکورد", "record"],
    "المپیک": ["المپیک", "olympic"],
}


def available():
    return bool(shutil.which("tesseract"))


def normalize(text):
    """Unify digits, letters and spacing so OCR noise hurts less."""
    t = (text or "").translate(FA_DIGITS)
    t = t.replace(ZWNJ, " ").replace("ي", "ی").replace("ك", "ک")
    t = re.sub(r"[ًٌٍَُِّْـ]", "", t)
    t = re.sub(r"[^\w\s.\-]", " ", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def image_to_text(path):
    """OCR an image; upscale small phone photos and boost contrast."""
    from PIL import Image, ImageFilter, ImageOps

    with tempfile.TemporaryDirectory() as td:
        img = Image.open(path)
        img = ImageOps.exif_transpose(img)
        img = img.convert("L")
        w, h = img.size
        if max(w, h) < 1800:
            k = 1800 / max(w, h)
            img = img.resize((int(w * k), int(h * k)), Image.LANCZOS)
        img = ImageOps.autocontrast(img)
        img = img.filter(ImageFilter.SHARPEN)
        out = os.path.join(td, "sheet.png")
        img.save(out)

        for psm in ("6", "4"):  # whole block, then columns of text
            try:
                res = subprocess.run(
                    ["tesseract", out, "stdout", "-l", "fas+eng", "--psm", psm, "--oem", "1"],
                    capture_output=True, text=True, timeout=120,
                )
            except Exception:
                continue
            if (res.stdout or "").strip():
                return res.stdout
        return ""


def _aliases(test):
    name = normalize(test.name).replace(" ", "")
    out = [name] if len(name) >= 4 else []
    for key, extras in EXTRA.items():
        if normalize(key) in normalize(test.name):
            for alias in extras:
                comp = normalize(alias).replace(" ", "")
                if len(comp) >= 3:
                    out.append(comp)
    return out


def _match_test(comp_line, tests, alias_cache):
    best, best_score = None, 0
    for test in tests:
        for alias in alias_cache[test.id]:
            if alias in comp_line and len(alias) > best_score:
                best, best_score = test, len(alias)
    return (best, best_score) if best_score >= 4 else (None, 0)


def _values(norm_line):
    return [n.replace(",", ".") for n in NUM_RE.findall(norm_line)]


def parse_rows(text, tests):
    """Turn OCR text into candidate rows: {label, value, test_id, guess}."""
    alias_cache = {t.id: _aliases(t) for t in tests}
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    matched = {}
    for i, line in enumerate(lines):
        comp = normalize(line).replace(" ", "")
        matched[i] = _match_test(comp, tests, alias_cache)

    rows = []
    for i, line in enumerate(lines):
        norm = normalize(line)
        nums = _values(norm)
        if not nums:
            continue
        test, score = matched[i]
        # a value written on the next line under its label
        if not test and i > 0 and not _values(normalize(lines[i - 1])):
            test, score = matched[i - 1]
        value = nums[-1]
        # skip the number that belongs to the test name itself (e.g. "3000")
        if test and len(nums) == 1:
            name_nums = _values(normalize(test.name))
            if name_nums and value in name_nums and i + 1 < len(lines):
                nxt = _values(normalize(lines[i + 1]))
                if nxt:
                    value = nxt[0]
        rows.append({
            "line": line,
            "value": value,
            "test_id": test.id if test else None,
            "guess": test.name if test else "",
            "score": score,
        })
    return rows

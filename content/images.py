"""تصویر رایگان برای خبرها: اول عکس خود ناشر، بعد ویکی‌انبار با ذکر مجوز.

هیچ هزینه‌ای ندارد و تصویر با مجوز آزاد می‌آید. اگر هیچ‌کدام پیدا نشد، سایت
همان کاور طراحی‌شدهٔ SVG را نشان می‌دهد.
"""
import hashlib
import json
import re
import urllib.parse
import urllib.request

UA = "OpenBot-BoxingAcademy/1.0 (news cover; contact: site admin)"
COMMONS = ("https://commons.wikimedia.org/w/api.php?action=query&generator=search"
           "&gsrsearch={q}&gsrnamespace=6&gsrlimit=5&prop=imageinfo"
           "&iiprop=url|extmetadata&iiurlwidth=800&format=json")
_TAG = re.compile(r"<[^>]+>")
_BAD = {"chart", "color", "colour", "palette", "calibration", "spectrum", "logo",
        "map", "diagram", "poster", "cover", "icon", "sign", "stamp", "banknote"}
_BOX_TERMS = {"boxing", "boxer", "box"}
_STOP = {"the", "and", "after", "before", "with", "from", "full", "card", "fight",
         "boxing", "wins", "loss", "loses", "title", "bout", "results", "vs", "v"}


def _terms(title, limit=3):
    words = re.findall(r"[A-Z][A-Za-z'’\-]{2,}", title or "")
    picked = []
    for w in words:
        if w.lower() in _STOP or w in picked:
            continue
        picked.append(w)
        if len(picked) >= limit:
            break
    return picked or (["boxing"] if "box" in (title or "").lower() else [])


def commons_image(title):
    """Return (image_url, credit) from Wikimedia Commons, or ('', '')."""
    terms = _terms(title)
    queries = []
    if terms:
        queries.append(f"filetype:bitmap {' '.join(terms)}")
        if len(terms) > 1:
            queries.append(f"filetype:bitmap boxing {terms[0]}")
    queries.append("filetype:bitmap boxing ring")
    for raw in queries:
        found = _commons_search(raw, terms, title)
        if found[0]:
            return found
    return "", ""


def _commons_search(raw, terms, seed=""):
    query = urllib.parse.quote(raw)
    try:
        req = urllib.request.Request(COMMONS.format(q=query), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return "", ""
    pages = list(((data.get("query") or {}).get("pages") or {}).values())
    if not pages:
        return "", ""
    best = None
    # تنوع: بین نتیجه‌ها بر اساس عنوان خبر انتخاب می‌شود
    offset = int(hashlib.md5((seed or raw).encode("utf-8")).hexdigest(), 16) % max(1, len(pages))
    pages = pages[offset:] + pages[:offset]
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("thumburl") or info.get("url") or ""
        if not url:
            continue
        name = page.get("title", "").lower()
        if any(bad in name for bad in _BAD):
            continue
        score = sum(1 for t in terms if t.lower() in name)
        if score == 0:
            # عکس عمومی فقط وقتی پذیرفته می‌شود که واقعاً دربارهٔ بوکس باشد
            if not any(t in name for t in _BOX_TERMS):
                continue
            score = 0.5
        meta = info.get("extmetadata") or {}
        artist = _TAG.sub("", (meta.get("Artist") or {}).get("value") or "").strip()
        license_name = _TAG.sub("", (meta.get("LicenseShortName") or {}).get("value") or "").strip()
        artist = artist.split("(")[0].strip()[:24]
        credit = " · ".join(x for x in ("عکس آرشیوی ویکی‌انبار", artist, license_name[:25]) if x)
        candidate = (score, len(url), url, credit)
        if best is None or candidate[0] > best[0]:
            best = candidate
    if not best:
        return "", ""
    return best[2], best[3]


def best_image(link, title, allow_og=True):
    """Publisher image first, then a free-licensed Commons photo."""
    from content.feeds import og_image
    url = og_image(link) if allow_og else ""
    if url:
        return url, ""
    return commons_image(title)

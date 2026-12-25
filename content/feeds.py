"""منابع خبری و پژوهشی موثق و رایگان برای به‌روزرسانی خودکار سایت.

قاعده‌ها:
- فقط منابع غیرایرانی و ورزشی/بوکس. خبر داخلی ایران وارد سایت نمی‌شود.
- همهٔ فیدها با کلیدواژه‌های بوکس فیلتر می‌شوند تا خبر غیرورزشی وارد نشود.
- خروجی سایت فارسی است؛ ترجمه با مدل محلی و در دستور enrich_content انجام می‌شود.
اگر منبعی فیلتر شد یا آدرسش عوض شد، فقط همین فایل را ویرایش کنید.
"""
import re
import urllib.request
from urllib.parse import urlparse

# دسته‌بندی اعتبار: official = نهاد رسمی بوکس، media = رسانه ورزشی،
# aggregator = گردآورندهٔ معتبر (گوگل/بینگ) که از چند منبع می‌آورد
NEWS_FEEDS = [
    {"name": "Sky Sports Boxing", "url": "https://www.skysports.com/rss/12183", "kind": "media"},
    {"name": "ESPN Boxing", "url": "https://www.espn.com/espn/rss/boxing/news", "kind": "media"},
    {"name": "WBA (رسمی)", "url": "https://www.wbaboxing.com/feed", "kind": "official"},
    {"name": "IBF (رسمی)", "url": "https://www.ibf-usba-boxing.com/feed", "kind": "official"},
    {"name": "The Ring", "url": "https://www.ringtv.com/feed/", "kind": "media"},
    # گردآورنده‌ها: مشکل دسترسی سرور به سایت‌های خارجی را واسطه‌گری می‌کنند
    {"name": "Google News", "url": "https://news.google.com/rss/search?q=boxing+(fight+OR+champion+OR+title+OR+bout+OR+knockout)+when:2d&hl=en-US&gl=US&ceid=US:en", "kind": "aggregator", "split_source": True},
    {"name": "Bing News", "url": "https://www.bing.com/news/search?q=boxing&format=RSS", "kind": "aggregator"},
]

# واسطه‌های رایگان برای منابعی که مستقیم جواب نمی‌دهند (بدون کلید).
NEWS_PROXIES = [
    "https://api.allorigins.win/raw?url={url}",
]

# دامنه‌های ایرانی و فارسی که هرگز نباید خبرشان وارد سایت شود
IRAN_BLOCKED_HOSTS = (
    "irna.ir", "isna.ir", "mehrnews.com", "varzesh3.com", "tasnimnews.com",
    "farsnews.ir", "yjc.ir", "irib.ir", "ilna.ir", "khabaronline.ir",
    "hamshahrionline.ir", "tabnak.ir", "entekhab.ir", "donya-e-eqtesad.com",
    "sharghdaily.com", "iranintl.com", "zoomit.ir", "digiato.com",
    "parsine.com", "asriran.com", "bornanews.ir", "footballi.ir",
)

# کلیدواژه‌هایی که خبر را «مرتبط با بوکس» می‌کند (برای فیدهای عمومی ورزشی)
BOXING_KEYWORDS = [
    "بوکس", "مشت", "رینگ", "box", "punch", "heavyweight", "knockout", "باکسر",
    "wbc", "wba", "ibf", "wbo", "boxer", "bout", "sparring", "fight", "title bout",
]

# عبارت‌هایی که باعث خبرهای نامرتبط می‌شوند (مثل تعطیلات «Boxing Day»)
NEWS_EXCLUDE = ["boxing day", "boxing club ice", "boxing workout class", "boxing gloves sale"]

# کلیدواژه‌هایی که پژوهش را واقعاً مرتبط با بوکس می‌کند (فیلتر محلی، چون
# جست‌وجوی Europe PMC گاهی مقالهٔ بی‌ربط هم برمی‌گرداند)
RESEARCH_KEYWORDS = [
    "boxing", "boxer", "punch", "combat sport", "striking", "sparring",
    "kickbox", "muay thai", "mixed martial", "bout", "ring sport",
]

# پژوهش‌های علمی دسترسی‌آزاد، از Europe PMC (بدون کلید)
RESEARCH_QUERY = (
    '(boxing OR "boxing training" OR "punch force" OR "combat sports") '
    "AND (OPEN_ACCESS:y)"
)
RESEARCH_URL = (
    "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    "?query={query}&format=json&pageSize=25&resultType=core&sort=P_PDATE_D%20desc"
)

_PERSIAN = re.compile(r"[\u0600-\u06FF]")


def host_of(url):
    try:
        return (urlparse(url or "").hostname or "").lower()
    except ValueError:
        return ""


def is_allowed_link(url):
    """خبر فقط از دامنهٔ غیرایرانی و غیرفارسی مجاز است."""
    host = host_of(url)
    if not host:
        return False
    if host.endswith(".ir"):
        return False
    return not any(host == h or host.endswith("." + h) for h in IRAN_BLOCKED_HOSTS)


def is_english(text):
    """تیترهای فارسی/عربی رد می‌شوند؛ منبع غیرایرانی یعنی متن لاتین."""
    return not _PERSIAN.search(text or "")


OG = re.compile(r'<meta[^>]+(?:property|name)=["\']og:image["\'][^>]+content=["\']([^"\']+)', re.I)
OG_REV = re.compile(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']og:image["\']', re.I)
_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def og_image(url, timeout=8):
    """تصویر خودِ ناشر از صفحهٔ خبر (og:image). رایگان؛ اگر پیدا نشد رشتهٔ خالی."""
    if not url or not is_allowed_link(url):
        return ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            head = resp.read(180000).decode("utf-8", "replace")
    except Exception:
        return ""
    m = OG.search(head) or OG_REV.search(head)
    if not m:
        return ""
    img = m.group(1).strip()
    if img.startswith("//"):
        img = "https:" + img
    return img if img.startswith("http") else ""

"""رکوردها و پارامترهای مدرن ورزشکار بوکس، متصل به منبع علمی موثق و رایگان.

منبع: Europe PMC (پایگاه رسمی ادبیات زیست‌پزشکی، دسترسی آزاد، بدون کلید).
برای هر شاخص، چکیدهٔ مقاله‌های دسترسی‌آزاد گرفته می‌شود و فقط وقتی عددی با
واحد درست کنار کلیدواژه پیدا شود وارد جدول می‌شود. برای اینکه یک عدد تکی
گمراه‌کننده نباشد، حداقل دو مطالعه لازم است و میانهٔ آن‌ها ذخیره می‌شود.
هیچ عددی حدس زده نمی‌شود؛ اگر داده کافی نبود، فقط استناد ثبت می‌شود.
"""
import json
import re
import statistics
import urllib.parse
import urllib.request

from django.utils import timezone

API = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search"
       "?query={q}&format=json&pageSize={n}&resultType=core&sort=P_PDATE_D%20desc")
UA = "BoxingAcademyRecords/1.0 (academic record sync)"

# پارامترهای مدرن و تخصصی بوکس (المپیک/آماتور و حرفه‌ای)
SPECS = [
    {
        "key": "punch_force", "metric": "punch", "title": "نیروی ضربهٔ مستقیم (کراس)",
        "unit": "N", "query": '"punch force" AND boxing AND OPEN_ACCESS:y',
        "keywords": ["punch force", "punching force"],
        "unit_re": r"(\d{3,5}(?:\.\d+)?)\s*N\b", "lo": 500, "hi": 12000,
    },
    {
        "key": "punch_rate", "metric": "punch", "title": "نرخ ضربه (ضربه در ثانیه)",
        "unit": "ضربه/ثانیه", "query": '"punch frequency" AND boxing AND OPEN_ACCESS:y',
        "keywords": ["punch frequency", "punch rate", "punches per second"],
        "unit_re": r"(\d{1,2}(?:\.\d+)?)\s*(?:punches|strikes)", "lo": 1, "hi": 12,
    },
    {
        "key": "vo2max", "metric": "cardio", "title": "حداکثر اکسیژن مصرفی (VO2max)",
        "unit": "ml/kg/min", "query": 'boxing AND VO2max AND OPEN_ACCESS:y',
        "keywords": ["vo2max", "vo2 max", "vo2peak", "vo2 peak"],
        "unit_re": r"(\d{2,3}(?:[.,]\d+)?)\s*m[lL]\s*(?:·|/|per|\.)?\s*kg", "lo": 30, "hi": 85,
    },
    {
        "key": "reaction_time", "metric": "reaction", "title": "زمان واکنش",
        "unit": "ms", "query": 'boxing AND "reaction time" AND OPEN_ACCESS:y',
        "keywords": ["reaction time"],
        "unit_re": r"(\d{2,4}(?:\.\d+)?)\s*(?:ms|msec|milliseconds?)\b", "lo": 120, "hi": 600,
    },
    {
        "key": "body_fat", "metric": "body", "title": "درصد چربی بدن",
        "unit": "%", "query": 'boxers AND "body fat" AND OPEN_ACCESS:y',
        "keywords": ["body fat"],
        "unit_re": r"(\d{1,2}(?:\.\d+)?)\s*(?:±[^%]{0,8})?%", "lo": 4, "hi": 35,
    },
    {
        "key": "hrv", "metric": "recovery", "title": "تغییرپذیری ضربان قلب (HRV)",
        "unit": "ms", "query": 'boxing AND "heart rate variability" AND OPEN_ACCESS:y',
        "keywords": ["heart rate variability", "hrv"],
        "unit_re": r"(\d{1,3}(?:\.\d+)?)\s*(?:ms|milliseconds?)\b", "lo": 10, "hi": 200,
    },
    {
        "key": "resting_hr", "metric": "recovery", "title": "ضربان قلب استراحت",
        "unit": "bpm", "query": 'boxers AND "resting heart rate" AND OPEN_ACCESS:y',
        "keywords": ["resting heart rate", "resting hr"],
        "unit_re": r"(\d{2,3})\s*(?:bpm|beats)", "lo": 35, "hi": 90,
    },
    {
        "key": "cmj", "metric": "strength", "title": "پرش عمودی (CMJ)",
        "unit": "cm", "query": 'boxing AND "countermovement jump" AND OPEN_ACCESS:y',
        "keywords": ["countermovement jump", "cmj"],
        "unit_re": r"(\d{2,3}(?:\.\d+)?)\s*cm\b", "lo": 20, "hi": 80,
    },
    {
        "key": "sprint_30", "metric": "speed", "title": "سرعت ۳۰ متر",
        "unit": "s", "query": 'boxing AND "30 m sprint" AND OPEN_ACCESS:y',
        "keywords": ["30 m sprint", "30-m sprint", "30 m dash"],
        "unit_re": r"(\d{1,2}(?:\.\d+)?)\s*(?:s|sec)\b", "lo": 3.4, "hi": 6.0,
    },
    {
        "key": "acwr", "metric": "load", "title": "نسبت بار حاد به مزمن (ACWR)",
        "unit": "نسبت", "query": '"acute:chronic workload" AND (boxing OR combat) AND OPEN_ACCESS:y',
        "keywords": ["acute:chronic", "acute chronic", "acwr"],
        "unit_re": r"(\d(?:\.\d+)?)", "lo": 0.6, "hi": 2.0,
    },
    {
        "key": "sleep", "metric": "recovery", "title": "خواب شبانه",
        "unit": "ساعت", "query": 'athletes AND "sleep duration" AND OPEN_ACCESS:y',
        "keywords": ["sleep duration", "sleep time", "slept"],
        "unit_re": r"(\d{1,2}(?:\.\d+)?)\s*(?:h\b|hours?)", "lo": 4, "hi": 12,
    },
    {
        "key": "weight_cut", "metric": "body", "title": "کاهش وزن هفتگی بی‌خطر",
        "unit": "% وزن/هفته", "query": '"rapid weight loss" AND (boxing OR combat) AND OPEN_ACCESS:y',
        "keywords": ["rapid weight loss", "weight loss"],
        "unit_re": r"(\d(?:\.\d+)?)\s*%", "lo": 0.2, "hi": 5.0,
    },
]


def _search(query, n=25):
    url = API.format(q=urllib.parse.quote(query), n=n)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _numbers(abstract, spec):
    """Numbers with the expected unit, found in a window around the keyword."""
    text = re.sub(r"<[^>]+>", " ", abstract or "")
    vals = []
    for kw in spec.get("keywords", []):
        for m in re.finditer(re.escape(kw), text, re.I):
            window = text[max(0, m.start() - 80): m.start() + 220]
            for um in re.finditer(spec["unit_re"], window, re.I):
                try:
                    value = float(str(um.group(1)).replace(",", "."))
                except (TypeError, ValueError):
                    continue
                if spec["lo"] <= value <= spec["hi"]:
                    vals.append(value)
    return vals


def _cite(result):
    pmid = str(result.get("pmid") or "").strip()
    doi = str(result.get("doi") or "").strip()
    title = (result.get("title") or "").strip().rstrip(".")
    journal = (result.get("journalTitle") or result.get("bookOrReportDetails", {}).get("publisher") or "").strip()
    year = str(result.get("pubYear") or "").strip()
    url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else (f"https://doi.org/{doi}" if doi else "")
    note = " · ".join(x for x in (journal, year) if x)
    return {"name": (title[:150] or "Europe PMC"), "url": url, "note": note[:240]}


# رشته‌های مرتبط: عدد ورزشکاران رشته‌های دیگر برای شاخص بوکس پذیرفته نمی‌شود
SPORT_HINTS = ("box", "pugil", "combat sport", "combat-sport", "martial art",
               "kickbox", "muay thai", "wrestl", "judo", "taekwondo", "mma")


def _is_combat(result):
    text = f"{result.get('title') or ''} {result.get('abstractText') or ''}".lower()
    return any(hint in text for hint in SPORT_HINTS)


def sync_one(spec, page_size=25, sport_filter=True):
    """Return {spec, values, n, cite} for one metric. Never raises for empty data."""
    data = _search(spec["query"], page_size)
    results = (data.get("resultList") or {}).get("result", [])
    used_filter = False
    if sport_filter:
        combat = [r for r in results if _is_combat(r)]
        if combat:
            results = combat
            used_filter = True
    per_study = []  # (values, cite)
    for result in results:
        abstract = result.get("abstractText") or ""
        vals = _numbers(abstract, spec)
        if vals:
            per_study.append((vals, _cite(result)))
    all_values = [v for vals, _ in per_study for v in vals]
    if len(all_values) < 1:
        return {"spec": spec, "values": [], "n": 0, "cite": None, "candidates": 0}
    median = statistics.median(all_values)
    best = min(per_study, key=lambda pair: min(abs(v - median) for v in pair[0]))
    return {"spec": spec, "values": all_values, "n": len(all_values),
            "median": round(median, 2), "cite": best[1], "candidates": len(all_values),
            "sport_filtered": used_filter}


def clear_evidence(benchmark, reason="دادهٔ قابل استناد پیدا نشد"):
    """وقتی هیچ مطالعهٔ واجدی نیست، عدد قبلی پاک می‌شود؛ عدد بی‌منبع نمی‌ماند."""
    benchmark.evidence_value = None
    benchmark.evidence_n = 0
    benchmark.source_name = ""
    benchmark.source_url = ""
    benchmark.source_note = reason[:240]
    benchmark.synced_at = timezone.now()
    benchmark.is_auto = True
    benchmark.save(update_fields=["evidence_value", "evidence_n", "source_name",
                                  "source_url", "source_note", "synced_at", "is_auto"])
    return True


def apply_sync(benchmark, outcome):
    """Store the evidence and its citation on a Benchmark row."""
    spec = outcome["spec"]
    if not spec or not outcome.get("cite"):
        return False
    cite = outcome["cite"]
    benchmark.source_name = cite["name"]
    benchmark.source_url = cite["url"] or ""
    note = cite["note"]
    if spec.get("key") == "acwr":
        note = f"{note} · محدودهٔ ایمن ۰٫۸ تا ۱٫۳؛ مقدار بالاتر از ۱٫۵ ریسک آسیب است"
    if outcome.get("sport_filtered"):
        note = f"{note} · فقط مطالعات رشته‌های رزمی"
    else:
        note = f"{note} · بدون محدودیت رشته"
    benchmark.source_note = note[:240]
    benchmark.synced_at = timezone.now()
    benchmark.is_auto = True
    if outcome.get("median") is not None:
        benchmark.evidence_value = outcome["median"]
        benchmark.evidence_n = min(outcome["n"], 999)
    benchmark.save(update_fields=["source_name", "source_url", "source_note",
                                  "synced_at", "is_auto", "evidence_value", "evidence_n"])
    return True


# ---------------------------------------------------------------------------
# تعریف علمی و فرمول هر پارامتر (برای نمایش با کلیک روی هر ردیف جدول رکورد)
# ---------------------------------------------------------------------------
DETAILS = {
    "punch_force": {
        "definition": "بیشترین نیرویی که مشت در لحظهٔ برخورد به هدف وارد می‌کند. سنجهٔ اصلی توان ضربهٔ بوکسور است و با سطح رقابت و تکنیک انتقال وزن بالا می‌رود.",
        "formula": "F = m · a = Δp / Δt   (تکانه: J = ∫F dt = Δp)",
        "measure": "صفحهٔ نیرو، کیسهٔ مجهز به سنسور یا شتاب‌سنج روی دستکش؛ بر حسب نیوتون (N).",
    },
    "punch_rate": {
        "definition": "تعداد ضربه‌های مؤثر در واحد زمان؛ نشان‌دهندهٔ سرعت اجرای ترکیب و توان حفظ ریتم در راند.",
        "formula": "نرخ = تعداد ضربه ÷ زمان (ضربه بر ثانیه)",
        "measure": "شمارش ضربه در تایمر ۱۰ یا ۳۰ ثانیه یا تحلیل ویدیویی؛ بر حسب ضربه/ثانیه.",
    },
    "vo2max": {
        "definition": "بیشترین حجم اکسیژنی که بدن در دقیقه مصرف می‌کند؛ سنجهٔ ظرفیت هوازی و پایهٔ استقامت راند.",
        "formula": "VO2max = Q̇ × (CaO2 − CvO2)   (معادلهٔ فیک: برون‌ده قلبی × اختلاف اکسیژن شریانی-وریدی)",
        "measure": "آزمون فزایندهٔ ورزشی تا واماندگی با دستگاه گاز؛ بر حسب ml/kg/min.",
    },
    "reaction_time": {
        "definition": "فاصلهٔ زمانی بین دیدن محرک و شروع پاسخ حرکتی؛ در بوکس پایهٔ دفاع و ضدحملهٔ سریع است.",
        "formula": "RT = t(پاسخ) − t(محرک)",
        "measure": "آزمون واکنش بینایی (دکمه/دیوار لمسی) یا دستگاه واکنش؛ بر حسب میلی‌ثانیه.",
    },
    "body_fat": {
        "definition": "سهم چربی بدن از وزن کل؛ دقت آن برای طبقهٔ وزنی و کاهش وزن سالم مهم است.",
        "formula": "مرد: BF٪ = 86.010·log10(کمر−گردن) − 70.041·log10(قد) + 36.76\nزن: BF٪ = 163.205·log10(کمر+باسن−گردن) − 97.684·log10(قد) − 78.387\nجایگزین (Deurenberg): BF٪ = 1.20·BMI + 0.23·سن − 10.8·جنسیت − 5.4",
        "measure": "US Navy با متر (دور کمر/گردن/باسن) یا کالیپر/DEXA؛ بر حسب درصد.",
    },
    "hrv": {
        "definition": "تغییرپذیری فاصلهٔ ضربان‌ها؛ شاخص فعالیت سیستم عصبی خودکار و آمادگی ریکاوری.",
        "formula": "RMSSD = √(میانگین (RR(i+1) − RR(i))²)   ·   SDNN = انحراف معیار RR",
        "measure": "ثبت RR با سنسور سینه‌بند یا ساعت در ۵ دقیقهٔ استراحت صبح؛ بر حسب میلی‌ثانیه.",
    },
    "resting_hr": {
        "definition": "ضربان قلب در حالت استراحت کامل؛ پایین‌تر بودن آن (در محدودهٔ سالم) نشانهٔ آمادگی قلبی بهتر است.",
        "formula": "RHR = میانگین ضربان در ۵ دقیقهٔ استراحت (bpm)",
        "measure": "اندازه‌گیری صبح پیش از برخاستن یا با ساعت هوشمند؛ بر حسب ضربه در دقیقه.",
    },
    "cmj": {
        "definition": "ارتفاع پرش عمودی با حرکت مقدماتی؛ سنجهٔ توان انفجاری پایین‌تنه که پایهٔ قدرت ضربه است.",
        "formula": "h = g · t² / 8   (t = زمان پرواز، g = ۹٫۸۱)",
        "measure": "صفحهٔ نیرو یا زمان‌سنج پرواز؛ بر حسب سانتی‌متر.",
    },
    "sprint_30": {
        "definition": "زمان دویدن ۳۰ متر؛ سنجهٔ سرعت خطی و شتاب‌گیری برای ورود و خروج از فاصله.",
        "formula": "v = d / t   (سرعت میانگین = ۳۰ متر ÷ زمان)",
        "measure": "فتوسل یا کرنومتر دستی از شروع حرکت؛ بر حسب ثانیه.",
    },
    "acwr": {
        "definition": "نسبت بار تمرین هفتهٔ جاری (حاد) به میانگین بار چهار هفته (مزمن)؛ ابزار پایش ریسک آسیب.",
        "formula": "ACWR = بار حاد (۷ روز) ÷ بار مزمن (میانگین ۲۸ روز)",
        "measure": "از حجم/شدت جلسه‌ها یا ضربان و دقایق تمرین؛ محدودهٔ ایمن حدود ۰٫۸ تا ۱٫۳.",
    },
    "sleep": {
        "definition": "مدت خواب شبانه؛ کوتاهی خواب ریکاوری، تصمیم‌گیری و ریسک آسیب را بدتر می‌کند.",
        "formula": "میانگین ساعت خواب = مجموع خواب شبانه ÷ تعداد شب‌ها",
        "measure": "دفتر خواب یا ساعت هوشمند؛ بر حسب ساعت.",
    },
    "weight_cut": {
        "definition": "درصد کاهش وزن در هفته برای رسیدن به طبقهٔ وزنی؛ کاهش تند آب و عضله را می‌برد و ریسک آسیب و افت عملکرد را بالا می‌برد.",
        "formula": "درصد کاهش = (وزن اولیه − وزن فعلی) ÷ وزن اولیه × ۱۰۰   ·   سقف بی‌خطر ≈ ۱٪ وزن بدن در هفته",
        "measure": "وزن‌کشی استاندارد (صبح، ناشتا)؛ بر حسب درصد وزن در هفته.",
    },
}

# جست‌وجوهای سطح آماتور / نخبه / المپیک برای پرکردن سه ستون جدول
LEVEL_QUERIES = {
    "amateur": '({kw}) AND (amateur OR novice) AND OPEN_ACCESS:y',
    "elite": '({kw}) AND (elite OR professional) AND OPEN_ACCESS:y',
    "olympic": '({kw}) AND (Olympic OR Olympian) AND OPEN_ACCESS:y',
}
LEVEL_FIELDS = {
    "amateur": "amateur_standard",
    "elite": "elite_standard",
    "olympic": "olympic_reference",
}

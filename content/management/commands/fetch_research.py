"""پژوهش‌های علمی بوکس را از Europe PMC (دسترسی آزاد، بدون کلید) می‌گیرد.

روزانه از cron اجرا می‌شود. هر مقاله با منبع و لینک اصلی ذخیره می‌شود.
"""
import json
from datetime import datetime
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.core.management.base import BaseCommand
from django.utils import timezone

from content.feeds import RESEARCH_KEYWORDS, RESEARCH_QUERY, RESEARCH_URL
from content.models import Article

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def fetch_json(url):
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def record_url(item):
    source = item.get("source") or "MED"
    ident = item.get("pmid") or item.get("id") or ""
    if item.get("doi"):
        return f"https://doi.org/{item['doi']}"
    if ident:
        return f"https://europepmc.org/article/{source}/{ident}"
    return ""


def pub_date(item):
    raw = item.get("firstPublicationDate") or ""
    try:
        return datetime.fromisoformat(raw).date()
    except Exception:
        year = item.get("pubYear")
        return datetime(int(year), 1, 1).date() if year else timezone.now().date()


class Command(BaseCommand):
    help = "پژوهش‌های علمی بوکس را از Europe PMC می‌گیرد."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=12)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        url = RESEARCH_URL.format(query=quote(RESEARCH_QUERY, safe=""))
        try:
            data = fetch_json(url)
        except Exception as exc:
            self.stderr.write(f"Europe PMC در دسترس نبود: {exc}")
            return
        results = ((data.get("resultList") or {}).get("result")) or []
        limit = options["limit"]
        created = 0
        for item in results:
            if created >= limit:
                break
            title = (item.get("title") or "").strip().rstrip(".")
            link = record_url(item)
            if not title or not link:
                continue
            if Article.objects.filter(source_url=link).exists():
                continue
            abstract = (item.get("abstractText") or "").strip()
            haystack = f"{title} {abstract}".lower()
            if not any(k in haystack for k in RESEARCH_KEYWORDS):
                continue
            authors = item.get("authorString") or ""
            journal = item.get("journalTitle") or item.get("bookOrReportDetails", "")
            if not options["dry_run"]:
                Article.objects.create(
                    title=title[:160],
                    kind=Article.Kind.SCIENTIFIC,
                    summary=(abstract[:300] or f"پژوهش در {journal or 'منبع علمی'}")[:300],
                    body=abstract or "چکیده در دسترس نیست؛ از لینک منبع ببینید.",
                    author=authors[:80],
                    published_at=pub_date(item),
                    read_minutes=max(2, min(20, len(abstract) // 900 + 2)),
                    source_name="Europe PMC" + (f" · {journal}" if journal else ""),
                    source_url=link,
                    is_auto=True,
                )
            created += 1
        self.stdout.write(self.style.SUCCESS(f"پژوهش‌های تازه: {created}"))

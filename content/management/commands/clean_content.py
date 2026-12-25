"""پاک‌سازی محتوای خودکار: مقاله‌های بی‌ربط و خلاصه‌های تکراری.

- مقالهٔ خودکاری که هیچ کلیدواژهٔ بوکس ندارد حذف می‌شود (فید علمی گاهی مقالهٔ
  بی‌ربط برمی‌گرداند).
- خلاصهٔ فارسی که فقط تکرار عنوان است پاک می‌شود.
مقاله‌های دستی (is_auto=False) دست نمی‌خورند.
"""
import re

from django.core.management.base import BaseCommand

from content.feeds import RESEARCH_KEYWORDS
from content.models import Article, NewsItem


def norm(text):
    return re.sub(r"[^\w\u0600-\u06FF]+", " ", (text or "").lower()).strip()


class Command(BaseCommand):
    help = "مقاله‌های بی‌ربط و خلاصه‌های تکراری را پاک می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        dry = options["dry_run"]
        offtopic = [a for a in Article.objects.filter(is_auto=True)
                    if not any(k in f"{a.title} {a.body}".lower() for k in RESEARCH_KEYWORDS)]
        dupes = [n for n in NewsItem.objects.exclude(summary_fa="")
                 if norm(n.summary_fa) == norm(n.title_fa)]
        self.stdout.write(f"مقالهٔ بی‌ربط: {len(offtopic)} · خلاصهٔ تکراری: {len(dupes)}")
        for a in offtopic[:5]:
            self.stdout.write(f"  حذف مقاله: {a.title[:70]}")
        if dry:
            self.stdout.write(self.style.WARNING("اجرای آزمایشی؛ چیزی تغییر نکرد"))
            return
        deleted = Article.objects.filter(pk__in=[a.pk for a in offtopic]).delete()[0]
        cleared = NewsItem.objects.filter(pk__in=[n.pk for n in dupes]).update(summary_fa="")
        self.stdout.write(self.style.SUCCESS(
            f"{deleted} مقاله حذف شد، {cleared} خلاصهٔ تکراری پاک شد"))

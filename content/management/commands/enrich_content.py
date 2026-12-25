"""خلاصهٔ فارسی مقاله‌ها و ترجمهٔ فارسی اخبار را می‌سازد (مترجم رایگان، بدون هزینه).

روزانه پس از fetch_news و fetch_research از cron اجرا می‌شود. هر اجرا فقط
تعداد محدودی مورد را پردازش می‌کند تا سهمیهٔ روزانهٔ مترجم تمام نشود؛ موردهای
باقی‌مانده در اجرای بعدی ترجمه می‌شوند. متن دستی (summary_source=manual)
هرگز بازنویسی نمی‌شود.
"""
import re

from django.core.management.base import BaseCommand
from datetime import timedelta

from django.utils import timezone

from content.models import Article, NewsItem
from content.translate import extractive, looks_persian, summarise


class Command(BaseCommand):
    help = "خلاصهٔ فارسی مقاله‌ها و ترجمهٔ فارسی اخبار را با مترجم رایگان می‌سازد."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=8, help="حداکثر مورد در هر اجرا")
        parser.add_argument("--kind", choices=["all", "article", "news"], default="all")
        parser.add_argument("--force", action="store_true", help="حتی ترجمه‌شده‌ها را دوباره بساز")
        parser.add_argument("--dry-run", action="store_true")

    def _pending(self, model, force):
        qs = model.objects.exclude(summary_source="manual")
        if not force:
            qs = qs.filter(title_fa="")
        return qs

    def _save(self, obj, data, source, dry):
        if dry:
            return
        norm = lambda t: re.sub(r"[^\w\u0600-\u06FF]+", " ", (t or "").lower()).strip()
        if norm(data.get("summary_fa")) == norm(data.get("title_fa")):
            data = {**data, "summary_fa": ""}
        obj.title_fa = data["title_fa"] or obj.title_fa
        obj.summary_fa = data["summary_fa"] or obj.summary_fa
        obj.summary_source = source
        obj.translated_at = timezone.now()
        obj.save(update_fields=["title_fa", "summary_fa", "summary_source", "translated_at"])

    def handle(self, *args, **options):
        limit = max(1, options["limit"])
        dry = options["dry_run"]
        force = options["force"]
        done = pending = failed = 0

        jobs = []
        if options["kind"] in ("all", "article"):
            jobs += [("article", a) for a in self._pending(Article, force).order_by("-published_at")[:limit * 2]]
        if options["kind"] in ("all", "news"):
            fresh = self._pending(NewsItem, force).filter(
                published_at__gte=timezone.now() - timedelta(days=21))
            jobs += [("news", n) for n in fresh.order_by("-published_at")[:limit * 2]]

        for kind, obj in jobs:
            if done + failed >= limit:
                break
            body = obj.body if kind == "article" else (obj.body or "")
            data = summarise(obj.title, body)
            if data:
                self._save(obj, data, "mt", dry)
                done += 1
                self.stdout.write(f"[{kind}:{obj.pk}] ترجمه شد")
                continue
            if looks_persian(f"{obj.title} {body}"):
                summary = extractive(body or obj.title)
                if summary:
                    self._save(obj, {"title_fa": obj.title, "summary_fa": summary}, "extractive", dry)
                    done += 1
                    self.stdout.write(f"[{kind}:{obj.pk}] خلاصهٔ استخراجی")
                    continue
            failed += 1
            self.stderr.write(f"[{kind}:{obj.pk}] مدل خروجی معتبر نداد؛ برای اجرای بعدی ماند")
            if failed >= 2:
                self.stderr.write("دو شکست پشت سر هم: اجرا متوقف شد.")
                break

        pending = self._pending(Article, False).count() + self._pending(NewsItem, False).count()
        self.stdout.write(self.style.SUCCESS(
            f"ترجمه/خلاصه: {done} مورد، ناموفق {failed}، در صف {pending}"))

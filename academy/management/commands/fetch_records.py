"""جدول رکورد را به منبع علمی موثق (Europe PMC) وصل و به‌روز می‌کند.

هفتگی از cron اجرا می‌شود. برای هر شاخص، چکیدهٔ مقاله‌های دسترسی‌آزاد خوانده
می‌شود و میانهٔ عددهای گزارش‌شده با استناد کامل (عنوان، مجله، سال، PubMed/DOI)
ذخیره می‌شود. اگر داده کافی نبود، عدد قبلی دست نمی‌خورد.
"""
from django.core.management.base import BaseCommand

from academy.models import Benchmark
from academy.records import SPECS, apply_sync, clear_evidence, sync_one


class Command(BaseCommand):
    help = "رکوردهای بوکس را از Europe PMC به‌روز می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("--key", default="", help="فقط یک شاخص (مثل vo2max)")
        parser.add_argument("--page-size", type=int, default=25)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        key = options["key"]
        dry = options["dry_run"]
        updated = empty = failed = 0
        for spec in SPECS:
            if key and spec["key"] != key:
                continue
            benchmark = Benchmark.objects.filter(title=spec["title"]).first()
            if not benchmark:
                self.stderr.write(f"[{spec['key']}] ردیف جدول پیدا نشد؛ seed_benchmarks را اجرا کنید")
                failed += 1
                continue
            try:
                outcome = sync_one(spec, page_size=options["page_size"])
            except Exception as exc:  # noqa: BLE001 - منبع قطع بود، بقیه ادامه دهند
                self.stderr.write(f"[{spec['key']}] منبع در دسترس نبود: {exc}")
                failed += 1
                continue
            if not outcome.get("cite"):
                empty += 1
                self.stdout.write(f"[{spec['key']}] داده کافی نبود ({outcome.get('candidates', 0)} عدد)")
                if not dry and benchmark.evidence_value is not None:
                    clear_evidence(benchmark, "دادهٔ قابل استناد در منابع دسترسی‌آزاد پیدا نشد؛ "
                                              "عدد قبلی پاک شد")
                    self.stdout.write(f"[{spec['key']}] عدد قبلی پاک شد (بدون منبع)")
                continue
            if dry:
                self.stdout.write(f"[{spec['key']}] میانه {outcome.get('median')} از {outcome['n']} مطالعه")
                continue
            if apply_sync(benchmark, outcome):
                updated += 1
                self.stdout.write(
                    f"[{spec['key']}] {outcome.get('median')} {spec['unit']} از {outcome['n']} مطالعه · "
                    f"{outcome['cite']['name'][:60]}")
        self.stdout.write(self.style.SUCCESS(
            f"رکوردها: {updated} به‌روز، {empty} بدون داده، {failed} خطا"))

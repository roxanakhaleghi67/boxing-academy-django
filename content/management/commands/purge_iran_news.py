"""خبرهای خودکارِ منابع ایرانی را از سایت پاک می‌کند.

سایت طبق تصمیم مدیر فقط خبر غیرایرانی و ورزشی منتشر می‌کند؛ این دستور یک بار
(و در صورت نیاز دوباره) خبرهای خودکار دامنه‌های ایرانی را حذف می‌کند. خبرهایی
که دستی ثبت شده‌اند (is_auto=False) دست نمی‌خورند.
"""
from django.core.management.base import BaseCommand

from content.feeds import is_allowed_link
from content.models import NewsItem


class Command(BaseCommand):
    help = "خبرهای خودکار منابع ایرانی را حذف می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        bad = [n for n in NewsItem.objects.filter(is_auto=True) if not is_allowed_link(n.source_url)]
        for item in bad[:10]:
            self.stdout.write(f"حذف: {item.source_name} · {item.title[:70]}")
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING(f"{len(bad)} خبر ایرانی حذف می‌شد (اجرای آزمایشی)"))
            return
        deleted = NewsItem.objects.filter(pk__in=[n.pk for n in bad]).delete()[0]
        self.stdout.write(self.style.SUCCESS(f"{deleted} خبر خودکار ایرانی حذف شد"))

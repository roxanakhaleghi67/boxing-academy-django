"""تصویر خبرهایی که فید عکسی نداشت را از صفحهٔ خود ناشر می‌گیرد (og:image).

رایگان است و عکس را از منبع اصلی می‌آورد؛ اگر صفحه در دسترس نبود، همان کاور
طراحی‌شدهٔ سایت نمایش داده می‌شود. روزانه با تعداد محدود اجرا می‌شود.
"""
from django.core.management.base import BaseCommand

from content.images import best_image
from content.models import NewsItem


class Command(BaseCommand):
    help = "تصویر og:image خبرهای بدون عکس را پر می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=8)

    def handle(self, *args, **options):
        filled = tried = 0
        qs = NewsItem.objects.filter(image_url="").order_by("-published_at")
        for item in qs[: options["limit"]]:
            tried += 1
            image, credit = best_image(item.source_url, item.title)
            if image:
                item.image_url = image[:500]
                item.image_credit = credit[:200]
                item.save(update_fields=["image_url", "image_credit"])
                filled += 1
        left = NewsItem.objects.filter(image_url="").count()
        self.stdout.write(self.style.SUCCESS(
            f"تصویر: {filled} از {tried} تلاش پر شد، {left} خبر بدون تصویر (کاور طراحی‌شده)"))

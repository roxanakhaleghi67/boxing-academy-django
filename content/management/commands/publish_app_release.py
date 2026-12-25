"""ثبت نسخهٔ تازهٔ اپ و اعلان به کاربران (کد قطعی، بدون هوش مصنوعی)."""
from django.core.cache import cache
from django.core.management.base import BaseCommand

from accounts.models import Notification, User
from content.models import AppRelease


class Command(BaseCommand):
    help = "نسخهٔ تازهٔ اپ را ثبت می‌کند و به کاربران اعلان می‌دهد."

    def add_arguments(self, parser):
        parser.add_argument("--code", type=int, required=True, help="versionCode اپ")
        parser.add_argument("--name", required=True, help="versionName مثلاً 1.1")
        parser.add_argument("--notes", default="", help="خط‌به‌خط تغییرات")
        parser.add_argument("--no-notify", action="store_true")

    def handle(self, *args, **opts):
        code, name = opts["code"], opts["name"]
        rel, created = AppRelease.objects.get_or_create(
            version_code=code, defaults={"version_name": name, "notes": opts["notes"]})
        changed = created or rel.version_name != name or rel.notes != opts["notes"]
        if changed:
            rel.version_name = name
            rel.notes = opts["notes"]
        AppRelease.objects.exclude(pk=rel.pk).update(is_current=False)
        rel.is_current = True
        rel.save()
        cache.delete("app_release_current")

        if created or not rel.notified:
            if not opts["no_notify"]:
                users = User.objects.filter(is_active=True)
                title = f"نسخهٔ تازهٔ اپ باشگاه {name} آماده است."
                body = " · ".join(rel.note_list[:3]) or "بهبود دوقلوی دیجیتال و اتصال دستگاه‌ها."
                for u in users:
                    Notification.push(u, f"{title} {body}", "/app/")
                rel.notified = True
                rel.save(update_fields=["notified"])
            self.stdout.write(f"اعلان برای {User.objects.filter(is_active=True).count()} کاربر")
        self.stdout.write(self.style.SUCCESS(
            f"نسخهٔ {name} (کد {code}) ثبت شد؛ {'تازه' if created else 'به‌روز شد'}"))

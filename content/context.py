"""اطلاعات نسخهٔ اپ برای همهٔ صفحه‌ها."""
from django.core.cache import cache

FALLBACK = {"code": 1, "name": "1.0", "notes": [], "url": "/media/app/boxing-academy.apk", "at": None, "size": ""}


def _size_text():
    """اندازهٔ واقعی فایل APK روی سرور؛ اگر نبود خالی."""
    try:
        import os
        from django.conf import settings
        path = os.path.join(settings.MEDIA_ROOT, "app", "boxing-academy.apk")
        mb = os.path.getsize(path) / 1048576.0
        return ("%.1f مگابایت" % mb) if mb >= 1 else ("%d کیلوبایت" % int(mb * 1024))
    except Exception:
        return ""


def app_info(request):
    info = cache.get("app_release_current")
    if info is None:
        try:
            from content.models import AppRelease
            rel = AppRelease.current()
            if rel:
                info = {"code": rel.version_code, "name": rel.version_name,
                        "notes": rel.note_list, "url": rel.url, "at": rel.published_at,
                        "size": _size_text()}
            else:
                info = dict(FALLBACK)
        except Exception:
            info = dict(FALLBACK)
            info["size"] = _size_text()
        cache.set("app_release_current", info, 120)
    return {"app_release": info}

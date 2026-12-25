"""Context processor: شمارندهٔ اعلان‌های خوانده‌نشده در هدر سایت."""


def notifications(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    try:
        return {"unread_notifications": user.notifications.filter(is_read=False).count()}
    except Exception:  # noqa: BLE001 - جدول پیش از مهاجرت
        return {}

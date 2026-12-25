from django.contrib.auth import get_user_model
from django.shortcuts import redirect
from django.utils import timezone

# Pages a signed-in but not-yet-approved user may still open.
ALLOWED = ("/accounts/pending/", "/accounts/logout/", "/accounts/login/")


class LastSeenMiddleware:
    """Record activity (for the online list) and hold back unapproved accounts."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            if not getattr(user, "access_approved", True) and not request.path.startswith(ALLOWED):
                return redirect("pending")
            # One write every ~60s is enough for the online list.
            seen = user.last_seen
            if seen is None or (timezone.now() - seen).total_seconds() > 60:
                get_user_model().objects.filter(pk=user.pk).update(last_seen=timezone.now())
        return self.get_response(request)

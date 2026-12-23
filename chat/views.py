from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .engine import answer
from .models import ChatMessage


def _key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


@require_POST
def ask(request):
    text = request.POST.get("text", "").strip()
    if not text:
        return JsonResponse({"error": "empty"}, status=400)
    key = _key(request)
    ChatMessage.objects.create(session_key=key, role="user", text=text)
    reply = answer(text)
    ChatMessage.objects.create(session_key=key, role="bot", text=reply)
    return JsonResponse({"reply": reply})

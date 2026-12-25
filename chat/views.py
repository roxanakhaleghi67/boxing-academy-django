from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from .engine import answer, stream_answer
from .models import ChatMessage, TeamMessage

ONLINE_WINDOW = 300  # seconds a member counts as online


def _key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def online_users():
    since = timezone.now() - timedelta(seconds=ONLINE_WINDOW)
    return list(
        User.objects.filter(last_seen__gte=since, access_approved=True)
        .order_by("display_name", "username")[:40]
    )


@login_required
def team_room(request):
    """A shared room so the athletes can talk and see who is online."""
    if request.method == "POST":
        text = (request.POST.get("text") or "").strip()
        if text:
            TeamMessage.objects.create(sender=request.user, text=text[:1000])
        return redirect("team_chat")
    ctx = {
        "messages_list": TeamMessage.objects.select_related("sender")[:200],
        "online": online_users(),
        "online_count": len(online_users()),
    }
    return render(request, "pages/team_chat.html", ctx)


@login_required
def team_online(request):
    return JsonResponse({
        "online": [{"name": u.display_name or u.username, "username": u.username} for u in online_users()],
        "messages": [
            {"sender": m.sender.display_name or m.sender.username, "text": m.text,
             "at": m.created_at.strftime("%H:%M"), "mine": m.sender_id == request.user.id}
            for m in TeamMessage.objects.select_related("sender")[:200]
        ],
    })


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


@require_POST
def ask_stream(request):
    """Stream the assistant's reply so slow local models show live typing."""
    text = (request.POST.get("text") or "").strip()
    if not text:
        return JsonResponse({"error": "empty"}, status=400)
    key = _key(request)
    ChatMessage.objects.create(session_key=key, role="user", text=text)

    def gen():
        buf = []
        try:
            for piece in stream_answer(text):
                buf.append(piece)
                yield piece
        finally:
            reply = "".join(buf).strip()
            if reply:
                ChatMessage.objects.create(session_key=key, role="bot", text=reply)

    resp = StreamingHttpResponse(gen(), content_type="text/plain; charset=utf-8")
    resp["X-Accel-Buffering"] = "no"
    resp["Cache-Control"] = "no-cache"
    return resp

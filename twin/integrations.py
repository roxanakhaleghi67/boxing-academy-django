"""Send alerts/answers to the athlete's Telegram or WhatsApp (off unless a token is set)."""
import json
import urllib.request

from django.conf import settings


def _post_json(url, payload, headers=None):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def send_telegram(external_id, text):
    token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")
    if not token or not external_id:
        return False
    try:
        _post_json(f"https://api.telegram.org/bot{token}/sendMessage",
                   {"chat_id": external_id, "text": text})
        return True
    except Exception:
        return False


def send_whatsapp(external_id, text):
    token = getattr(settings, "WHATSAPP_TOKEN", "")
    phone_id = getattr(settings, "WHATSAPP_PHONE_ID", "")
    if not (token and phone_id and external_id):
        return False
    try:
        _post_json(
            f"https://graph.facebook.com/v20.0/{phone_id}/messages",
            {"messaging_product": "whatsapp", "to": external_id, "type": "text",
             "text": {"body": text}},
            {"Authorization": "Bearer " + token},
        )
        return True
    except Exception:
        return False


def notify(boxer, title, body):
    """Return (telegram_ok, whatsapp_ok) for every verified channel of this athlete."""
    text = f"{title}\n{body}"
    tg = wa = False
    for link in boxer.channel_links.filter(is_verified=True):
        if link.channel == link.Channel.TELEGRAM:
            tg = send_telegram(link.external_id, text) or tg
        elif link.channel == link.Channel.WHATSAPP:
            wa = send_whatsapp(link.external_id, text) or wa
    return tg, wa


def notify_coach(coach, title, body):
    profile = getattr(coach, "boxer", None)
    if profile:
        return notify(profile, title, body)
    return False, False

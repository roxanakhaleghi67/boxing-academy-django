"""خبرهای بوکس را از منابع موثق RSS می‌گیرد و در سایت ذخیره می‌کند.

روزانه از cron اجرا می‌شود. بدون کلید و بدون هزینهٔ هوش مصنوعی.
"""
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone as dt_timezone
from email.utils import parsedate_to_datetime
from urllib.request import Request, urlopen

from django.core.management.base import BaseCommand
from django.utils import timezone

from content.feeds import (BOXING_KEYWORDS, NEWS_EXCLUDE, NEWS_FEEDS, NEWS_PROXIES,
                           is_allowed_link, is_english)
from content.images import best_image
from content.models import NewsItem

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def clean_text(value):
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def parse_date(value):
    if not value:
        return timezone.now()
    try:
        dt = parsedate_to_datetime(value)
    except Exception:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except Exception:
            return timezone.now()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=dt_timezone.utc)
    return dt


def fetch(url):
    """Try the feed directly; when the server is blocked, go through a free
    read-only intermediary (a proxy). Returns the raw bytes."""
    headers = {
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    }
    last_error = None
    for candidate in [url] + [p.format(url=url) for p in NEWS_PROXIES]:
        try:
            req = Request(candidate, headers=headers)
            with urlopen(req, timeout=25) as resp:
                body = resp.read()
            if b"<rss" in body[:2000] or b"<feed" in body[:2000]:
                return body
            last_error = ValueError(f"not a feed ({candidate})")
        except Exception as exc:  # noqa: BLE001 - try the next hop
            last_error = exc
    raise last_error or ValueError("fetch failed")


def publisher_from_title(title, default):
    """Google News titles look like 'Headline - Publisher'."""
    if " - " in title:
        head, _, source = title.rpartition(" - ")
        if 0 < len(source) <= 40:
            return head.strip(), source.strip()
    return title, default


def feed_items(root):
    items = root.findall(".//item")
    if items:
        return items
    return root.findall(".//{http://www.w3.org/2005/Atom}entry")


def item_image(it):
    """First image the feed itself offers (enclosure / media:content / media:thumbnail
    / <img> in the description). Free: the publisher's own file, no generation cost."""
    for node in it.iter():
        tag = node.tag.split("}")[-1].lower()
        if tag in ("enclosure", "content", "thumbnail"):
            url = (node.get("url") or "").strip()
            kind = (node.get("type") or "").lower()
            if url and (tag != "enclosure" or kind.startswith("image") or url.lower().split("?")[0].endswith(
                    (".jpg", ".jpeg", ".png", ".webp"))):
                return url
    blob = it.findtext("description") or ""
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', blob)
    return m.group(1).strip() if m else ""


def item_link(it):
    link = (it.findtext("link") or "").strip()
    if link:
        return link
    node = it.find("{http://www.w3.org/2005/Atom}link")
    return (node.get("href") if node is not None else "") or ""


class Command(BaseCommand):
    help = "خبرهای بوکس را از منابع موثق RSS می‌گیرد و ذخیره می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=15, help="حداکثر خبر تازه از هر منبع")
        parser.add_argument("--dry-run", action="store_true", help="فقط بسنج، ذخیره نکن")

    def handle(self, *args, **options):
        limit = options["limit"]
        dry = options["dry_run"]
        image_budget = 12  # شبکه فقط برای چند خبر در هر اجرا، تا cron سریع بماند
        total = 0
        for feed in NEWS_FEEDS:
            try:
                root = ET.fromstring(fetch(feed["url"]))
            except Exception as exc:  # منبع قطع/فیلتر بود، بقیه ادامه پیدا کنند
                self.stderr.write(f"[{feed['name']}] دسترسی نشد: {exc}")
                continue
            created = 0
            for it in feed_items(root):
                if created >= limit:
                    break
                title = clean_text(it.findtext("title"))
                link = item_link(it)
                if not title or not link:
                    continue
                if not is_allowed_link(link) or not is_english(title):
                    continue
                source_name = feed["name"]
                if feed.get("split_source"):
                    title, source_name = publisher_from_title(title, source_name)
                haystack = (title + " " + (it.findtext("description") or "")).lower()
                if not any(k in haystack for k in BOXING_KEYWORDS):
                    continue
                if any(x in title.lower() for x in NEWS_EXCLUDE):
                    continue
                if NewsItem.objects.filter(title=title[:200]).exists() or NewsItem.objects.filter(source_url=link).exists():
                    continue
                image, credit = item_image(it), ""
                if not image and image_budget > 0:
                    image, credit = best_image(link, title)
                    image_budget -= 1
                description = clean_text(it.findtext("description"))
                # Google News description = title + publisher; keep only extra content
                for junk in (title, source_name):
                    if junk and junk in description:
                        description = description.replace(junk, " ")
                description = clean_text(description).strip(" -–|·")
                if len(description) < 40:
                    description = ""
                if not dry:
                    NewsItem.objects.create(
                        title=title[:200],
                        body=description[:600],
                        source_name=source_name[:80],
                        source_url=link,
                        published_at=parse_date(it.findtext("pubDate")
                                                or it.findtext("{http://www.w3.org/2005/Atom}updated")),
                        image_url=image[:500],
                        image_credit=credit[:200],
                        is_auto=True,
                    )
                created += 1
            total += created
            self.stdout.write(f"[{feed['name']}] {created} خبر تازه")
        cutoff = timezone.now() - timedelta(days=60)
        removed, _ = NewsItem.objects.filter(is_auto=True, published_at__lt=cutoff).delete()
        if removed:
            self.stdout.write(f"خبرهای قدیمی حذف شد: {removed}")
        self.stdout.write(self.style.SUCCESS(f"مجموع خبرهای تازه: {total}"))

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from .models import Article, NewsItem, Document, Feedback


def articles(request, kind=None):
    qs = Article.objects.all()
    if kind:
        qs = qs.filter(kind=kind)
    return render(request, "pages/articles.html", {"articles": qs, "kind": kind or ""})


def article_detail(request, slug):
    from config.seo import article_seo
    article = get_object_or_404(Article, slug=slug)
    return render(request, "pages/article.html", {
        "article": article, "page_seo": article_seo(request, article),
    })


def news(request):
    return render(request, "pages/news.html", {"news": NewsItem.objects.all()[:40]})


def documents(request):
    return render(request, "pages/documents.html", {"docs": Document.objects.all()})


def guide(request):
    """راهنمای سادهٔ ورزشکار برای عضویت و استفاده از امکانات سایت."""
    return render(request, "pages/guide.html")


def feedback(request):
    if request.method == "POST":
        Feedback.objects.create(
            name=request.POST.get("name", ""),
            email=request.POST.get("email", ""),
            kind=request.POST.get("kind", "suggestion"),
            message=request.POST.get("message", ""),
        )
        messages.success(request, "پیام شما ثبت شد. ممنون از بازخوردتان!")
        return redirect("feedback")
    return render(request, "pages/feedback.html")


# ---------------------------------------------------------------------------
# چکیده، ترجمهٔ کامل و تحلیل با مدل محلی
# ---------------------------------------------------------------------------
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .ai_tasks import STATUS_LABELS, start as ai_start_task


def _ai_object(kind, pk):
    from django.shortcuts import get_object_or_404

    from .models import Article, Document, NewsItem

    return get_object_or_404({"article": Article, "news": NewsItem, "document": Document}[kind], pk=pk)


@login_required
@require_POST
def ai_start(request, kind, pk, task):
    """شروع ترجمهٔ کامل یا تحلیل. کار در پس‌زمینه اجرا می‌شود."""
    obj = _ai_object(kind, pk)
    ok = ai_start_task(kind, obj.pk, task)
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"ok": ok, "status": "running" if ok else "failed"})
    return redirect(request.META.get("HTTP_REFERER") or f"/content/{kind}/{obj.pk}/")


def ai_status(request, kind, pk):
    obj = _ai_object(kind, pk)
    return JsonResponse({
        "id": obj.pk,
        "full": {"status": obj.full_status, "label": STATUS_LABELS.get(obj.full_status, ""),
                 "text": obj.full_fa},
        "analysis": {"status": obj.analysis_status,
                     "label": STATUS_LABELS.get(obj.analysis_status, ""),
                     "text": obj.analysis_fa},
    })


# ---------------------------------------------------------------------------
# دانش سرمربی: متنی که هوش مصنوعی اول از همه از آن استفاده می‌کند
# ---------------------------------------------------------------------------
def coach_method(request):
    from django.contrib import messages as msg

    coach = request.user.is_authenticated and (
        request.user.is_coach or request.user.is_admin_role)
    if request.method == "POST":
        if not coach:
            return redirect("login")
        title = (request.POST.get("title") or "").strip()
        if title:
            Document.objects.create(
                title=title, kind=Document.Kind.GUIDE, scope=Document.Scope.COACH,
                description=(request.POST.get("description") or "").strip()[:300],
                body=(request.POST.get("body") or "").strip(),
                author=(request.POST.get("author") or "").strip()[:80],
            )
            msg.success(request, "دانش سرمربی ثبت شد و از این لحظه در پاسخ‌های هوش مصنوعی اولویت دارد.")
        return redirect("coach_method")
    return render(request, "pages/coach_method.html", {
        "notes": Document.objects.filter(scope=Document.Scope.COACH),
        "can_edit": coach,
    })


# ---------------------------------------------------------------------------
# کتابخانهٔ حرکت: آموزش حرکت + مقایسهٔ حرکت ورزشکار با فیلم مرجع
# ---------------------------------------------------------------------------
def techniques(request, category=None):
    from .models import Technique

    qs = Technique.objects.filter(is_published=True)
    if category:
        qs = qs.filter(category=category)
    groups = []
    for key, label in Technique.Category.choices:
        items = [t for t in qs if t.category == key]
        if items:
            groups.append((label, items))
    return render(request, "pages/techniques.html", {
        "groups": groups, "category": category or "",
        "categories": Technique.Category.choices, "total": qs.count(),
    })


def technique_detail(request, slug):
    from django.shortcuts import get_object_or_404

    from .models import Technique

    tech = get_object_or_404(Technique, slug=slug)
    related = Technique.objects.filter(category=tech.category, is_published=True).exclude(pk=tech.pk)[:4]
    return render(request, "pages/technique.html", {"tech": tech, "related": related})


def _coach(request):
    return request.user.is_authenticated and (request.user.is_coach or request.user.is_admin_role)


def technique_manage(request, pk=None):
    from django.contrib import messages as msg
    from django.shortcuts import get_object_or_404

    from .models import Technique

    if not _coach(request):
        return redirect("login")
    tech = get_object_or_404(Technique, pk=pk) if pk else None
    if request.method == "POST":
        data = request.POST
        if tech is None:
            tech = Technique()
        tech.title = (data.get("title") or tech.title or "").strip()
        tech.category = data.get("category") or tech.category or Technique.Category.PUNCH
        tech.level = data.get("level") or tech.level or Technique.Level.BASIC
        tech.stance = data.get("stance") or tech.stance or Technique.Stance.ANY
        tech.summary = (data.get("summary") or "").strip()[:280]
        tech.description = (data.get("description") or "").strip()
        tech.key_points = (data.get("key_points") or "").strip()
        tech.common_mistakes = (data.get("common_mistakes") or "").strip()
        tech.coach_note = (data.get("coach_note") or "").strip()[:280]
        tech.video_url = (data.get("video_url") or "").strip()
        tech.is_published = bool(data.get("is_published"))
        tech.order = int(data.get("order") or 0)
        if data.get("video_url") and not data.get("video"):
            pass
        if request.FILES.get("video"):
            tech.video = request.FILES["video"]
        if request.FILES.get("ref_video"):
            tech.ref_video = request.FILES["ref_video"]
        if tech.title:
            tech.save()
            msg.success(request, "حرکت ذخیره شد.")
        return redirect("technique_detail", slug=tech.slug)
    return render(request, "pages/technique_form.html", {
        "tech": tech, "categories": Technique.Category.choices,
        "levels": Technique.Level.choices, "stances": Technique.Stance.choices,
        "all": Technique.objects.all()[:60],
    })


def technique_compare(request, slug):
    from django.shortcuts import get_object_or_404

    from .models import Technique

    tech = get_object_or_404(Technique, slug=slug)
    return render(request, "pages/technique_compare.html", {"tech": tech})


# ---------------------------------------------------------------------------
# منبع‌شناسی: نشان می‌دهد هر عدد رکورد از کجا آمده است
# ---------------------------------------------------------------------------
def sources(request):
    from academy.models import Benchmark

    rows = Benchmark.objects.exclude(evidence_value=None).order_by("metric", "title")
    empty = Benchmark.objects.filter(evidence_value=None)
    return render(request, "pages/sources.html", {"rows": rows, "empty": empty})


def system_intro(request):
    """صفحهٔ معرفی سیستم برای ارگان‌ها، فدراسیون‌ها و دانشگاه‌ها."""
    return render(request, "pages/system.html")

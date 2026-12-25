from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import BoxerProfile
from twin import services as twin_services

from academy.models import Term, Benchmark
from content.models import Article, NewsItem
from schedule.models import ClassSession
from shop.models import Product
from training.models import TrainingPlan, NutritionPlan


def _profile(user):
    return getattr(user, "boxer", None) if user.is_authenticated else None


def _trend_preview(boxer, limit=3):
    if not boxer:
        return None
    from academy import trends as trend_service

    report = trend_service.build_report(boxer)
    report["charts"] = report["charts"][:limit]
    report["twin_charts"] = report["twin_charts"][:limit - len(report["charts"])]
    return report


def _twin(boxer):
    if not boxer:
        return None
    try:
        from twin.services import current_twin
        return current_twin(boxer)
    except Exception:
        return None


def _alerts(boxer):
    if not boxer:
        return []
    try:
        return boxer.alerts.all()[:5]
    except Exception:
        return []


def home(request):
    ctx = {
        "terms": Term.objects.all(),
        "general_terms": Term.objects.filter(kind="general"),
        "special_terms": Term.objects.filter(kind="special"),
        "sessions": ClassSession.objects.select_related("coach")[:6],
        "products": (Product.objects.filter(is_featured=True)[:4] or Product.objects.all()[:4]),
        "articles": Article.objects.all()[:3],
        "news": NewsItem.objects.all()[:5],
        "benchmarks": Benchmark.objects.all()[:6],
    }
    return render(request, "pages/home.html", ctx)


def academy_view(request):
    return render(request, "pages/academy.html", {"terms": Term.objects.prefetch_related("tests")})


@login_required
def dashboard(request):
    boxer = _profile(request.user)
    scores = boxer.latest_scores if boxer else []
    ordered = sorted(scores, key=lambda s: -s.percent_of_intl)
    ctx = {
        "boxer": boxer,
        "scores": sorted(scores, key=lambda s: s.test.term.order),
        "strengths": ordered[:3],
        "weaknesses": list(reversed(ordered))[:3],
        "terms_progress": boxer.terms_progress if boxer else [],
        "training": TrainingPlan.objects.filter(boxer=boxer, status=TrainingPlan.Status.APPROVED).first() if boxer else None,
        "nutrition": NutritionPlan.objects.filter(boxer=boxer, status=TrainingPlan.Status.APPROVED).first() if boxer else None,
        "comments": boxer.comments.select_related("author")[:10] if boxer else [],
        "trend": _trend_preview(boxer),
        "pending_plans": (
            TrainingPlan.objects.filter(boxer=boxer, status=TrainingPlan.Status.AI).exists()
            or NutritionPlan.objects.filter(boxer=boxer, status=TrainingPlan.Status.AI).exists()
        ) if boxer else False,
        "benchmarks": Benchmark.objects.all(),
        "twin": _twin(boxer),
        "alerts": _alerts(boxer),
        "devices": boxer.devices.all() if boxer else [],
        "has_real": twin_services.has_real_data(boxer) if boxer else False,
        "last_real_at": (boxer.twin_snapshots.filter(source__in=twin_services.REAL_SOURCES)
                         .values_list("created_at", flat=True).first()) if boxer else None,
        "channels": boxer.channel_links.all() if boxer else [],
        "external_profiles": boxer.external_profiles.all() if boxer else [],
    }
    return render(request, "pages/dashboard.html", ctx)


def compare(request):
    boxer = _profile(request.user)
    scores = boxer.latest_scores if boxer else []
    ctx = {
        "benchmarks": Benchmark.objects.all(),
        "scores": sorted(scores, key=lambda s: s.test.term.order),
        "boxer": boxer,
    }
    return render(request, "pages/compare.html", ctx)


# ---------------------------------------------------------------------------
# روند شاخص‌ها: نمودار، تحلیل و دانلود داده
# ---------------------------------------------------------------------------
def _target_boxer(request, boxer_id=None):
    """ورزشکار هدف: خود کاربر، یا هر ورزشکار برای کسی که اجازهٔ مشاهده دارد."""
    if boxer_id:
        own = _profile(request.user)
        if own and own.pk == boxer_id:
            return own
        if not request.user.can_view_all_profiles:
            return None
        return get_object_or_404(BoxerProfile, pk=boxer_id)
    return _profile(request.user)


@login_required
def trends(request, boxer_id=None):
    from academy import trends as trend_service

    boxer = _target_boxer(request, boxer_id)
    if not boxer:
        messages.error(request, "پروفایل ورزشکار پیدا نشد.")
        return redirect("dashboard")
    report = trend_service.build_report(boxer)
    return render(request, "pages/trends.html", {
        "boxer": boxer, "report": report,
        "can_see_others": request.user.can_view_all_profiles,
        "athletes": BoxerProfile.objects.select_related("user")[:60] if request.user.can_view_all_profiles else [],
    })


@login_required
def trend_ai_start(request, boxer_id=None):
    from academy import trends as trend_service

    boxer = _target_boxer(request, boxer_id)
    if request.method == "POST" and boxer:
        trend_service.start_ai(boxer)
    if not boxer:
        return redirect("dashboard")
    if request.user.can_view_all_profiles:
        return redirect("trends_for", boxer_id=boxer.pk)
    return redirect("trends")


@login_required
def trend_ai_status(request, boxer_id=None):
    from django.http import JsonResponse

    boxer = _target_boxer(request, boxer_id)
    if not boxer:
        return JsonResponse({"status": "", "text": ""})
    return JsonResponse({"status": boxer.trend_status, "text": boxer.trend_analysis,
                         "when": boxer.trend_at.strftime("%Y/%m/%d %H:%M") if boxer.trend_at else ""})


@login_required
def export_data(request, boxer_id=None):
    """خانهٔ دادهٔ ورزشکار: CSV یا JSON برای تحلیل شخصی یا پژوهش."""
    import json

    from django.http import HttpResponse
    from django.utils import timezone

    from academy import trends as trend_service

    boxer = _target_boxer(request, boxer_id)
    if not boxer:
        return redirect("dashboard")
    report = trend_service.build_report(boxer)
    report["generated_at"] = timezone.now().strftime("%Y/%m/%d %H:%M")
    fmt = (request.GET.get("format") or "csv").lower()
    stamp = timezone.now().strftime("%Y%m%d")
    if fmt == "json":
        payload = {
            "athlete": str(boxer),
            "generated_at": report["generated_at"],
            "summary": report["summary"],
            "series": [
                {"title": c["title"], "unit": c["unit"], "points": [
                    {"date": str(d), "value": v} for d, v in c["points"]]}
                for c in report["charts"] + report["twin_charts"]
            ],
        }
        response = HttpResponse(json.dumps(payload, ensure_ascii=False, indent=2),
                                content_type="application/json; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{boxer.user.username}-data-{stamp}.json"'
        return response
    response = HttpResponse(trend_service.as_csv(report, boxer),
                            content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{boxer.user.username}-data-{stamp}.csv"'
    return response

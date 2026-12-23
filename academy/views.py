from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from academy.models import Term, Benchmark
from content.models import Article, NewsItem
from schedule.models import ClassSession
from shop.models import Product
from training.models import TrainingPlan, NutritionPlan


def _profile(user):
    return getattr(user, "boxer", None) if user.is_authenticated else None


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
        "training": TrainingPlan.objects.filter(boxer=boxer).first() if boxer else None,
        "nutrition": NutritionPlan.objects.filter(boxer=boxer).first() if boxer else None,
        "benchmarks": Benchmark.objects.all(),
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

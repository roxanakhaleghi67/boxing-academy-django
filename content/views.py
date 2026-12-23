from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from .models import Article, NewsItem, Document, Feedback


def articles(request, kind=None):
    qs = Article.objects.all()
    if kind:
        qs = qs.filter(kind=kind)
    return render(request, "pages/articles.html", {"articles": qs, "kind": kind or ""})


def article_detail(request, slug):
    return render(request, "pages/article.html", {"article": get_object_or_404(Article, slug=slug)})


def news(request):
    return render(request, "pages/news.html", {"news": NewsItem.objects.all()})


def documents(request):
    return render(request, "pages/documents.html", {"docs": Document.objects.all()})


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

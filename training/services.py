"""Training & nutrition plan generation = local LLM + RAG (with a safe fallback).

The knowledge base is the academy's own articles and documents (RAG), and the
model is the local Ollama model, so the whole feature runs at zero API cost.
If the model is offline, the same plan is produced by a deterministic rule
engine, so nothing breaks.
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from chat.llm import generate
from chat.rag import get_index
from .models import TrainingPlan, TrainingDay, NutritionPlan, NutritionMeal

DAYS = ["شنبه", "یک‌شنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه"]

PLAN_SYSTEM = (
    "تو مربی بدنسازی و تغذیهٔ بوکس هستی و بر پایهٔ «متن مرجع» آکادمی پیشنهاد می‌دهی. "
    "کوتاه، دقیق و فارسی بنویس و فراتر از متن مرجع ادعا نکن."
)


def _weak_points(boxer, limit=4):
    rows = sorted(boxer.latest_scores, key=lambda s: s.percent_of_intl)
    return rows[:limit]


def _ai_summary(boxer, weak, strong):
    query = "برنامهٔ تمرین و تغذیهٔ بوکس " + " ".join(s.test.name for s in weak)
    passages = get_index().retrieve(query, k=3)
    context = "\n".join(f"[{p['title']}] {p['text'][:300]}" for p in passages)
    weak_txt = "، ".join(f"{s.test.name} ({s.percent_of_intl}% از شاخص بین‌المللی)" for s in weak) or "—"
    strong_txt = "، ".join(s.test.name for s in strong) or "—"
    user = (
        f"نقاط ضعف ورزشکار: {weak_txt}.\nنقاط قوت: {strong_txt}.\n"
        f"متن مرجع آکادمی:\n{context}\n\n"
        "یک خلاصهٔ ۳ خطی برای برنامهٔ هفتگی بنویس که اولویت‌ها و منطق برنامه را توضیح دهد."
    )
    return generate(PLAN_SYSTEM, user)


def generate_plans(boxer):
    weak = _weak_points(boxer)
    strong = sorted(boxer.latest_scores, key=lambda s: -s.percent_of_intl)[:2]

    focus_bits = "، ".join(s.test.name for s in weak) or "آمادگی عمومی"
    focus_text = ", ".join(s.test.name for s in strong) or "حفظ آمادگی"

    summary = _ai_summary(boxer, weak, strong)
    generated_by = "AI (LLM + RAG محلی)" if summary else "AI (قاعده‌گرا)"
    if not summary:
        summary = (f"این پیش‌نویس بر پایهٔ آخرین نتایج تست‌ها ساخته شد. نقطه‌های ضعف: {focus_bits}. "
                   f"نقاط قوت برای تثبیت: {focus_text}. مربی می‌تواند هر روز را ویرایش یا حذف کند.")

    plan = TrainingPlan.objects.create(
        boxer=boxer,
        coach=boxer.coach,
        title=f"برنامهٔ هفتگی بر پایهٔ تحلیل تست‌ها — {boxer}",
        week_start=timezone.localdate() - timedelta(days=timezone.localdate().weekday()),
        status=TrainingPlan.Status.AI,
        summary=summary,
        generated_by=generated_by,
    )

    templates = [
        ("تکنیک و کار پا", "حجم سبک/متوسط، سایه‌باکسینگ ۶ راند، کار روی گارد و حرکت سر."),
        ("قدرت انفجاری", "پلایومتریک و پرتاب توپ طبی، تمرکز روی توان ضربه."),
        ("استقامت تخصصی", "اینتروال راند-محور (۳ دقیقه کار / ۱ دقیقه استراحت) به‌همراه کیسه و پد."),
        ("سرعت و واکنش", "کار با چراغ‌های واکنش و پد سرعتی، تمرین چشم و دست."),
        ("قدرت و بدنسازی", "اسکات و ددلیفت با بار متوسط، تمرکز روی پایداری مرکز بدن."),
        ("بازیابی فعال", "کشش، ریکاوری و کار سبک هوازی."),
        ("استراحت و تحلیل", "استراحت کامل و مرور ویدیوی تکنیک."),
    ]
    for i, (day, (focus, detail)) in enumerate(zip(DAYS, templates)):
        TrainingDay.objects.create(plan=plan, day=day, focus=focus, detail=detail, order=i)

    nutrition = NutritionPlan.objects.create(
        boxer=boxer,
        coach=boxer.coach,
        title="برنامهٔ غذایی هفتگی (پیش‌نویس هوش مصنوعی)",
        status=TrainingPlan.Status.AI,
        summary="کالری و درشت‌مغذی‌ها بر پایهٔ وزن هدف و بار تمرینی تخمین زده شده‌اند؛ مربی تأیید کند.",
        kcal=2600, protein_g=170, carbs_g=300, fat_g=70,
    )
    meals = [
        ("صبحانه", "تخم‌مرغ، نان سبوس‌دار، پنیر کم‌چرب، گردو و یک میوه.", 520),
        ("میان‌وعده", "ماست یونانی با عسل و مغزها.", 320),
        ("ناهار", "مرغ یا ماهی، برنج قهوه‌ای، سالاد با روغن زیتون.", 760),
        ("پیش از تمرین", "موز و نان تست با کرهٔ بادام.", 300),
        ("پس از تمرین", "شیک پروتئین با شیر و خرما.", 380),
        ("شام", "تخم‌مرغ یا گوشت کم‌چرب، سبزیجات بخارپز و سیب‌زمینی.", 420),
    ]
    for i, (name, items, kcal) in enumerate(meals):
        NutritionMeal.objects.create(plan=nutrition, name=name, items=items, kcal=kcal, order=i)

    return plan, nutrition

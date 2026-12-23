"""Rule-based stand-in for the AI plan generator.

In production ``generate_plans`` calls a model API on the server (the browser
never holds the key). This demo version analyses the boxer's latest test scores
and produces a deterministic weekly training plan and a nutrition plan in the
same shape, so the whole review-and-approve flow works offline.
"""
from datetime import timedelta

from django.utils import timezone

from academy.models import TestScore
from .models import TrainingPlan, TrainingDay, NutritionPlan, NutritionMeal

DAYS = ["شنبه", "یک‌شنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه"]


def _weak_points(boxer, limit=4):
    rows = []
    for s in boxer.latest_scores:
        rows.append((s.percent_of_intl, s))
    rows.sort(key=lambda r: r[0])
    return [s for _, s in rows[:limit]]


def generate_plans(boxer):
    weak = _weak_points(boxer)
    strong = sorted(boxer.latest_scores, key=lambda s: -s.percent_of_intl)[:2]

    focus_bits = "، ".join(s.test.name for s in weak) or "آمادگی عمومی"
    focus_text = ", ".join(s.test.name for s in strong) or "حفظ آمادگی"

    plan = TrainingPlan.objects.create(
        boxer=boxer,
        coach=boxer.coach,
        title=f"برنامهٔ هفتگی بر پایهٔ تحلیل تست‌ها — {boxer}",
        week_start=timezone.localdate() - timedelta(days=timezone.localdate().weekday()),
        status=TrainingPlan.Status.AI,
        summary=(f"این پیش‌نویس بر پایهٔ آخرین نتایج تست‌ها ساخته شد. نقطه‌های ضعف: {focus_bits}. "
                 f"نقاط قوت برای تثبیت: {focus_text}. مربی می‌تواند هر روز را ویرایش یا حذف کند."),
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

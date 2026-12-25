"""Seed the boxing academy demo with realistic, clearly-labelled sample data."""
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User, BoxerProfile, Role
from academy.models import Term, Test, TestScore, Benchmark
from content.models import Article, NewsItem, Document, Feedback
from schedule.models import ClassSession
from shop.models import Category, Product
from training.models import TrainingPlan, NutritionPlan
from training.services import generate_plans
from twin.models import Alert, ChannelLink, Device, ExternalProfile, TwinSnapshot, WhatIfScenario
from twin import services as twin_services

TERMS = [
    ("G1", "پایه و آمادگی عمومی", "general", [
        ("دوی ۳۰۰۰ متر", "دقیقه", "lower", 11.0, 9.5),
        ("شنا سوئدی", "تکرار", "higher", 50, 70),
        ("اسکات", "تکرار", "higher", 60, 80),
        ("انعطاف تنه", "سانتی‌متر", "higher", 30, 40),
    ]),
    ("G2", "قدرت و مرکز بدن", "general", [
        ("ددلیفت", "کیلوگرم", "higher", 120, 160),
        ("پلانک", "ثانیه", "higher", 120, 180),
        ("پرش عمودی", "سانتی‌متر", "higher", 50, 65),
    ]),
    ("G3", "سرعت و چابکی", "general", [
        ("دوی ۳۰ متر", "ثانیه", "lower", 4.4, 4.0),
        ("چابکی ایلینوی", "ثانیه", "lower", 16.5, 15.0),
        ("زمان واکنش", "ثانیه", "lower", 0.25, 0.18),
    ]),
    ("G4", "تکنیک پایه", "general", [
        ("نمرهٔ تکنیک پایه", "نمره", "higher", 15, 19),
        ("دقت ضربه", "درصد", "higher", 70, 90),
    ]),
    ("G5", "آمادگی رینگ", "general", [
        ("راند کار پیوسته", "راند", "higher", 8, 12),
        ("ضربان بازیابی", "ضربه/دقیقه", "lower", 60, 45),
    ]),
    ("S1", "تخصصی پایه", "special", [
        ("توان ضربه", "امتیاز", "higher", 5000, 8000),
        ("تنوع ترکیب", "تعداد", "higher", 6, 10),
    ]),
    ("S2", "تخصصی قهرمانی", "special", [
        ("راند اینتروال", "راند", "higher", 20, 30),
        ("قدرت مشت", "امتیاز", "higher", 200, 320),
    ]),
    ("S3", "تخصصی پیشرفته", "special", [
        ("دفاع و ضدحمله", "نمره", "higher", 14, 19),
        ("مدیریت رینگ", "نمره", "higher", 13, 19),
    ]),
    ("S4", "تخصصی مسابقه", "special", [
        ("اسپارینگ کنترل‌شده", "راند", "higher", 6, 10),
        ("تمرکز و تصمیم", "نمره", "higher", 13, 18),
    ]),
    ("S5", "تخصصی نخبه", "special", [
        ("عملکرد در رکورد", "درصد", "higher", 85, 100),
        ("آمادگی المپیک", "نمره", "higher", 80, 100),
    ]),
]

BENCHMARKS = [
    ("punch", "توان و سرعت ضربه", "امتیاز", 4000, 6000, 8000, "higher"),
    ("aerobic", "استقامت هوازی (VO2max)", "ml/kg/min", 50, 60, 70, "higher"),
    ("strength", "قدرت پایه", "کیلوگرم", 100, 140, 170, "higher"),
    ("speed", "سرعت (دوی ۳۰ متر)", "ثانیه", 4.5, 4.2, 4.0, "lower"),
    ("agility", "چابکی (ایلینوی)", "ثانیه", 16.8, 15.8, 15.0, "lower"),
    ("reaction", "زمان واکنش", "ثانیه", 0.30, 0.22, 0.18, "lower"),
    ("body", "درصد چربی بدن", "درصد", 14, 9, 6, "lower"),
]

PRODUCTS = [
    ("دستکش و بانداژ", [
        ("دستکش بوکس چرم حرفه‌ای", 2_450_000, 2_900_000, "دستکش ۱۲ اونس با بند چرمی و فوم چندلایه."),
        ("بانداژ دست ۴.۵ متری", 320_000, None, "بانداژ کشی با بند انگشتی."),
    ]),
    ("حفاظ و ایمنی", [
        ("هدگیر حرفه‌ای", 1_850_000, 2_100_000, "هدگیر با محافظ گونه و پیشانی."),
        ("محافظ دهان قالب‌گیری", 450_000, None, "محافظ دهان دو لایه."),
    ]),
    ("تجهیزات تمرین", [
        ("کیسهٔ بوکس ایستاده", 5_900_000, 6_800_000, "کیسهٔ سنگین با پایه و پایدارکننده."),
        ("طناب سرعت", 280_000, None, "طناب با بلبرینگ و دستهٔ سبک."),
    ]),
    ("مکمل", [
        ("شیک پروتئین وی", 1_150_000, 1_350_000, "پروتئین وی برای ریکاوری پس از تمرین."),
    ]),
]

ARTICLES = [
    ("scientific", "اثر تمرین اینتروال راند-محور بر آمادگی هوازی بوکسور", "پژوهش‌ها نشان می‌دهند تمرین اینتروال با نسبت ۳ دقیقه کار و ۱ دقیقه استراحت، آمادگی ویژهٔ رینگ را بهتر از دوی پیوسته بهبود می‌دهد.", "محتوای این بخش نمونه است و در نسخهٔ نهایی با مقالات علمی و منابع معتبر تکمیل می‌شود."),
    ("analysis", "تحلیل سبک مبارزهٔ اورتودکس در برابر ساوت‌پاو", "زاویهٔ گارد، فاصلهٔ مبارزه و انتخاب ضربه در دو سبک تفاوت‌های کلیدی دارد.", "متن تحلیلی نمونه."),
    ("nutrition", "تغذیه و ریکاوری در دورهٔ کاهش وزن بوکسور", "کاهش وزن امن باید تدریجی باشد و پروتئین کافی برای حفظ عضله دریافت شود.", "متن نمونه؛ توصیه‌ها باید با نظر متخصص تغذیه تنظیم شود."),
]

NEWS = [
    "برنامهٔ مسابقات انتخابی فصل جدید اعلام شد",
    "اردوی آماده‌سازی تیم ملی آغاز شد",
    "تغییرات تازه در قوانین داوری آماتور",
    "قهرمانی جهان؛ نگاهی به وزن‌های سبک",
]

DOCUMENTS = [
    ("قوانین داوری آماتور (نمونه)", "judging", "خلاصهٔ قوانین شمارش، امتیازدهی و تخلفات در مسابقات آماتور.", ""),
    ("مقررات باشگاه و آکادمی", "rules", "قوانین حضور، انضباط و ایمنی در سالن.", ""),
    ("فرم پزشکی و رضایت‌نامه", "form", "فرم ارزیابی سلامت پیش از شروع تمرین.", ""),
    ("راهنمای ترم‌بندی و ارتقا", "guide", "نحوهٔ ارتقای ورزشکار بین ترم‌های عمومی و تخصصی.", ""),
]


class Command(BaseCommand):
    help = "Seed the boxing academy demo data (sample, illustrative)."

    def handle(self, *args, **options):
        Test.objects.all().delete(); Term.objects.all().delete()
        Benchmark.objects.all().delete()
        Category.objects.all().delete(); Product.objects.all().delete()
        ClassSession.objects.all().delete()
        Article.objects.all().delete(); NewsItem.objects.all().delete()
        Document.objects.all().delete(); Feedback.objects.all().delete()
        TrainingPlan.objects.all().delete(); NutritionPlan.objects.all().delete()
        Alert.objects.all().delete(); TwinSnapshot.objects.all().delete()
        WhatIfScenario.objects.all().delete(); Device.objects.all().delete()
        ChannelLink.objects.all().delete(); ExternalProfile.objects.all().delete()

        # terms + tests
        tests = []
        for order, (code, title, kind, rows) in enumerate(TERMS, start=1):
            term = Term.objects.create(code=code, title=title, kind=kind, order=order,
                                       description="ترم مصوب آکادمی با تست‌ها و نمره‌بندی اختصاصی.")
            for i, (name, unit, direction, intl, oly) in enumerate(rows, start=1):
                t = Test.objects.create(term=term, name=name, unit=unit, direction=direction,
                                        intl_standard=Decimal(str(intl)), olympic_record=Decimal(str(oly)),
                                        is_sample_data=True, note="دادهٔ نمونه")
                tests.append(t)

        for i, (metric, title, unit, a, e, o, direction) in enumerate(BENCHMARKS, start=1):
            Benchmark.objects.create(metric=metric, title=title, unit=unit, direction=direction,
                                     amateur_standard=Decimal(str(a)), elite_standard=Decimal(str(e)),
                                     olympic_reference=Decimal(str(o)), is_sample_data=True)

        # users
        coach, _ = User.objects.get_or_create(username="coach", defaults={"display_name": "مربی آکادمی", "first_name": "کامران"})
        coach.display_name = "مربی آکادمی"; coach.set_password("demo12345"); coach.access_approved = True; coach.save()
        coach.roles.set([Role.objects.get(name="coach")])
        manager, _ = User.objects.get_or_create(username="manager", defaults={"display_name": "مدیر آکادمی"})
        manager.set_password("demo12345"); manager.is_staff = True; manager.is_superuser = True; manager.access_approved = True; manager.save()
        manager.roles.set([Role.objects.get(name="admin"), Role.objects.get(name="head_coach")])

        boxer_user, _ = User.objects.get_or_create(username="boxer", defaults={"display_name": "آرش رضایی", "first_name": "آرش", "last_name": "رضایی"})
        boxer_user.display_name = "آرش رضایی"; boxer_user.set_password("demo12345"); boxer_user.access_approved = True; boxer_user.save()
        boxer_user.roles.set([Role.objects.get(name="athlete")])
        boxer, _ = BoxerProfile.objects.get_or_create(user=boxer_user, defaults={
            "height_cm": 178, "weight_kg": Decimal("75.0"), "birth_date": date(2001, 5, 12), "sex": "male",
            "branch": "champion", "weight_class": "۷۵ کیلوگرم", "city": "تهران",
            "coach": coach, "current_term": Term.objects.get(code="S1"),
        })
        boxer.coach = coach; boxer.current_term = Term.objects.get(code="S1"); boxer.save()

        # scores across three dates to show a rising trend
        today = timezone.localdate()
        picks = tests[:6] + tests[6:10] + tests[10:13]
        for idx, t in enumerate(picks):
            oly = float(t.olympic_record or t.intl_standard or 1)
            for step, frac in enumerate((0.62, 0.78, 0.9)):
                val = oly * frac if t.direction == "higher" else oly / frac
                TestScore.objects.create(boxer=boxer, test=t,
                                         date=today - timedelta(days=(3 - step) * 30),
                                         value=Decimal(str(round(val, 2))))

        # plans: one approved (visible to the athlete) + one fresh AI draft (coach review)
        generate_plans(boxer)
        for tp in TrainingPlan.objects.filter(boxer=boxer):
            tp.status = TrainingPlan.Status.APPROVED; tp.coach = coach
            tp.coach_note = "روز چهارشنبه شدت را کم کن و روی کار پا تمرکز کن."
            tp.approved_at = timezone.now(); tp.save()
        for np in NutritionPlan.objects.filter(boxer=boxer):
            np.status = TrainingPlan.Status.APPROVED; np.coach = coach
            np.coach_note = "پروتئین را حفظ کن و آب کافی بنوش."
            np.approved_at = timezone.now(); np.save()
        generate_plans(boxer)  # leaves a new AI draft waiting for the coach

        # digital twin: devices, channels, external profiles, a snapshot and a sample scenario
        Device.objects.create(boxer=boxer, kind="phone", name="گوشی آرش", provider="Samsung",
                              is_connected=True, battery_pct=76, last_sync=timezone.now())
        Device.objects.create(boxer=boxer, kind="watch", name="ساعت هوشمند", provider="Garmin",
                              is_connected=True, battery_pct=54, last_sync=timezone.now())
        ChannelLink.objects.create(boxer=boxer, channel="telegram", handle="@arash", code="DEMO01",
                                   is_verified=True, external_id="demo-boxer-telegram", verified_at=timezone.now())
        ChannelLink.objects.create(boxer=boxer, channel="whatsapp", handle="09120000000", code="DEMO02")
        ExternalProfile.objects.create(boxer=boxer, platform="championship", title="پروفایل سامانهٔ قهرمانی",
                                       url="https://example.com/championship/arash", is_verified=True)
        ExternalProfile.objects.create(boxer=boxer, platform="federation", title="پروفایل فدراسیون بوکس",
                                       url="https://example.com/federation/arash", is_verified=True)
        snap = twin_services.build_snapshot(boxer, source="seed", note="وضعیت نمونه")
        twin_services.check_alerts(boxer, snap)
        params = {"sleep_h": 8.5, "intensity": 10, "kcal_delta": 200, "weight_cut": 1, "rest_days": 1}
        WhatIfScenario.objects.create(boxer=boxer, name="خواب بهتر + کاهش وزن آرام",
                                      params=params, result=twin_services.simulate(boxer, params))

        # a second athlete in the warning zone, to show alerts and the coach dashboard
        sara_user, _ = User.objects.get_or_create(username="sara", defaults={"display_name": "سارا محمدی"})
        sara_user.display_name = "سارا محمدی"; sara_user.set_password("demo12345"); sara_user.access_approved = True; sara_user.save()
        sara_user.roles.set([Role.objects.get(name="athlete")])
        sara, _ = BoxerProfile.objects.get_or_create(user=sara_user, defaults={
            "height_cm": 168, "weight_kg": Decimal("60.0"), "branch": "general", "sex": "female",
            "weight_class": "۶۰ کیلوگرم", "city": "تهران", "coach": coach,
        })
        sara.branch = "general"; sara.coach = coach; sara.current_term = Term.objects.get(code="G3"); sara.save()
        for t in tests[:6]:
            ref = float(t.olympic_record or t.intl_standard or 1)
            val = ref * 0.42 if t.direction == "higher" else ref / 0.42
            TestScore.objects.create(boxer=sara, test=t, date=today, value=Decimal(str(round(val, 2))))
        ChannelLink.objects.create(boxer=sara, channel="telegram", handle="@sara", code="DEMO03",
                                   is_verified=True, external_id="demo-sara-telegram", verified_at=timezone.now())
        snap2 = twin_services.build_snapshot(sara, source="seed", note="وضعیت نمونهٔ هشدار")
        twin_services.check_alerts(sara, snap2)

        # classes
        for name, wd, sh, eh, level, cap in [
            ("کلاس مبتدی بوکس", 0, "17:00", "18:30", "ترم عمومی", 18),
            ("تمرین تکنیک و پد", 1, "18:00", "19:30", "ترم تخصصی", 14),
            ("بدنسازی تخصصی بوکس", 2, "19:00", "20:30", "همه", 20),
            ("اسپارینگ کنترل‌شده", 3, "20:00", "21:30", "قهرمانی", 10),
            ("سایه‌باکسینگ و کار پا", 4, "17:30", "18:30", "ترم عمومی", 22),
            ("کلاس حرفه‌ای رینگ", 5, "10:00", "11:30", "قهرمانی", 12),
        ]:
            ClassSession.objects.create(name=name, coach=coach, weekday=wd,
                                        start_time=f"{sh}:00", end_time=f"{eh}:00",
                                        level=level, capacity=cap, branch="all",
                                        description="جلسهٔ تمرینی زیر نظر مربی آکادمی.")

        # shop
        for cname, rows in PRODUCTS:
            cat = Category.objects.create(name=cname)
            for name, price, old, short in rows:
                Product.objects.create(category=cat, name=name, price=price, old_price=old,
                                       short=short, description=short, rating=Decimal("4.7"),
                                       stock=12, is_featured=True, image_url="")

        # content
        for i, (kind, title, summary, body) in enumerate(ARTICLES):
            Article.objects.create(kind=kind, title=title, summary=summary, body=body,
                                   author="تحریریهٔ آکادمی", read_minutes=6,
                                   published_at=today - timedelta(days=i * 5), is_featured=(i == 0))
        for i, title in enumerate(NEWS):
            NewsItem.objects.create(title=title, body="توضیح کوتاه خبر نمونه.",
                                    source_name="منبع نمونه", published_at=timezone.now() - timedelta(hours=i * 7),
                                    is_pinned=(i == 0))
        for title, kind, desc, url in DOCUMENTS:
            Document.objects.create(title=title, kind=kind, description=desc, url=url,
                                    body="این متن نمونه است و در نسخهٔ نهایی با فایل رسمی جایگزین می‌شود.")
        Feedback.objects.create(name="نمونهٔ بازدیدکننده", kind="suggestion", message="پیشنهاد نمونه برای تست بخش بازخورد.")

        self.stdout.write(self.style.SUCCESS("Demo data seeded. Users: coach/boxer/manager, password: demo12345"))

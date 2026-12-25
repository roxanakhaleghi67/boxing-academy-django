"""ردیف‌های جدول رکورد را برای پارامترهای مدرن بوکس می‌سازد (idempotent).

مقدار آماتور/نخبه/المپیک خالی می‌ماند تا با منبع علمی پر شود؛ عدد ساختگی
نمی‌نویسیم. دستور fetch_records همین ردیف‌ها را به Europe PMC وصل می‌کند.
"""
from django.core.management.base import BaseCommand

from academy.models import Benchmark
from academy.records import DETAILS, SPECS


# ردیف‌های نمونهٔ اولیه که عدد ساختگی داشتند: عدد پاک می‌شود تا فقط دادهٔ
# مستند در جدول بماند. ردیف‌های تکراری هم حذف می‌شوند.
LEGACY_TITLES = [
    "توان و سرعت ضربه", "استقامت هوازی (VO2max)", "قدرت پایه",
    "سرعت (دوی ۳۰ متر)", "چابکی (ایلینوی)", "زمان واکنش", "درصد چربی بدن",
]
OBSOLETE_TITLES = ["نرخ ضربه در ۱۰ ثانیه"]
RENAME = {"استقامت هوازی (VO2max)": "استقامت هوازی (آزمون هوازی)"}

# تعریف و فرمول ردیف‌های آزمون‌محور (غیر از پارامترهای علمی سنجیده‌شده)
TEST_DETAILS = {
    "توان و سرعت ضربه": {
        "definition": "امتیاز ترکیبی توان و سرعت ضربه از آزمون‌های انفجاری بوکس (پرتاب، پرش، ضربهٔ پیاپی) که نشان می‌دهد قدرت تولید نیرو با چه سرعتی انجام می‌شود.",
        "formula": "امتیاز = (مقدار ورزشکار ÷ رکورد مرجع) × ۱۰۰",
        "measured_by": "آزمون‌های توان انفجاری باشگاه و مقایسه با رکورد مرجع؛ امتیاز نسبی.",
    },
    "استقامت هوازی (آزمون هوازی)": {
        "definition": "ظرفیت دستگاه هوازی در آزمون میدانی؛ توان حفظ شدت در راندهای پیاپی را نشان می‌دهد.",
        "formula": "برآورد VO2max = f(مسافت/زمان آزمون)؛ درصد = مقدار ورزشکار ÷ مقدار مرجع × ۱۰۰",
        "measured_by": "آزمون میدانی هوازی (دوی/شاتل) و تبدیل به درصد نسبت به مرجع.",
    },
    "قدرت پایه": {
        "definition": "بیشترین نیرویی که گروه عضلانی اصلی در یک تکرار بیشینه تولید می‌کند؛ پایهٔ قدرت ضربه و مقاومت در کلینچ.",
        "formula": "1RM برآوردی (Epley): 1RM = w × (1 + r ÷ 30)",
        "measured_by": "تست ۱RM یا آزمون زیربیشینه و فرمول برآورد؛ بر حسب کیلوگرم.",
    },
    "سرعت (دوی ۳۰ متر)": {
        "definition": "سرعت خطی در مسافت کوتاه؛ برای ورود، خروج و گرفتن فاصله در رینگ.",
        "formula": "v = d ÷ t   (سرعت میانگین = ۳۰ متر ÷ زمان)",
        "measured_by": "کرنومتر یا فتوسل؛ بر حسب ثانیه.",
    },
    "چابکی (ایلینوی)": {
        "definition": "توان تغییر مسیر سریع با حفظ تعادل؛ در کار پا و دفاع با حرکت پا مهم است.",
        "formula": "زمان کل مسیر آزمون ایلینوی (ثانیه)",
        "measured_by": "آزمون چابکی ایلینوی با مخروط؛ بر حسب ثانیه.",
    },
}


class Command(BaseCommand):
    help = "ردیف‌های پارامترهای مدرن بوکس را در جدول رکورد می‌سازد."

    def handle(self, *args, **options):
        removed = Benchmark.objects.filter(title__in=OBSOLETE_TITLES).delete()[0]
        for old, new in RENAME.items():
            Benchmark.objects.filter(title=old).update(title=new)
        cleared = Benchmark.objects.filter(title__in=[
            RENAME.get(t, t) for t in LEGACY_TITLES
        ]).update(amateur_standard=None, elite_standard=None, olympic_reference=None)
        for title, detail in TEST_DETAILS.items():
            Benchmark.objects.filter(title=title).update(
                definition=detail["definition"], formula=detail["formula"],
                measured_by=detail["measured_by"])
        created = 0
        for spec in SPECS:
            obj, made = Benchmark.objects.get_or_create(
                title=spec["title"],
                defaults={"metric": spec["metric"], "unit": spec["unit"]},
            )
            fields = []
            if obj.metric != spec["metric"]:
                obj.metric = spec["metric"]
                fields.append("metric")
            if obj.unit != spec["unit"]:
                obj.unit = spec["unit"]
                fields.append("unit")
            detail = DETAILS.get(spec["key"], {})
            for attr, key in (("definition", "definition"), ("formula", "formula"),
                              ("measured_by", "measure")):
                if detail.get(key) and getattr(obj, attr) != detail[key]:
                    setattr(obj, attr, detail[key])
                    fields.append(attr)
            if fields:
                obj.save(update_fields=fields)
            created += int(made)
        self.stdout.write(self.style.SUCCESS(
            f"رکوردها: {created} ردیف تازه، {cleared} ردیف نمونه پاک‌سازی شد، "
            f"{removed} ردیف تکراری حذف شد، مجموع {Benchmark.objects.count()} ردیف"))

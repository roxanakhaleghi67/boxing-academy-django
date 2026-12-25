# راه‌اندازی و استقرار — آکادمی بوکس خالقی (جنگو)

این سند سه راه اجرا را می‌گوید: اجرای محلی، استقرار روی سرور با دامنهٔ خودت، و اجرای داکری.
هیچ آدرس سرور، کلید SSH یا رمزی در این فایل نیست؛ همهٔ رمزها فقط در `.env` سرور خودت می‌مانند.

---

## ۱) اجرای محلی (برای توسعه)

```bash
python -m venv .venv
. .venv/bin/activate            # ویندوز: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # دادهٔ نمونه (اختیاری)
python manage.py runserver
```

آدرس: `http://127.0.0.1:8000/` — حساب‌های نمونه در README.

---

## ۲) استقرار روی سرور (دامنه و هاست)

پیش‌نیاز: یک سرور Ubuntu 22/24 و دامنه‌ای که رکورد A آن به سرور وصل است.

```bash
sudo apt update && sudo apt install -y python3-venv python3-pip nginx
git clone https://github.com/roxanakhaleghi67/boxing-academy-django.git
cd boxing-academy-django
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt gunicorn whitenoise
```

### متغیرهای محیطی

فایل `.env` را از `.env.example` بساز (این فایل هرگز نباید منتشر شود):

```
DJANGO_SECRET_KEY=<یک رشتهٔ طولانی و تصادفی>
DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=your-domain.com
CSRF_TRUSTED_ORIGINS=https://your-domain.com
```

اجرای اولیه:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py seed_demo          # اگر دادهٔ نمونه می‌خواهی
python manage.py createsuperuser
```

### سرویس gunicorn (`/etc/systemd/system/academy.service`)

```ini
[Unit]
Description=Khaleghi Boxing Academy
After=network.target

[Service]
User=www-data
WorkingDirectory=/srv/boxing-academy
EnvironmentFile=/srv/boxing-academy/.env
ExecStart=/srv/boxing-academy/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now academy
```

### nginx (پروکسی + فایل‌های استاتیک)

```nginx
server {
    listen 80;
    server_name your-domain.com;
    location /static/ { alias /srv/boxing-academy/staticfiles/; }
    location /media/  { alias /srv/boxing-academy/media/; }
    client_max_body_size 25m;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/academy /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com      # SSL رایگان
```

---

## ۳) داکر (جایگزین سریع)

```bash
docker build -t boxing-academy .
docker run -d -p 8000:8000 --name boxing-academy boxing-academy
```

---

## ۴) هوش مصنوعی: LLM + RAG با هزینهٔ صفر یا نزدیک صفر

- **RAG کاملاً محلی و رایگان است:** ایندکس روی مقالات، مستندات، اخبار، ترم‌ها، تست‌ها و رکوردهای
  خود سایت ساخته می‌شود (بدون سرویس برداری و بدون کلید).
- **LLM دو گزینه دارد (کد یکی است):**
  - **الف) مدل محلی با Ollama — هزینهٔ صفر.**
    ```bash
    curl -fsSL https://ollama.com/install.sh | sh
    ollama pull qwen2.5:1.5b      # کوچک و سریع؛ برای پاسخ بهتر مدل بزرگ‌تر
    ```
    تنظیم: `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=qwen2.5:1.5b`.
  - **ب) سرویس ابری رایگان (OpenAI-compatible) — نزدیک صفر.** مثل Groq / OpenRouter / Gemini:
    ```
    LLM_PROVIDER=openai
    LLM_BASE_URL=https://api.groq.com/openai/v1
    LLM_MODEL=llama-3.1-8b-instant
    LLM_API_KEY=<کلید رایگان تو>
    ```
- کلید فقط در `.env` سرور می‌ماند و هرگز در مرورگر نمی‌آید.
- اگر مدل کند یا در دسترس نباشد، پاسخ از خود RAG (گزیدهٔ متن مرجع) داده می‌شود تا چت هرگز قطع نشود.

### دربارهٔ CPU و سرور

- مدل‌های ۷ تا ۸ میلیاردی روی **CPU ضعیف** کند هستند (چند دقیقه برای یک پاسخ).
- **سرور با GPU** یا **CPU قوی (حداقل ۸ هسته و ۱۶ گیگ رم)** مدل کوچک را سریع اجرا می‌کند.
- ارزان‌ترین راه: یک سرور ارزان CPU-only + گزینهٔ ب (سرویس ابری رایگان)، یا یک مدل کوچک محلی
  (۱.۵B) روی سرور متوسط.

---

## ۵) دوقلوی دیجیتال و اتصال به تلگرام/واتساپ

صفحهٔ «دوقلوی دیجیتال» در `/twin/` وضعیت زنده، سناریوهای چه‌می‌شود‌اگر، دستگاه‌ها، کانال‌ها و
هشدارها را نشان می‌دهد.

### تلگرام

1. در تلگرام به **@BotFather** پیام بده و یک ربات بساز؛ توکن را بگیر.
2. در `.env` بگذار:
   ```
   TELEGRAM_BOT_TOKEN=<توکن>
   TELEGRAM_BOT_USERNAME=<نام_ربات>
   SITE_BASE_URL=https://your-domain.com
   ```
3. وبهوک را ثبت کن (یک‌بار):
   ```bash
   curl "https://api.telegram.org/bot<TOKEN>/setWebhook" -d "url=https://your-domain.com/twin/telegram/webhook/"
   ```
4. هر ورزشکار در صفحهٔ دوقلوی دیجیتال یک «کد اتصال» می‌گیرد؛ همان کد را در ربات می‌فرستد و حسابش
   وصل می‌شود. بعد از آن همان‌جا با دستیار حرف می‌زند و هشدار می‌گیرد.

### واتساپ (اختیاری)

از **WhatsApp Cloud API** متا یک شماره و توکن بگیر و `WHATSAPP_TOKEN` و `WHATSAPP_PHONE_ID` را پر کن.
تا وقتی خالی باشند، این کانال خاموش است و بقیهٔ سایت کار می‌کند.

### هشدار خودکار

مربی در صفحهٔ «پایش ورزشکاران» گزینهٔ «بازبینی همه» را می‌زند؛ برای هر ورزشکاری که به محدودهٔ بحرانی
نزدیک باشد یک هشدار ساخته و به کانال‌های وصل‌شدهٔ ورزشکار و مربی فرستاده می‌شود.

> اگر ورزشکار داده‌ای نفرستد، محاسبات دوقلو از **تست‌های ثبت‌شده** تخمین می‌زند. دادهٔ واقعی
> ساعت/سنسور از طریق آدرس دریافت داده یا ضربان‌ساز بلوتوث وارد می‌شود. این ابزار پزشکی نیست.

---

## ۶) دادهٔ واقعی دستگاه

هر ورزشکار یک **آدرس دریافت داده** و یک **توکن** مخصوص خود دارد (`/twin/ingest/`).

- آدرس را می‌توان با GET یا POST (JSON، فرم، یا کوئری) صدا زد.
- احراز هویت با هدر `X-Twin-Token`، `Authorization: Bearer <token>` یا فیلد `token`.
- پارامترها: `resting_hr`، `hr`/`heart_rate`، `max_hr`، `hrv`، `sleep_h`، `weight_kg`، `steps`،
  `active_kcal`، `workout_min`؛ اختیاری `source` و `note`. مقدارها بازه‌سنجی می‌شوند.
- با هر فراخوانی یک `TwinSnapshot` با منبع واقعی ساخته و آمادگی/خستگی/ریکاوری بازمحاسبه می‌شود.

نمونه:

```bash
curl -X POST https://your-domain.com/twin/ingest/ \
  -H 'X-Twin-Token: <TOKEN>' -H 'Content-Type: application/json' \
  -d '{"resting_hr":48,"hrv":72,"sleep_h":8.2,"steps":14000,"source":"device"}'
```

در مرورگر هم دکمهٔ **«اتصال به ضربان‌ساز بلوتوث»** (Web Bluetooth) ضربان زنده را می‌خواند و هر
۱۰ ثانیه به همین آدرس می‌فرستد؛ این قابلیت فقط در Chrome/Edge و روی HTTPS کار می‌کند.

### موتور شبیه‌سازی «چه می‌شود اگر»

موتور نسبت بار حاد به مزمن (ACWR)، ریسک آسیب، امنیت کاهش وزن (حداکثر ۱٪ جرم بدن در هفته)، اعتماد
پیش‌بینی بر پایهٔ میزان دادهٔ واقعی، خط زمانی روزبه‌روز (۷ تا ۴۲ روز) و پیشنهادهای عملی فارسی را
حساب می‌کند.

---

## ۷) شکل بدن با مدل پژوهشی Anny (متن‌باز، رایگان)

- **Anny** از NAVER Labs (مجوز Apache-2.0، [naver/anny](https://github.com/naver/anny)) با
  `torch` نسخهٔ CPU نصب می‌شود. بدون GPU و بدون هزینه.
- یک ورکر کوتاه‌عمر پارامترهای شکل Anny را حل می‌کند تا **قد** و **وزن** واقعی ورزشکار دربیاید،
  عضله را از **FFMI** و اگر **دور کمر** داده شده باشد با تغییر موضعی به آن نزدیک می‌شود.
- خروجی یک فایل **GLB** به‌همراه JSON با ۱۰۴ مفصل برای نشانگرهای آسیب و لایهٔ استخوان است و بر
  اساس هش ورودی‌ها کش می‌شود.

اگر Anny نصب نباشد، فرانت‌اند به فیگور سادهٔ داخلی برمی‌گردد و صفحه کار می‌کند.

---

## ۸) محتوا، ترجمه، تصویر و رکوردها (بدون هزینه)

- **خلاصه و ترجمه:** فیلدهای `title_fa`/`summary_fa`/`summary_source`/`translated_at` روی
  `Article` و `NewsItem`. ترجمه با یک سرویس رایگان بدون کلید؛ اگر سهمیه تمام شود چیزی جعلی ذخیره
  نمی‌شود و خبر در صف می‌ماند. متن اصلی همیشه در دیتابیس می‌ماند.
- **بررسی کیفیت:** فارسی‌بودن خروجی و حفظ نسبت بالایی از عددهای متن اصلی سنجیده می‌شود.
- **تصویر:** اول `og:image` خود ناشر، بعد عکس آزاد ویکی‌انبار با ذکر منبع و مجوز، و در نهایت کاور
  SVG طراحی‌شده. هزینهٔ تولید تصویر صفر است.
- **رکوردها:** `academy/records.py` دوازده پارامتر (نیروی ضربه، VO2max، زمان واکنش، چربی بدن، HRV،
  ضربان استراحت، پرش عمودی، ۳۰ متر، ACWR، خواب و…) را از **Europe PMC** (دسترسی آزاد) می‌گیرد.
  عدد فقط وقتی ثبت می‌شود که با واحد درست کنار کلیدواژه پیدا شود، دست‌کم دو مطالعه باشد و میانه
  گرفته شود. هر ردیف منبع و تاریخ همگام‌سازی دارد.

---

## ۹) خواندن برگهٔ تست از عکس (OCR)

- موتور: **Tesseract 5** با مدل‌های `fas` و `eng` (رایگان، روی خود سرور).
- عکس با Pillow خاکستری، بزرگ و کنتراست‌دار می‌شود، متن با `tesseract -l fas+eng --psm 6/4`
  خوانده می‌شود، هر خطِ دارای عدد یک ردیف کاندید می‌شود و نام آزمون با کلیدواژه‌ها حدس زده می‌شود.
- مسیر مربی: کنسول مربی ← صفحهٔ ورزشکار ← «خواندن برگهٔ تست از عکس». بعد از خواندن، مربی ردیف‌ها را
  اصلاح/تأیید می‌کند و نمره ثبت می‌شود. فقط نقش‌های دارای دسترسی لازم به این صفحه می‌رسند.

---

## ۱۰) سئوی خودکار (بدون مدل زبانی)

- `config/seo.py`: توضیح متای فارسی برای هر صفحه، OpenGraph و Twitter card، `robots.txt`،
  `sitemap.xml` و دادهٔ ساختاریافتهٔ JSON-LD (`SportsClub`، `Article`، `Product`).
- صفحه‌های خصوصی (`/twin/`, `/chat/`, `/accounts/`, `/admin/`, سبد خرید و …) با
  `noindex, nofollow` و در `robots.txt` مسدود می‌شوند.
- بررسی سریع: `https://<دامنه>/robots.txt` و `https://<دامنه>/sitemap.xml`.

---

## ۱۱) دستیار هوش مصنوعی با منابع سایت

`chat/rag.py` اخبار، مقاله‌ها، مستندات، ترم‌ها، تست‌ها و رکوردها را ایندکس می‌کند. `chat/engine.py`
در دستور سیستم می‌گوید عددها بدون تغییر بمانند و برای خبر/مقاله/رکورد خط «منبع: …» اضافه شود.

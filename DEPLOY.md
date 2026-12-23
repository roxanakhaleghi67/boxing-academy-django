# راه‌اندازی و انتشار — آکادمی بوکس خالقی (جنگو)

این سند سه راه دارد: اجرای محلی، اجرای واقعی روی VPS با دامنه، و یک لینک عمومی سریع بدون سرور.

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

## ۲) اجرای واقعی روی VPS (دامنه و هاست)

پیش‌نیاز: یک VPS اوبونتو ۲۲/۲۴، دامنه‌ای که A-record آن به IP سرور وصل باشد.

```bash
sudo apt update && sudo apt install -y python3-venv python3-pip nginx
git clone https://github.com/roxanakhaleghi67/boxing-academy-django.git
cd boxing-academy-django
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt gunicorn whitenoise
```

### متغیرهای محیطی

فایل `/.env` یا متغیرهای سرویس را از `.env.example` بساز:

```
DJANGO_SECRET_KEY=…
DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=your-domain.com
CSRF_TRUSTED_ORIGINS=https://your-domain.com
```

اجرای اولیه:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
# اگر دادهٔ نمونه می‌خواهی:
python manage.py seed_demo
python manage.py createsuperuser
```

### سرویس gunicorn (`/etc/systemd/system/iron.service`)

```ini
[Unit]
Description=Khaleghi Boxing Club
After=network.target

[Service]
User=www-data
WorkingDirectory=/home/ubuntu/boxing-academy-django
EnvironmentFile=/home/ubuntu/boxing-academy-django/.env
ExecStart=/home/ubuntu/boxing-academy-django/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now iron
```

### nginx (پروکسی + فایل‌های استاتیک)

```nginx
server {
    listen 80;
    server_name your-domain.com;
    location /static/ { alias /home/ubuntu/boxing-academy-django/staticfiles/; }
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/iron /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com      # SSL رایگان
```

### داکر (جایگزین سریع)

```bash
docker build -t iron .
docker run -d -p 8000:8000 --name iron iron
```

---

## ۳) لینک عمومی سریع بدون سرور (برای نمایش)

اگر فقط می‌خواهی سایت را زودتر نشان بدهی:

```bash
python manage.py runserver 127.0.0.1:8000
# در ترمینال دیگر:
cloudflared tunnel --url http://127.0.0.1:8000 --protocol http2
```

یک آدرس `https://….trycloudflare.com` می‌دهد که همان اپ واقعی است. (برای دامنهٔ ثابت، تونل نام‌دار یا VPS لازم است.)

---

## ۴) هوش مصنوعی: LLM + RAG با هزینهٔ صفر یا نزدیک صفر

- **RAG کاملاً محلی و رایگان است:** ایندکس روی مقالات، مستندات، اخبار، ترم‌ها و تست‌های خود سایت ساخته می‌شود (بدون سرویس برداری و بدون کلید).
- **LLM دو گزینه دارد (کد یکی است):**
  - **الف) مدل محلی با Ollama — هزینهٔ صفر.** روی سرور Ollama نصب کن و مدلی بکش:
    ```bash
    curl -fsSL https://ollama.com/install.sh | sh
    ollama pull qwen2.5:1.5b      # کوچک و سریع؛ برای پاسخ بهتر مدل بزرگ‌تر
    ```
    تنظیم: `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=qwen2.5:1.5b`.
  - **ب) سرویس ابری رایگان (OpenAI-compatible) — نزدیک صفر.** مثل Groq / OpenRouter / Gemini با پلن رایگان:
    ```
    LLM_PROVIDER=openai
    LLM_BASE_URL=https://api.groq.com/openai/v1
    LLM_MODEL=llama-3.1-8b-instant
    LLM_API_KEY=کلید رایگان تو
    ```
- کلید فقط روی سرور می‌ماند و هرگز در مرورگر نمی‌آید.
- اگر مدل کند یا در دسترس نباشد، پاسخ از خود RAG (گزیدهٔ متن مرجع) داده می‌شود تا چت هرگز قطع نشود.

### دربارهٔ CPU و VPS

- مدل‌های ۷ تا ۸ میلیاردی روی **CPU ضعیف** کند هستند (چند دقیقه برای یک پاسخ). روی این سیستم همین اتفاق افتاد.
- **VPS با GPU** یا **CPU قوی (حداقل ۸ هسته و ۱۶ گیگ رم)** مدل کوچک را سریع اجرا می‌کند.
- ارزان‌ترین راه: یک **VPS ارزان CPU-only** + **گزینهٔ ب (سرویس ابری رایگان)**؛ یا یک **مدل کوچک محلی (۱.۵B)** روی VPS متوسط.

---

## ۵) دوقلوی دیجیتال و اتصال به تلگرام/واتساپ

صفحهٔ «دوقلوی دیجیتال» در `/twin/` وضعیت زنده، سناریوهای what-if، دستگاه‌ها، کانال‌ها و هشدارها را نشان می‌دهد.

### تلگرام

1. در تلگرام به **@BotFather** پیام بده و یک ربات بساز؛ توکن را بگیر.
2. در `.env` بگذار:
   ```
   TELEGRAM_BOT_TOKEN=توکن
   TELEGRAM_BOT_USERNAME=نام_ربات
   SITE_BASE_URL=https://your-domain.com
   ```
3. وبهوک را ثبت کن (یکبار):
   ```bash
   curl "https://api.telegram.org/bot<TOKEN>/setWebhook" -d "url=https://your-domain.com/twin/telegram/webhook/"
   ```
4. هر ورزشکار در صفحهٔ دوقلوی دیجیتال یک «کد اتصال» می‌گیرد؛ همان کد را در ربات می‌فرستد و حسابش وصل می‌شود. بعد از آن، همان‌جا با دستیار حرف می‌زند و هشدارها را می‌گیرد.

### واتساپ (اختیاری)

از **WhatsApp Cloud API** متا یک شماره و توکن بگیر و `WHATSAPP_TOKEN` و `WHATSAPP_PHONE_ID` را پر کن. تا وقتی خالی باشند، این کانال خاموش است و بقیهٔ سایت کار می‌کند.

### هشدار خودکار

مربی در صفحهٔ «پایش ورزشکاران» («بازبینی همه») را می‌زند؛ برای هر ورزشکاری که به محدودهٔ بحرانی نزدیک باشد، یک هشدار ساخته و به کانال‌های وصل‌شدهٔ ورزشکار و مربی فرستاده می‌شود.

> توجه: دادهٔ ساعت هوشمند و محاسبات دوقلوی دیجیتال در این نسخه **مدل‌سازی نمونه** است و ابزار پزشکی نیست. برای دادهٔ واقعی، API سازندهٔ ساعت (Google Health Connect / Apple Health / Garmin) وصل می‌شود.

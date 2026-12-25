# اپ اندروید باشگاه بوکس خالقی

بسته: `ir.khaleghi.boxing` · اندروید ۶ و بالاتر · ساخته‌شده با WebView + پل بلوتوث بومی.

## چرا ساخت دستی هم وجود دارد؟

سروری که سایت روی آن است به `dl.google.com` دسترسی ندارد (پاسخ ۴۰۴
برمی‌گردد؛ Google درخواست‌های این محدودهٔ شبکه را رد می‌کند). برای همین دو
مسیر ساخت گذاشته شده است.

## مسیر ۱ (پیش‌فرض و استفاده‌شده): بدون Gradle

`build_apk.sh` با ابزارهای خود Android SDK و بدون گرادل APK می‌سازد:

```bash
ANDROID_SDK=/opt/android-sdk bash build_apk.sh
# خروجی: build/boxing-academy.apk
```

ابزارها و اندروید SDK از آینهٔ تنسنت گرفته شده‌اند:
`https://mirrors.cloud.tencent.com/AndroidSDK/...`
(نسخهٔ JDK ۱۷ از مخزن اوبونتو).

## مسیر ۲: با Gradle (برای بستهٔ آمادهٔ گوگل‌پلی)

`settings.gradle` مخزن‌های Maven را به آینهٔ تنسنت و هواوی می‌برد
(`maven.aliyun.com` از این شبکه در دسترس نیست). گام‌ها:

```bash
# گرادل را از آینه بگیر (dl.google خدمات نمی‌دهد)
curl -O https://mirrors.cloud.tencent.com/gradle/gradle-8.7-bin.zip
unzip -q gradle-8.7-bin.zip && export PATH=$PWD/gradle-8.7/bin:$PATH
echo "sdk.dir=/opt/android-sdk" > local.properties
gradle assembleRelease      # یا bundleRelease برای فایل AAB گوگل‌پلی
```

برای امضای نسخهٔ انتشار، فایل `android/keystore.properties` بساز
(در مخزن نگه داشته نمی‌شود):

```
storeFile=../release.keystore
storePassword=…
keyAlias=khaleghi
keyPassword=…
```

## مسیر ۳: ساخت روی گوگل با GitHub Actions

اگر مخزن روی گیت‌هاب برود، رانر‌های گیت‌هاب به Google دسترسی دارند و اپ با
یک workflow ساخته و به‌عنوان artifact دانلود می‌شود. این مسیر برای امضای
نسخهٔ فروشگاه مناسب‌ترین راه است، چون نه سرور ایران درگیر می‌شود و نه نیاز
به پروکسی.

## پل بلوتوث داخل اپ

`MainActivity.java` یک پل جاوااسکریپت با نام `AndroidApp` می‌سازد. صفحهٔ
دوقلوی دیجیتال اگر بلوتوث وب نداشته باشد، `AndroidApp.startBle()` را صدا
می‌زند؛ اپ خودش سنسور ضربان را پیدا می‌کند و ضربان را با متد
`window.__twinHr(bpm)` به صفحه برمی‌گرداند و همزمان به `/twin/ingest/` می‌فرستد.

#!/usr/bin/env bash
# ساخت APK اپ اندروید باشگاه، بدون Gradle.
# نیاز: JDK 17 + build-tools (aapt2/d8/zipalign/apksigner) + android.jar
# اختیاری: /opt/kotlinc برای کامپایل بخش Health Connect (کاتلین)
# کتابخانه‌های جاوا/اندروید از آینه‌های ماون گرفته می‌شوند (fetch_deps.py).
# خروجی: build/boxing-academy.apk
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_SDK:-/opt/android-sdk}"
OUT="${OUT_DIR:-$HERE/build}"
VCODE="${VERSION_CODE:-10}"
VNAME="${VERSION_NAME:-1.9}"
MINSDK="${MIN_SDK:-26}"

BT="$(dirname "$(ls "$SDK"/*/aapt2 2>/dev/null | head -1)")"
if [ -z "$BT" ] || [ ! -x "$BT/aapt2" ]; then
  echo "build-tools پیدا نشد در $SDK" >&2
  exit 1
fi

AJAR="$(ls "$SDK"/platforms/*/android.jar 2>/dev/null | head -1)"
if [ -z "$AJAR" ]; then
  echo "android.jar نبود؛ دانلود پلتفرم ۳۴ از آینه"
  mkdir -p "$SDK/platforms"
  curl -sL -o /tmp/platform.zip https://mirrors.cloud.tencent.com/AndroidSDK/platform-34-ext12_r01.zip
  (cd "$SDK/platforms" && python3 -c "import zipfile,sys;zipfile.ZipFile('/tmp/platform.zip').extractall('.')")
  AJAR="$(ls "$SDK"/platforms/*/android.jar | head -1)"
fi
echo "build-tools: $BT"
echo "android.jar: $AJAR"

SRC="$HERE/app/src/main"
DEPS="$HERE/libs"
rm -rf "$OUT"
mkdir -p "$OUT/classes" "$OUT/gen"

echo "[0/7] کتابخانه‌ها"
if [ ! -f "$DEPS/jars.txt" ]; then
  python3 "$HERE/fetch_deps.py" | tail -2
fi
DEPS_CP=""
if [ -f "$DEPS/jars.txt" ]; then
  DEPS_CP="$(paste -sd: "$DEPS/jars.txt")"
fi
CP="$AJAR${DEPS_CP:+:$DEPS_CP}"

echo "[1/7] منابع"
"$BT/aapt2" compile --dir "$SRC/res" -o "$OUT/res.zip"
AAR_RES=""
if [ -d "$DEPS/res" ]; then
  for d in "$DEPS"/res/*/; do
    [ -d "${d}res" ] || continue
    n="$(basename "$d")"
    if "$BT/aapt2" compile --dir "${d}res" -o "$OUT/aar-$n.zip" 2>/dev/null; then
      AAR_RES="$AAR_RES -R $OUT/aar-$n.zip"
    fi
  done
fi

echo "[2/7] لینک منابع + manifest"
"$BT/aapt2" link -o "$OUT/base.apk" -I "$AJAR" \
  --manifest "$SRC/AndroidManifest.xml" --auto-add-overlay -R "$OUT/res.zip" $AAR_RES \
  --java "$OUT/gen" --min-sdk-version "$MINSDK" --target-sdk-version 34 \
  --version-code "$VCODE" --version-name "$VNAME"

echo "[3/7] kotlin"
KOTLINC="${KOTLINC:-/opt/kotlinc/bin/kotlinc}"
KT_SRC="$(find "$SRC/java" -name '*.kt' | tr '\n' ' ')"
KT_JAR=""
if [ -n "$KT_SRC" ]; then
  if [ ! -x "$KOTLINC" ]; then
    echo "kotlinc پیدا نشد ($KOTLINC)؛ بخش Health Connect ساخته نمی‌شود" >&2
    exit 1
  fi
  "$KOTLINC" -nowarn -jvm-target 1.8 -classpath "$CP" -d "$OUT/kotlin.jar" $KT_SRC \
    > "$OUT/kotlinc.log" 2>&1 || { echo "کامپایل کاتلین ناموفق بود" >&2; tail -25 "$OUT/kotlinc.log" >&2; exit 1; }
  KT_JAR="$OUT/kotlin.jar"
  echo "  kotlin classes ok"
fi

echo "[4/7] javac"
find "$SRC/java" -name '*.java' > "$OUT/sources.txt"
set +e
javac -source 8 -target 8 -bootclasspath "$AJAR" -classpath "$CP${KT_JAR:+:$KT_JAR}" \
  -d "$OUT/classes" @"$OUT/sources.txt" > "$OUT/javac.log" 2>&1
JRC=$?
set -e
grep -v '^Note:' "$OUT/javac.log" || true
if [ "$JRC" -ne 0 ]; then
  echo "کامپایل جاوا ناموفق بود؛ APK ساخته نمی‌شود" >&2
  grep -E 'error' "$OUT/javac.log" | head -20 >&2
  exit 1
fi
# اگر کلاسی کامپایل نشود، اپ نصب می‌شود ولی هنگام باز شدن می‌بندد؛ پس صریح بررسی می‌کنیم
for C in ir/khaleghi/boxing/MainActivity.class ir/khaleghi/boxing/ApkProvider.class; do
  [ -f "$OUT/classes/$C" ] || { echo "کلاس $C کامپایل نشد" >&2; exit 1; }
done

echo "[5/7] dex (d8)"
find "$OUT/classes" -name '*.class' > "$OUT/classes.txt"
: > "$OUT/d8args.txt"
cat "$OUT/classes.txt" >> "$OUT/d8args.txt"
[ -n "$KT_JAR" ] && echo "$KT_JAR" >> "$OUT/d8args.txt"
if [ -f "$DEPS/jars.txt" ]; then cat "$DEPS/jars.txt" >> "$OUT/d8args.txt"; fi
set +e
"$BT/d8" --lib "$AJAR" --min-api "$MINSDK" --release --output "$OUT" @"$OUT/d8args.txt" > "$OUT/d8.log" 2>&1
DRC=$?
set -e
tail -4 "$OUT/d8.log" || true
if [ "$DRC" -ne 0 ]; then
  echo "d8 ناموفق بود؛ APK ساخته نمی‌شود" >&2
  tail -20 "$OUT/d8.log" >&2
  exit 1
fi
# در بستهٔ dex باید کلاس‌های لازم باشند، وگرنه اپ باز نمی‌شود
for N in MainActivity ApkProvider HealthSync HealthBridge; do
  if ! grep -aq "$N" "$OUT"/classes*.dex 2>/dev/null; then
    echo "dex فاقد $N است؛ ساخت متوقف شد" >&2
    exit 1
  fi
done
ls "$OUT"/classes*.dex | sed 's/^/  /'

echo "[6/7] بسته‌بندی + امضا"
python3 - "$OUT/base.apk" "$OUT" <<'PY'
import glob, os, sys, zipfile, shutil
apk, out = sys.argv[1], sys.argv[2]
dexes = sorted(glob.glob(os.path.join(out, "classes*.dex")))
tmp = apk + ".tmp"
with zipfile.ZipFile(apk) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        zout.writestr(item, zin.read(item.filename))
    for d in dexes:
        zout.write(d, os.path.basename(d))
shutil.move(tmp, apk)
print("dex added:", ", ".join(os.path.basename(d) for d in dexes))
PY
"$BT/zipalign" -f 4 "$OUT/base.apk" "$OUT/aligned.apk"

# کلید امضا بیرون از پوشهٔ ساخت نگه داشته می‌شود تا هر نسخه با همان هویت امضا شود
# و اندروید بتواند نسخهٔ تازه را روی نسخهٔ قبلی نصب کند.
KS="${KEYSTORE:-$HERE/keystore/boxing.keystore}"
PASS_FILE="${KEYSTORE_PASS_FILE:-$HERE/keystore/pass}"
KSPASS="$(cat "$PASS_FILE" 2>/dev/null || true)"
mkdir -p "$(dirname "$KS")"
# هیچ رمزی داخل مخزن نمی‌ماند: اگر فایل رمز نبود، یکی تصادفی ساخته و بیرون از گیت نگه داشته می‌شود.
if [ -z "$KSPASS" ]; then
  KSPASS="$(openssl rand -hex 12 2>/dev/null || date +%s%N)"
  printf '%s' "$KSPASS" > "$PASS_FILE"
  chmod 600 "$PASS_FILE" 2>/dev/null || true
fi
if [ ! -f "$KS" ]; then
  keytool -genkeypair -keystore "$KS" -alias boxing -storepass "$KSPASS" \
    -keypass "$KSPASS" -dname "CN=Khaleghi Boxing Club, O=KBC, C=IR" \
    -keyalg RSA -keysize 2048 -validity 10000 2>/dev/null
fi
"$BT/apksigner" sign --ks "$KS" --ks-pass "pass:$KSPASS" --key-pass "pass:$KSPASS" \
  --out "$OUT/boxing-academy.apk" "$OUT/aligned.apk"
"$BT/apksigner" verify --print-certs "$OUT/boxing-academy.apk" | head -5

echo "[7/7] نتیجه"
ls -lh "$OUT/boxing-academy.apk"
echo "APK_OK=$OUT/boxing-academy.apk"

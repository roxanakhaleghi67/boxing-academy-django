package ir.khaleghi.boxing;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanFilter;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelUuid;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import java.io.File;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * اپ باشگاه بوکس خالقی: سایت باشگاه در WebView + پل بومی بلوتوث ضربان قلب.
 * بدون هیچ کتابخانهٔ خارجی؛ فقط API خود اندروید.
 */
public class MainActivity extends Activity {

    private static final String HOME = "https://server-c3b0394d-0deb-40ad-8a1f-7e2d8bf21e7c.ir-thr-fr1.arvancompute.ir/";
    private static final int FILE_REQ = 1001;
    private static final int HC_REQ = 1002;
    private static final int PERM_REQ = 1002;
    private static final int INSTALL_REQ = 1003;
    private Uri pendingApkUri = null;
    private static final UUID HR_SERVICE = UUID.fromString("0000180d-0000-1000-8000-00805f9b34fb");
    private static final UUID HR_MEASUREMENT = UUID.fromString("00002a37-0000-1000-8000-00805f9b34fb");

    private WebView web;
    private ValueCallback<Uri[]> pendingFiles;
    private BluetoothAdapter adapter;
    private BluetoothLeScanner scanner;
    private BluetoothGatt gatt;
    private String ingestUrl = "";
    private String ingestToken = "";
    private long lastPost = 0L;
    private int lastHrv = 0;  // RMSSD از فاصلهٔ ضربان‌ها (میلی‌ثانیه)، اگر سنسور بفرستد
    private final Handler main = new Handler(Looper.getMainLooper());
    private String pendingBleUrl = "";
    private String pendingBleToken = "";
    private final Runnable scanTimeout = new Runnable() {
        public void run() {
            if (scanner != null) {
                bleState("nofind");
            }
        }
    };

    /** گزارش وضعیت واقعی بلوتوث به صفحه تا اپ ادعای «وصل شد» نکند. */
    private void bleState(final String state) {
        bleState(state, null);
    }

    private void bleState(final String state, final String message) {
        main.post(new Runnable() {
            public void run() {
                if (web == null) {
                    return;
                }
                String safe = message == null ? "" : message.replace("\\", "").replace("'", " ").replace("\n", " ");
                web.evaluateJavascript("window.__twinBleState && window.__twinBleState('" + state + "','" + safe + "')", null);
            }
        });
    }

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        adapter = getSystemService(BluetoothManager.class) != null
                ? getSystemService(BluetoothManager.class).getAdapter() : null;

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(true);
        // چیدمان تلفن: بدون این دو تنظیم، WebView صفحه را در عرض ۹۸۰ پیکسل می‌چیند
        // و روی گوشی همه‌چیز به‌هم می‌ریزد و دکمه‌ها بزرگ و بیرون‌زده دیده می‌شوند.
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setSupportZoom(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setSupportMultipleWindows(false);
        s.setTextZoom(100);
        s.setUserAgentString(s.getUserAgentString() + " KhaleghiBoxingApp/1.0");
        web.setOverScrollMode(WebView.OVER_SCROLL_NEVER);
        web.setFitsSystemWindows(true);
        // دانلود از داخل اپ: WebView خودش دانلود نمی‌کند، پس دکمهٔ «دریافت / به‌روزرسانی»
        // در اپ بی‌اثر می‌ماند؛ این listener فایل APK را می‌گیرد و نصب‌کننده را باز می‌کند.
        web.setDownloadListener(new android.webkit.DownloadListener() {
            @Override
            public void onDownloadStart(String url, String userAgent, String contentDisposition,
                                        String mimeType, long contentLength) {
                if (url == null || url.isEmpty()) {
                    return;
                }
                boolean apk = url.endsWith(".apk") || (mimeType != null && mimeType.contains("android.package"));
                if (apk) {
                    downloadAndInstall(absUrl(url));
                } else {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                    } catch (Exception e) {
                        toast("باز کردن فایل ممکن نشد");
                    }
                }
            }
        });

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri.getScheme() == null ? "" : uri.getScheme();
                if (scheme.equals("http") || scheme.equals("https")) {
                    return false;
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (Exception ignored) {
                }
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (pendingFiles != null) {
                    pendingFiles.onReceiveValue(null);
                }
                pendingFiles = cb;
                Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("*/*");
                try {
                    startActivityForResult(Intent.createChooser(intent, "انتخاب فایل"), FILE_REQ);
                } catch (Exception e) {
                    pendingFiles = null;
                    return false;
                }
                return true;
            }
        });
        web.addJavascriptInterface(new Bridge(), "AndroidApp");
        setContentView(web);
        web.loadUrl(HOME);
        // اگر کاربر قبلاً «پل سلامت» را روشن کرده بود، با باز شدن اپ دوباره روشن می‌شود.
        try {
            HealthBridge.autoStartIfWanted(this);
        } catch (Throwable ignored) {
        }
    }

    /** برای اینکه نوتیفیکیشن پل سلامت در اندروید ۱۳ به بالا دیده شود. */
    private void askNotifyPermission() {
        try {
            if (Build.VERSION.SDK_INT >= 33
                    && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1004);
            }
        } catch (Throwable ignored) {
        }
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == HC_REQ) {
            int parsed = 0;
            try {
                parsed = HealthSync.INSTANCE.parsePermissionResult(resultCode, data).size();
            } catch (Throwable ignored) {
            }
            final int parsedN = parsed;
            // نتیجهٔ صفحهٔ اجازه گاهی خالی برمی‌گردد؛ پس از خود Health Connect می‌پرسیم
            // که واقعاً چند مورد از ۸ مورد ثبت شده است.
            new Thread(new Runnable() {
                public void run() {
                    int granted = parsedN;
                    if (granted == 0) {
                        try {
                            granted = HealthSync.INSTANCE.grantedPermissions(MainActivity.this).size();
                        } catch (Throwable ignored) {
                        }
                    }
                    if (granted > 0) {
                        healthEvent("granted", "دسترسی داده شد (" + granted + " مورد از ۸). حالا دکمهٔ «روشن کردن پل سلامت» را بزن.");
                    } else {
                        String miss = "";
                        try {
                            miss = HealthSync.INSTANCE.missingPermissions(MainActivity.this).toString();
                        } catch (Throwable ignored) {
                        }
                        healthEvent("denied", "Health Connect اجازهٔ این اپ را ثبت نکرد" + (miss.isEmpty() ? "" : " (نداده: " + miss + ")") +
                                ". دکمهٔ «باز کردن تنظیمات Health Connect» را بزن و در «دسترسی برنامهها» برای kh boxing همه را روشن کن.");
                    }
                }
            }).start();
            return;
        }
        if (requestCode == INSTALL_REQ) {
            // کاربر از صفحهٔ «نصب برنامه‌های ناشناس» برگشت؛ اگر اجازه داده باشد نصب را ادامه می‌دهیم.
            if (pendingApkUri != null) {
                Uri uri = pendingApkUri;
                pendingApkUri = null;
                if (canInstallPackages()) {
                    launchInstall(uri);
                } else {
                    appEvent("error", "اجازهٔ نصب از این اپ روشن نشد، پس نصب انجام نشد.");
                }
            }
            return;
        }
        if (requestCode == FILE_REQ) {
            if (pendingFiles != null) {
                pendingFiles.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data));
                pendingFiles = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    /** پلی که صفحهٔ وب با window.AndroidApp صدا می‌زند. */
    private class Bridge {
        @JavascriptInterface
        public String version() {
            return "1.0";
        }

        @JavascriptInterface
        public boolean bleSupported() {
            return adapter != null;
        }

        /** کد نسخهٔ نصب‌شده؛ صفحه با آن می‌فهمد به‌روزرسانی لازم است یا نه. */
        @JavascriptInterface
        public int appVersionCode() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionCode;
            } catch (Exception e) {
                return 0;
            }
        }

        @JavascriptInterface
        public String appVersionName() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            } catch (Exception e) {
                return "?";
            }
        }

        /** دانلود APK تازه و باز کردن نصب‌کنندهٔ اندروید. */
        @JavascriptInterface
        public void installUpdate(final String url) {
            final String abs = absUrl(url);
            main.post(new Runnable() {
                public void run() {
                    downloadAndInstall(abs);
                }
            });
        }

        @JavascriptInterface
        public void startBle(String url, String token) {
            pendingBleUrl = url;
            pendingBleToken = token;
            main.post(new Runnable() { public void run() { startBleOnMain(); } });
        }

        @JavascriptInterface
        public int healthConnectStatus() {
            try {
                return HealthSync.INSTANCE.status(MainActivity.this);
            } catch (Throwable e) {
                return 3;
            }
        }

        @JavascriptInterface
        public int healthConnectGranted() {
            try {
                return HealthSync.INSTANCE.grantedPermissions(MainActivity.this).size();
            } catch (Throwable e) {
                return 0;
            }
        }

        @JavascriptInterface
        public String healthConnectDiag() {
            try {
                return HealthSync.INSTANCE.diagnostics(MainActivity.this);
            } catch (Throwable e) {
                return "اندروید " + android.os.Build.VERSION.RELEASE + " · خطا: " + e;
            }
        }

        @JavascriptInterface
        public void requestHealthConnect() {
            main.post(new Runnable() {
                public void run() {
                    try {
                        startActivityForResult(HealthSync.INSTANCE.permissionIntent(MainActivity.this), HC_REQ);
                    } catch (Throwable e) {
                        healthEvent("error", "باز کردن صفحهٔ دسترسی Health Connect نشد.");
                    }
                }
            });
        }

        @JavascriptInterface
        public void syncHealthConnect(final String url, final String token, final int days) {
            healthEvent("working", "خواندن داده از Health Connect…");
            new Thread(new Runnable() {
                public void run() {
                    try {
                        final String msg = HealthSync.INSTANCE.sync(MainActivity.this, url, token, days);
                        healthEvent("done", msg);
                    } catch (Throwable e) {
                        healthEvent("error", "خواندن Health Connect نشد: " + e.getMessage());
                    }
                }
            }).start();
        }

        @JavascriptInterface
        public void stopBle() {
            main.post(new Runnable() { public void run() { stopBle0(); } });
        }

        /** پل سلامت: خواندن خودکار از Health Connect و فرستادن به سایت. */
        @JavascriptInterface
        public boolean healthBridgeRunning() {
            try {
                return HealthBridge.running(MainActivity.this);
            } catch (Throwable e) {
                return false;
            }
        }

        @JavascriptInterface
        public String healthBridgeStatus() {
            try {
                return HealthBridge.statusText(MainActivity.this);
            } catch (Throwable e) {
                return "وضعیت پل سلامت خوانده نشد.";
            }
        }

        @JavascriptInterface
        public void healthBridgeStart(final String url, final String token) {
            main.post(new Runnable() {
                public void run() {
                    askNotifyPermission();
                    try {
                        HealthBridge.start(MainActivity.this, url, token);
                        healthEvent("done", "پل سلامت روشن شد؛ هر ۵ دقیقه دادهٔ تازه از Health Connect خوانده و به سایت فرستاده می‌شود.");
                    } catch (Throwable e) {
                        healthEvent("error", "روشن کردن پل سلامت نشد: " + e.getMessage());
                    }
                }
            });
        }

        @JavascriptInterface
        public void healthBridgeStop() {
            main.post(new Runnable() {
                public void run() {
                    try {
                        HealthBridge.stop(MainActivity.this);
                    } catch (Throwable ignored) {
                    }
                    healthEvent("done", "پل سلامت خاموش شد.");
                }
            });
        }

        /** باز کردن صفحهٔ Health Connect تا کاربر خودش اجازهٔ برنامه را روشن کند. */
        @JavascriptInterface
        public void openHealthConnectSettings() {
            main.post(new Runnable() {
                public void run() {
                    openHcSettings0();
                }
            });
        }

        /** فهرست اجازه‌هایی که هنوز داده نشده‌اند. */
        @JavascriptInterface
        public String healthConnectMissing() {
            try {
                return HealthSync.INSTANCE.missingPermissions(MainActivity.this).toString();
            } catch (Throwable e) {
                return "";
            }
        }
    }

    /** باز کردن Health Connect: اول صفحهٔ مدیریت داده، بعد تنظیمات خود اپ. */
    private void openHcSettings0() {
        try {
            Intent i = HealthSync.INSTANCE.manageIntent(this);
            if (i != null) {
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
                healthEvent("working", "صفحهٔ Health Connect باز شد. «دسترسی برنامهها» → kh boxing → همه را روشن کن.");
                return;
            }
        } catch (Throwable ignored) {
        }
        try {
            Intent i = new Intent("androidx.health.ACTION_HEALTH_CONNECT_SETTINGS");
            i.setPackage("com.google.android.apps.healthdata");
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            healthEvent("working", "صفحهٔ Health Connect باز شد. «دسترسی برنامهها» → kh boxing → همه را روشن کن.");
            return;
        } catch (Throwable ignored) {
        }
        try {
            Intent i = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
            i.setData(Uri.parse("package:com.google.android.apps.healthdata"));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            healthEvent("working", "تنظیمات اپ Health Connect باز شد؛ از آنجا اجازه‌ها را بررسی کن.");
        } catch (Throwable e) {
            healthEvent("error", "باز کردن تنظیمات Health Connect نشد: " + e.getMessage());
        }
    }

    private boolean hasBlePermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            return checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN) == PackageManager.PERMISSION_GRANTED
                    && checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED;
        }
        return checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED;
    }

    private void requestBlePermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            requestPermissions(new String[]{Manifest.permission.BLUETOOTH_SCAN,
                    Manifest.permission.BLUETOOTH_CONNECT}, PERM_REQ);
        } else {
            requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION}, PERM_REQ);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        if (requestCode == PERM_REQ) {
            if (hasBlePermission()) {
                startBleOnMain();
            } else {
                bleState("denied");
                toast("دسترسی بلوتوث داده نشد");
            }
        }
        super.onRequestPermissionsResult(requestCode, permissions, results);
    }

    private void startBleOnMain() {
        if (adapter == null) {
            bleState("unsupported");
            toast("این گوشی بلوتوث ندارد");
            return;
        }
        if (!adapter.isEnabled()) {
            bleState("off");
            toast("بلوتوث را روشن کن");
            return;
        }
        if (!hasBlePermission()) {
            bleState("denied");
            requestBlePermission();
            return;
        }
        ingestUrl = pendingBleUrl;
        ingestToken = pendingBleToken;
        stopBle0();
        try {
            scanner = adapter.getBluetoothLeScanner();
            List<ScanFilter> filters = new ArrayList<>();
            filters.add(new ScanFilter.Builder()
                    .setServiceUuid(new ParcelUuid(HR_SERVICE)).build());
            ScanSettings settings = new ScanSettings.Builder()
                    .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build();
            scanner.startScan(filters, settings, scanCallback);
            hrSeen = false;
            bleState("scanning");
            main.removeCallbacks(scanTimeout);
            main.postDelayed(scanTimeout, 15000L);
            toast("جست‌وجوی سنسور ضربان…");
        } catch (SecurityException e) {
            bleState("denied");
            toast("دسترسی بلوتوث رد شد");
        }
    }

    private final ScanCallback scanCallback = new ScanCallback() {
        @Override
        public void onScanResult(int callbackType, ScanResult result) {
            BluetoothDevice device = result.getDevice();
            main.removeCallbacks(scanTimeout);
            try {
                scanner.stopScan(this);
            } catch (Exception ignored) {
            }
            bleState("scanning", "سنسور پیدا شد؛ در حال اتصال…");
            try {
                gatt = device.connectGatt(MainActivity.this, false, gattCallback);
            } catch (SecurityException e) {
                bleState("error", "اتصال بلوتوث ممکن نشد");
                toast("اتصال بلوتوث ممکن نشد");
            }
        }
    };

    private boolean hrSeen = false;

    private final BluetoothGattCallback gattCallback = new BluetoothGattCallback() {
        @Override
        public void onConnectionStateChange(BluetoothGatt g, int status, int newState) {
            if (newState == BluetoothProfile.STATE_CONNECTED) {
                g.discoverServices();
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                bleState("disconnected");
                toast("سنسور قطع شد");
            }
        }

        @Override
        public void onServicesDiscovered(BluetoothGatt g, int status) {
            BluetoothGattService svc = g.getService(HR_SERVICE);
            if (svc == null) {
                bleState("error", "این دستگاه سرویس ضربان قلب ندارد.");
                toast("سنسور ضربان پیدا نشد");
                return;
            }
            BluetoothGattCharacteristic ch = svc.getCharacteristic(HR_MEASUREMENT);
            if (ch == null) {
                return;
            }
            g.setCharacteristicNotification(ch, true);
            try {
                android.bluetooth.BluetoothGattDescriptor cccd =
                        ch.getDescriptor(UUID.fromString("00002902-0000-1000-8000-00805f9b34fb"));
                if (cccd != null) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        g.writeDescriptor(cccd, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
                    } else {
                        cccd.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
                        g.writeDescriptor(cccd);
                    }
                }
            } catch (Exception ignored) {
            }
            // تا وقتی اولین ضربان واقعی نرسیده، «وصل» اعلام نمی‌کنیم.
            bleState("scanning", "سنسور پاسخ داد؛ در انتظار اولین ضربان…");
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic c) {
            handleHr(c);
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic c, byte[] value) {
            handleHr(c);
        }
    };

    private void handleHr(BluetoothGattCharacteristic c) {
        if (c == null || c.getValue() == null || c.getValue().length < 2) {
            return;
        }
        byte[] v = c.getValue();
        int flags = v[0] & 0xFF;
        int hr = ((flags & 0x01) != 0 && v.length >= 3)
                ? ((v[1] & 0xFF) | ((v[2] & 0xFF) << 8))
                : (v[1] & 0xFF);
        if (hr <= 0) {
            return;
        }
        // اگر سنسور بازه‌های RR را بفرستد (بیت ۰x10 در flags)، HRV واقعی هم حساب می‌شود.
        // این کار فقط با سنسورهای سینه‌ای و بعضی ساعت‌ها ممکن است؛ بیشتر ساعت‌های مچی RR نمی‌فرستند.
        try {
            int off = ((flags & 0x01) != 0) ? 3 : 2;
            if ((flags & 0x08) != 0) {
                off += 2;  // انرژی مصرفی
            }
            if ((flags & 0x10) != 0) {
                java.util.ArrayList<Integer> rr = new java.util.ArrayList<Integer>();
                while (off + 1 < v.length) {
                    int raw = (v[off] & 0xFF) | ((v[off + 1] & 0xFF) << 8);
                    off += 2;
                    if (raw > 0) {
                        rr.add(Integer.valueOf(raw));
                    }
                }
                if (rr.size() >= 3) {
                    double sum = 0;
                    int n = 0;
                    for (int i = 1; i < rr.size(); i++) {
                        double d = (rr.get(i).intValue() - rr.get(i - 1).intValue()) / 1024.0;
                        sum += d * d;
                        n++;
                    }
                    if (n > 0) {
                        int ms = (int) Math.round(Math.sqrt(sum / n));
                        if (ms > 0 && ms < 300) {
                            lastHrv = ms;
                        }
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        if (!hrSeen) {
            hrSeen = true;
            bleState("connected");
        }
        final int value = hr;
        main.post(new Runnable() {
            public void run() {
                if (web != null) {
                    web.evaluateJavascript("window.__twinHr && window.__twinHr(" + value + "," + lastHrv + ")", null);
                }
            }
        });
        long now = System.currentTimeMillis();
        if (now - lastPost < 10000 || ingestUrl == null || ingestUrl.isEmpty()) {
            return;
        }
        lastPost = now;
        final String url = ingestUrl;
        final String token = ingestToken;
        new Thread(new Runnable() {
            public void run() {
                postHr(url, token, value, lastHrv);
            }
        }).start();
    }

    private void postHr(String url, String token, int hr, int hrv) {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(absUrl(url)).openConnection();
            conn.setRequestMethod("POST");
            conn.setConnectTimeout(10000);
            conn.setReadTimeout(15000);
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/json");
            String extra = (hrv > 0) ? (",\"hrv\":" + hrv) : "";
            String body = "{\"token\":\"" + token.replace("\"", "") + "\",\"heart_rate\":" + hr
                    + extra + ",\"source\":\"android-ble\"}";
            try (OutputStream os = conn.getOutputStream()) {
                os.write(body.getBytes(StandardCharsets.UTF_8));
            }
            conn.getResponseCode();
        } catch (Exception ignored) {
        } finally {
            if (conn != null) {
                conn.disconnect();
            }
        }
    }

    private void appEvent(final String state, final String message) {
        main.post(new Runnable() {
            public void run() {
                if (web == null) {
                    return;
                }
                String safe = message == null ? "" : message.replace("\\", "").replace("'", " ").replace("\n", " ");
                web.evaluateJavascript("window.__appUpdate && window.__appUpdate('" + state + "','" + safe + "')", null);
            }
        });
    }

    private void healthEvent(final String state, final String msg) {
        main.post(new Runnable() {
            public void run() {
                if (web == null) {
                    return;
                }
                String safe = msg == null ? "" : msg.replace("\\", "").replace("'", " ").replace("\n", " ");
                web.evaluateJavascript(
                        "window.__twinHealth && window.__twinHealth('" + state + "','" + safe + "')", null);
            }
        });
    }

    private void downloadAndInstall(final String rawUrl) {
        final String url = absUrl(rawUrl);
        if (url == null || url.isEmpty()) {
            appEvent("error", "آدرس فایل به‌روزرسانی خالی است.");
            return;
        }
        appEvent("downloading", "دانلود به‌روزرسانی شروع شد…");
        new Thread(new Runnable() {
            public void run() {
                File dir = new File(getCacheDir(), "apk");
                if (!dir.exists() && !dir.mkdirs()) {
                    appEvent("error", "پوشهٔ دانلود ساخته نشد.");
                    return;
                }
                File out = new File(dir, "update.apk");
                java.io.InputStream in = null;
                java.io.FileOutputStream fo = null;
                try {
                    java.net.HttpURLConnection c = (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
                    c.setInstanceFollowRedirects(true);
                    c.setConnectTimeout(20000);
                    c.setReadTimeout(60000);
                    c.connect();
                    if (c.getResponseCode() >= 400) {
                        appEvent("error", "دانلود نشد (کد " + c.getResponseCode() + ").");
                        return;
                    }
                    in = c.getInputStream();
                    fo = new java.io.FileOutputStream(out);
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        fo.write(buf, 0, n);
                    }
                    fo.flush();
                    fo.close();
                    in.close();
                    final long size = out.length();
                    // اگر پاسخ سرور صفحهٔ HTML باشد (مثلاً خطای ۴۰۴)، نصب‌کننده فایل خراب می‌سازد؛
                    // پس امضای فایل APK را بررسی می‌کنیم.
                    boolean isApk = false;
                    try {
                        java.io.FileInputStream chk = new java.io.FileInputStream(out);
                        byte[] magic = new byte[2];
                        int got = chk.read(magic);
                        chk.close();
                        isApk = got == 2 && magic[0] == 'P' && magic[1] == 'K';
                    } catch (Exception ignored) {
                    }
                    if (!isApk) {
                        appEvent("error", "فایل دانلودشده APK نیست؛ دوباره تلاش کن.");
                        return;
                    }
                    main.post(new Runnable() {
                        public void run() {
                            Uri uri = Uri.parse("content://" + ApkProvider.AUTHORITY + "/update.apk");
                            if (canInstallPackages()) {
                                appEvent("ready", "فایل دانلود شد (" + (size / 1048576) + " مگابایت)؛ نصب را تأیید کن.");
                                launchInstall(uri);
                            } else {
                                pendingApkUri = uri;
                                appEvent("permission", "اجازهٔ «نصب برنامه‌های ناشناس» برای این اپ روشن نیست؛ صفحهٔ تنظیمات باز شد. روشنش کن و برگرد.");
                                try {
                                    Intent s = new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                            Uri.parse("package:" + getPackageName()));
                                    startActivityForResult(s, INSTALL_REQ);
                                } catch (Exception e) {
                                    appEvent("error", "باز کردن صفحهٔ اجازهٔ نصب نشد: " + e.getMessage());
                                }
                            }
                        }
                    });
                } catch (Exception e) {
                    appEvent("error", "دانلود به‌روزرسانی نشد: " + e.getMessage());
                } finally {
                    try { if (fo != null) fo.close(); } catch (Exception ignored) { }
                    try { if (in != null) in.close(); } catch (Exception ignored) { }
                }
            }
        }).start();
    }

    /** آدرس نسبی (مثل /media/app/boxing-academy.apk) را با میزبان سایت کامل می‌کند. */
    private String absUrl(String url) {
        if (url == null) {
            return "";
        }
        String u = url.trim();
        if (u.startsWith("http://") || u.startsWith("https://")) {
            return u;
        }
        String base = HOME;
        try {
            if (web != null && web.getUrl() != null && web.getUrl().startsWith("http")) {
                base = web.getUrl();
            }
        } catch (Exception ignored) {
        }
        try {
            return new java.net.URL(new java.net.URL(base), u).toString();
        } catch (Exception e) {
            return base.endsWith("/") ? base + u.replaceFirst("^/", "") : base;
        }
    }

    /** آیا این اپ اجازهٔ نصب برنامه را دارد؟ (اندروید ۸ به بالا) */
    private boolean canInstallPackages() {
        try {
            if (android.os.Build.VERSION.SDK_INT >= 26) {
                return getPackageManager().canRequestPackageInstalls();
            }
            return true;
        } catch (Throwable e) {
            return true;
        }
    }

    private void launchInstall(Uri uri) {
        try {
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(uri, "application/vnd.android.package-archive");
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            appEvent("error", "باز کردن نصب‌کننده نشد: " + e.getMessage());
        }
    }

    private void stopBle0() {
        main.removeCallbacks(scanTimeout);
        try {
            if (scanner != null) {
                scanner.stopScan(scanCallback);
            }
        } catch (Exception ignored) {
        }
        scanner = null;
        if (gatt != null) {
            try {
                gatt.close();
            } catch (Exception ignored) {
            }
            gatt = null;
        }
    }

    private void toast(String text) {
        Toast.makeText(this, text, Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onDestroy() {
        stopBle0();
        super.onDestroy();
    }
}

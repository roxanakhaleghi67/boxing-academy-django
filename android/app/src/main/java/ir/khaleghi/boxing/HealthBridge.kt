package ir.khaleghi.boxing

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * پل سلامت: یک سرویس کوچک داخل خودِ اپ که تا وقتی روشن است، هر چند دقیقه دادهٔ
 * واقعی را از Health Connect (که خودش دادهٔ Google Fit، Samsung Health، Fitbit،
 * Garmin و ساعت‌ها را جمع می‌کند) می‌خواند و به دوقلوی دیجیتال در سایت می‌فرستد.
 *
 * هیچ عددی ساخته نمی‌شود؛ هرچه در Health Connect باشد خوانده و همان فرستاده می‌شود.
 * Health Connect خودش «فشار» (push) نمی‌دهد، پس این سرویس هر ۵ دقیقه یک بار
 * می‌خواند. برای ضربان لحظه‌به‌لحظه همان کانال بلوتوث قلب است.
 */
class HealthBridge : Service() {

    companion object {
        const val ACTION_START = "ir.khaleghi.boxing.bridge.START"
        const val ACTION_STOP = "ir.khaleghi.boxing.bridge.STOP"
        const val EXTRA_URL = "url"
        const val EXTRA_TOKEN = "token"
        private const val CHANNEL = "kh_boxing_health"
        private const val NOTIF_ID = 4711
        private const val PREFS = "kh_boxing_bridge"
        private const val INTERVAL_MS = 5 * 60 * 1000L

        private fun prefs(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

        /** روشن کردن پل و به‌خاطر سپردن اینکه کاربر آن را خواسته است. */
        @JvmStatic
        fun start(ctx: Context, url: String, token: String) {
            prefs(ctx).edit()
                .putString("url", url)
                .putString("token", token)
                .putBoolean("want", true)
                .apply()
            val i = Intent(ctx, HealthBridge::class.java).setAction(ACTION_START)
                .putExtra(EXTRA_URL, url).putExtra(EXTRA_TOKEN, token)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) ctx.startForegroundService(i) else ctx.startService(i)
        }

        @JvmStatic
        fun stop(ctx: Context) {
            prefs(ctx).edit().putBoolean("want", false).apply()
            ctx.stopService(Intent(ctx, HealthBridge::class.java).setAction(ACTION_STOP))
        }

        /** اگر کاربر قبلاً پل را روشن کرده بود، با باز شدن اپ دوباره روشن می‌شود. */
        @JvmStatic
        fun autoStartIfWanted(ctx: Context) {
            val p = prefs(ctx)
            if (!p.getBoolean("want", false)) return
            val url = p.getString("url", "") ?: ""
            val token = p.getString("token", "") ?: ""
            if (url.isEmpty() || token.isEmpty()) return
            start(ctx, url, token)
        }

        @JvmStatic
        fun running(ctx: Context): Boolean = prefs(ctx).getBoolean("running", false)

        /** وضعیت خوانا برای صفحهٔ سایت: روشن/خاموش، آخرین ارسال و پیام آخر. */
        @JvmStatic
        fun statusText(ctx: Context): String {
            val p = prefs(ctx)
            if (!p.getBoolean("running", false)) {
                return if (p.getBoolean("want", false))
                    "پل سلامت خاموش است (قبلاً روشن بوده). برای روشن شدن، اپ را باز نگه دار."
                else
                    "پل سلامت خاموش است."
            }
            val at = p.getLong("last_at", 0L)
            val msg = p.getString("last_msg", "") ?: ""
            val when_ = if (at > 0) SimpleDateFormat("HH:mm", Locale.US).format(Date(at)) else "—"
            val n = p.getInt("last_days", 0)
            return "پل سلامت روشن است · آخرین ارسال " + when_ +
                (if (n > 0) " (" + n + " روز)" else "") + (if (msg.isEmpty()) "" else " · " + msg)
        }

        private fun put(ctx: Context, msg: String, days: Int) {
            prefs(ctx).edit()
                .putBoolean("running", true)
                .putLong("last_at", System.currentTimeMillis())
                .putString("last_msg", msg)
                .putInt("last_days", days)
                .apply()
        }
    }

    @Volatile private var stop = false
    private var worker: Thread? = null
    private var url = ""
    private var token = ""

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent != null && intent.action == ACTION_STOP) {
            stop = true
            prefs(this).edit().putBoolean("running", false).apply()
            stopSelf()
            return START_NOT_STICKY
        }
        val p = prefs(this)
        url = intent?.getStringExtra(EXTRA_URL) ?: p.getString("url", "") ?: ""
        token = intent?.getStringExtra(EXTRA_TOKEN) ?: p.getString("token", "") ?: ""
        p.edit().putString("url", url).putString("token", token)
            .putBoolean("want", true).putBoolean("running", true).apply()
        startForegroundSafe(notify("پل سلامت روشن شد؛ در حال خواندن داده…"))
        if (worker == null || worker?.isAlive != true) {
            stop = false
            val t = Thread { loop() }
            t.isDaemon = true
            worker = t
            t.start()
        }
        return START_STICKY
    }

    private fun loop() {
        var first = true
        while (!stop) {
            var days = 0
            var msg = ""
            try {
                if (url.isEmpty() || token.isEmpty()) {
                    days = 0
                    msg = "آدرس یا توکن دریافت داده در دسترس نیست؛ از صفحهٔ دوقلوی دیجیتال دوباره روشن کن."
                } else {
                    val d = HealthSync.readDays(this, 2)
                    days = d.size
                    val sent = HealthSync.syncMap(this, url, token, d)
                    msg = when {
                        d.isEmpty() -> "از Health Connect دادهٔ تازه‌ای خوانده نشد (یا دسترسی داده نشده)."
                        sent == 0 -> "داده خوانده شد ولی ارسال به سایت انجام نشد؛ اینترنت گوشی را بررسی کن."
                        else -> "دادهٔ " + sent + " روز ثبت شد."
                    }
                }
            } catch (e: Throwable) {
                days = 0
                val m = e.message ?: e.javaClass.simpleName
                msg = "خطا در خواندن: " + m
            }
            put(this, msg, days)
            updateNotification(if (days > 0) "آخرین ارسال: " + days + " روز داده · " + msg else msg)
            var slept = 0L
            val wait = if (first) 20_000L else INTERVAL_MS
            first = false
            while (!stop && slept < wait) {
                try {
                    Thread.sleep(1000)
                } catch (e: InterruptedException) {
                    return
                }
                slept += 1000
            }
        }
    }

    override fun onDestroy() {
        stop = true
        prefs(this).edit().putBoolean("running", false).apply()
        worker?.interrupt()
        worker = null
        super.onDestroy()
    }

    private fun startForegroundSafe(n: Notification) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        } else {
            startForeground(NOTIF_ID, n)
        }
    }

    private fun updateNotification(text: String) {
        try {
            (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager)
                .notify(NOTIF_ID, notify(text))
        } catch (e: Throwable) {
        }
    }

    private fun notify(text: String): Notification {
        val mgr = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val ch = NotificationChannel(CHANNEL, "پل سلامت", NotificationManager.IMPORTANCE_LOW)
            ch.description = "همگام‌سازی دادهٔ سلامت گوشی با دوقلوی دیجیتال"
            mgr.createNotificationChannel(ch)
        }
        val open = packageManager.getLaunchIntentForPackage(packageName)
        val b = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
            Notification.Builder(this, CHANNEL) else Notification.Builder(this)
        b.setContentTitle("kh boxing · پل سلامت")
            .setContentText(text)
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setOngoing(true)
        if (open != null) {
            b.setContentIntent(PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE))
        }
        return b.build()
    }
}

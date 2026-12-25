package ir.khaleghi.boxing

import android.content.Context
import android.content.Intent
import androidx.activity.result.contract.ActivityResultContract
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.PermissionController
import androidx.health.connect.client.aggregate.AggregateMetric
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.HeartRateVariabilityRmssdRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.WeightRecord
import androidx.health.connect.client.request.AggregateRequest
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import kotlinx.coroutines.runBlocking
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate
import java.time.ZoneId
import kotlin.reflect.KClass

/**
 * خواندن مستقیم داده از Health Connect (همان Google Health) و فرستادن آن به دوقلوی دیجیتال.
 * روی اندروید ۱۴ به بالا خودِ سیستم Health Connect را دارد؛ روی اندروید ۹ تا ۱۳ باید اپ
 * Health Connect نصب باشد. هیچ عددی ساخته نمی‌شود: فقط شاخص‌هایی که واقعاً در Health Connect
 * وجود دارند خوانده و ارسال می‌شوند.
 */
object HealthSync {

    private val RECORDS: List<KClass<out Record>> = listOf(
        HeartRateRecord::class,
        RestingHeartRateRecord::class,
        HeartRateVariabilityRmssdRecord::class,
        StepsRecord::class,
        SleepSessionRecord::class,
        ActiveCaloriesBurnedRecord::class,
        ExerciseSessionRecord::class,
        WeightRecord::class,
    )

    fun readPermissions(): Set<String> = RECORDS.map { HealthPermission.getReadPermission(it) }.toSet()

    /** 1 = در دسترس نیست، 2 = اپ Health Connect باید به‌روز شود، 3 = آماده. */
    fun status(ctx: Context): Int = try {
        HealthConnectClient.getSdkStatus(ctx)
    } catch (e: Throwable) {
        HealthConnectClient.SDK_UNAVAILABLE
    }

    /** معنی عدد وضعیت، به زبان آدمیزاد. */
    fun statusText(ctx: Context): String = when (status(ctx)) {
        HealthConnectClient.SDK_AVAILABLE -> "آماده"
        HealthConnectClient.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED -> "اپ Health Connect باید به‌روز شود"
        else -> "در دسترس نیست"
    }

    /** گزارش تشخیصی برای اینکه دقیقاً بدانیم چرا Health Connect کار نمی‌کند. */
    fun diagnostics(ctx: Context): String {
        val sb = StringBuilder()
        sb.append("اندروید ").append(android.os.Build.VERSION.RELEASE)
        sb.append(" (API ").append(android.os.Build.VERSION.SDK_INT).append(")")
        sb.append(" · ").append(android.os.Build.MANUFACTURER).append(" ").append(android.os.Build.MODEL)
        var st = -1
        try {
            st = HealthConnectClient.getSdkStatus(ctx)
        } catch (e: Throwable) {
            sb.append(" · خطای وضعیت: ").append(e.javaClass.simpleName).append(": ").append(e.message)
        }
        sb.append(" · وضعیت Health Connect: ").append(st).append(" (").append(statusText(ctx)).append(")")
        val provider = try {
            ctx.packageManager.getPackageInfo("com.google.android.apps.healthdata", 0)
            "نصب است"
        } catch (e: Throwable) {
            "نصب نیست"
        }
        sb.append(" · اپ Health Connect: ").append(provider)
        val granted = try {
            grantedPermissions(ctx).size
        } catch (e: Throwable) {
            -1
        }
        sb.append(" · دسترسی‌های داده‌شده: ").append(granted).append(" از ").append(readPermissions().size)
        if (granted in 0 until readPermissions().size) {
            sb.append(" · نداده: ").append(missingPermissions(ctx).joinToString("، "))
        }
        return sb.toString()
    }

    fun permissionContract(): ActivityResultContract<Set<String>, Set<String>> =
        PermissionController.createRequestPermissionResultContract()

    /** فهرست کوتاه اجازه‌هایی که هنوز داده نشده‌اند (برای راهنمایی دقیق کاربر). */
    fun missingPermissions(ctx: Context): List<String> {
        val ok = try {
            grantedPermissions(ctx)
        } catch (e: Throwable) {
            emptySet()
        }
        return readPermissions().filter { it !in ok }.map { it.replace("android.permission.health.", "") }
    }

    /** صفحهٔ مدیریت دادهٔ Health Connect؛ همان‌جا می‌شود اجازهٔ برنامه‌ها را روشن کرد. */
    fun manageIntent(ctx: Context): Intent? = try {
        HealthConnectClient.getHealthConnectManageDataIntent(ctx)
    } catch (e: Throwable) {
        null
    }

    fun permissionIntent(ctx: Context): Intent = permissionContract().createIntent(ctx, readPermissions())

    fun parsePermissionResult(resultCode: Int, data: Intent?): Set<String> =
        permissionContract().parseResult(resultCode, data)

    fun grantedPermissions(ctx: Context): Set<String> = runBlocking {
        try {
            HealthConnectClient.getOrCreate(ctx).permissionController.getGrantedPermissions()
        } catch (e: Throwable) {
            emptySet()
        }
    }

    /** برای هر روز از روزهای آخر، شاخص‌های موجود در Health Connect را می‌خواند. */
    fun readDays(ctx: Context, days: Int): Map<String, Map<String, Double>> = runBlocking {
        val out = LinkedHashMap<String, Map<String, Double>>()
        val client = try {
            HealthConnectClient.getOrCreate(ctx)
        } catch (e: Throwable) {
            return@runBlocking out
        }
        val ok = try {
            client.permissionController.getGrantedPermissions()
        } catch (e: Throwable) {
            emptySet()
        }
        if (ok.isEmpty()) return@runBlocking out

        val metrics = LinkedHashSet<AggregateMetric<*>>()
        if (HealthPermission.getReadPermission(StepsRecord::class) in ok) metrics.add(StepsRecord.COUNT_TOTAL)
        if (HealthPermission.getReadPermission(RestingHeartRateRecord::class) in ok) metrics.add(RestingHeartRateRecord.BPM_AVG)
        if (HealthPermission.getReadPermission(HeartRateRecord::class) in ok) {
            metrics.add(HeartRateRecord.BPM_AVG)
            metrics.add(HeartRateRecord.BPM_MAX)
        }
        if (HealthPermission.getReadPermission(SleepSessionRecord::class) in ok) metrics.add(SleepSessionRecord.SLEEP_DURATION_TOTAL)
        if (HealthPermission.getReadPermission(ActiveCaloriesBurnedRecord::class) in ok) metrics.add(ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL)
        if (HealthPermission.getReadPermission(ExerciseSessionRecord::class) in ok) metrics.add(ExerciseSessionRecord.EXERCISE_DURATION_TOTAL)
        if (HealthPermission.getReadPermission(WeightRecord::class) in ok) metrics.add(WeightRecord.WEIGHT_AVG)
        val hrvOk = HealthPermission.getReadPermission(HeartRateVariabilityRmssdRecord::class) in ok

        val zone = ZoneId.systemDefault()
        val today = LocalDate.now(zone)
        val span = days.coerceIn(1, 90)
        for (i in span - 1 downTo 0) {
            val day = today.minusDays(i.toLong())
            val start = day.atStartOfDay(zone).toInstant()
            val end = day.plusDays(1).atStartOfDay(zone).toInstant()
            val m = HashMap<String, Double>()
            if (metrics.isNotEmpty()) {
                try {
                    val res = client.aggregate(
                        AggregateRequest(metrics = metrics, timeRangeFilter = TimeRangeFilter.between(start, end))
                    )
                    (res[StepsRecord.COUNT_TOTAL] as? Long)?.let { if (it > 0) m["steps"] = it.toDouble() }
                    (res[RestingHeartRateRecord.BPM_AVG] as? Long)?.let { m["resting_hr"] = it.toDouble() }
                    (res[HeartRateRecord.BPM_AVG] as? Long)?.let { m["heart_rate"] = it.toDouble() }
                    (res[HeartRateRecord.BPM_MAX] as? Long)?.let { m["max_hr"] = it.toDouble() }
                    (res[SleepSessionRecord.SLEEP_DURATION_TOTAL] as? java.time.Duration)?.let {
                        val h = it.toMinutes() / 60.0
                        if (h > 0) m["sleep_h"] = Math.round(h * 10.0) / 10.0
                    }
                    (res[ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL] as? androidx.health.connect.client.units.Energy)?.let {
                        val kcal = it.inKilocalories
                        if (kcal > 0) m["active_kcal"] = kcal
                    }
                    (res[ExerciseSessionRecord.EXERCISE_DURATION_TOTAL] as? java.time.Duration)?.let {
                        val mins = it.toMinutes()
                        if (mins > 0) m["workout_min"] = mins.toDouble()
                    }
                    (res[WeightRecord.WEIGHT_AVG] as? androidx.health.connect.client.units.Mass)?.let {
                        val kg = it.inKilograms
                        if (kg > 0) m["weight_kg"] = Math.round(kg * 10.0) / 10.0
                    }
                } catch (e: Throwable) {
                    // اگر یک شاخص در این بازه نبود، بقیه خوانده می‌شوند.
                }
            }
            if (hrvOk) {
                try {
                    val r = client.readRecords(
                        ReadRecordsRequest(
                            recordType = HeartRateVariabilityRmssdRecord::class,
                            timeRangeFilter = TimeRangeFilter.between(start, end),
                        )
                    )
                    val vals = r.records.map { it.heartRateVariabilityMillis }
                    if (vals.isNotEmpty()) m["hrv"] = Math.round(vals.average() * 10.0) / 10.0
                } catch (e: Throwable) {
                }
            }
            if (m.isNotEmpty()) out[day.toString()] = m
        }
        out
    }

    /** داده را به سایت می‌فرستد و متن خلاصهٔ فارسی برمی‌گرداند. */
    fun sync(ctx: Context, ingestUrl: String, token: String, days: Int): String {
        if (ingestUrl.isNullOrEmpty() || token.isNullOrEmpty()) {
            return "آدرس یا توکن دریافت داده خالی است."
        }
        val data = readDays(ctx, days)
        if (data.isEmpty()) {
            return "از Health Connect داده‌ای خوانده نشد (یا دسترسی داده نشده)."
        }
        val sent = syncMap(ctx, ingestUrl, token, data)
        return if (sent == 0) {
            "داده خوانده شد ولی ارسال به سایت انجام نشد؛ اینترنت گوشی را بررسی کن."
        } else {
            "از Health Connect دادهٔ $sent روز ثبت شد."
        }
    }

    /** همان ارسال، وقتی داده از قبل خوانده شده است (پل سلامت یک بار می‌خواند). */
    fun syncMap(ctx: Context, ingestUrl: String, token: String, data: Map<String, Map<String, Double>>): Int {
        if (ingestUrl.isNullOrEmpty() || token.isNullOrEmpty()) return 0
        var sent = 0
        for ((day, m) in data) {
            val body = StringBuilder("{")
            body.append("\"token\":\"").append(token).append("\"")
            body.append(",\"source\":\"healthconnect\"")
            body.append(",\"note\":\"Health Connect ").append(day).append("\"")
            for ((k, v) in m) {
                body.append(",\"").append(k).append("\":")
                if (k == "sleep_h" || k == "weight_kg" || k == "hrv") {
                    body.append(v)
                } else {
                    body.append(v.toLong())
                }
            }
            body.append("}")
            if (post(ingestUrl, body.toString())) sent++
        }
        return sent
    }

    private fun post(url: String, json: String): Boolean {
        var conn: HttpURLConnection? = null
        try {
            conn = URL(url).openConnection() as HttpURLConnection
            conn.requestMethod = "POST"
            conn.connectTimeout = 20000
            conn.readTimeout = 40000
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.outputStream.use { it.write(json.toByteArray(Charsets.UTF_8)) }
            val code = conn.responseCode
            return code in 200..299
        } catch (e: Throwable) {
            return false
        } finally {
            try {
                conn?.disconnect()
            } catch (e: Throwable) {
            }
        }
    }
}

/* مقایسهٔ حرکت ورزشکار با فیلم مرجع.
 *
 * مدل تخمین وضعیت بدن (MediaPipe Pose) به‌صورت محلی روی سرور خودمان است و در
 * مرورگر گوشی ورزشکار اجرا می‌شود: هیچ فیلمی به سرور فرستاده نمی‌شود و هیچ
 * هزینهٔ API وجود ندارد.
 *
 * سنجه‌ها: بازشدن آرنج، بازشدن شانه، چرخش تنه (زاویهٔ خط شانه و خط لگن) و
 * خم‌شدن زانوی پای جلو. برای مقایسه، هر دو حرکت روی «درصد پیشرفت حرکت»
 * بازنمونه‌گیری می‌شوند (ذخیره ۴۰ نقطه) و اختلاف‌ها گزارش می‌شود.
 */
(function () {
  "use strict";
  var POSE_BASE = "/media/pose/";
  var N = 40;               // تعداد نقطه‌های بازنمونه‌گیری
  var RECORD_MS = 4000;     // مدت ضبط حرکت ورزشکار
  var landmarker = null;
  var refSeries = null;

  function angleAt(a, b, c) {
    if (!a || !b || !c) return null;
    var v1x = a.x - b.x, v1y = a.y - b.y, v2x = c.x - b.x, v2y = c.y - b.y;
    var m = Math.hypot(v1x, v1y) * Math.hypot(v2x, v2y);
    if (!m) return null;
    var d = Math.max(-1, Math.min(1, (v1x * v2x + v1y * v2y) / m));
    return (Math.acos(d) * 180) / Math.PI;
  }

  function twist(lm) {
    var ls = lm[11], rs = lm[12], lh = lm[23], rh = lm[24];
    if (!ls || !rs || !lh || !rh) return null;
    var sh = Math.atan2(rs.y - ls.y, rs.x - ls.x);
    var hp = Math.atan2(rh.y - lh.y, rh.x - lh.x);
    var deg = ((sh - hp) * 180) / Math.PI;
    while (deg > 180) deg -= 360;
    while (deg < -180) deg += 360;
    return Math.abs(deg);
  }

  function pickArm(frames) {
    // دستی که مچش بیشترین جابه‌جایی را دارد، دستِ اجراکنندهٔ حرکت است
    var travel = [0, 0];
    for (var i = 1; i < frames.length; i++) {
      [15, 16].forEach(function (idx, k) {
        var a = frames[i - 1].lm[idx], b = frames[i].lm[idx];
        if (a && b) travel[k] += Math.hypot(b.x - a.x, b.y - a.y);
      });
    }
    return travel[0] >= travel[1] ? "left" : "right";
  }

  function metrics(lm, arm) {
    var s = arm === "left" ? 11 : 12, e = arm === "left" ? 13 : 14, w = arm === "left" ? 15 : 16;
    var hip = arm === "left" ? 23 : 24;
    var leadKnee = lm[25] && lm[26] ? angleAt(lm[23], lm[25], lm[27]) : null;
    return {
      elbow: angleAt(lm[s], lm[e], lm[w]),
      shoulder: angleAt(lm[hip], lm[s], lm[e]),
      twist: twist(lm),
      knee: leadKnee,
      wrist: lm[w] ? { x: lm[w].x, y: lm[w].y } : null,
    };
  }

  function activeWindow(series) {
    // پنجرهٔ حرکت: از اولین فریم پرسرعت تا آخرین فریم پرسرعت
    var speeds = [0], i;
    for (i = 1; i < series.length; i++) {
      var a = series[i - 1].wrist, b = series[i].wrist;
      speeds.push(a && b ? Math.hypot(b.x - a.x, b.y - a.y) : 0);
    }
    var max = Math.max.apply(null, speeds);
    if (!max) return [0, series.length - 1];
    var th = max * 0.3, first = 0, last = series.length - 1;
    for (i = 0; i < speeds.length; i++) { if (speeds[i] >= th) { first = Math.max(0, i - 1); break; } }
    for (i = speeds.length - 1; i >= 0; i--) { if (speeds[i] >= th) { last = Math.min(series.length - 1, i + 1); break; } }
    return [first, last >= first + 3 ? last : series.length - 1];
  }

  function resample(series, key) {
    var win = activeWindow(series);
    var a = win[0], b = win[1], out = [], i, j;
    var span = Math.max(1, b - a);
    for (i = 0; i < N; i++) {
      var target = a + (span * i) / (N - 1);
      var lo = Math.floor(target), hi = Math.min(b, lo + 1), f = target - lo;
      var va = series[lo] ? series[lo][key] : null, vb = series[hi] ? series[hi][key] : null;
      if (va == null && vb == null) { out.push(null); continue; }
      if (va == null) va = vb;
      if (vb == null) vb = va;
      out.push(va + (vb - va) * f);
    }
    var peak = 0, peakAt = 0;
    for (j = 0; j < out.length; j++) {
      if (out[j] != null && out[j] > peak) { peak = out[j]; peakAt = j; }
    }
    return { data: out, peak: peak, peakAt: peakAt / (N - 1), start: series[a] ? series[a].t : 0, end: series[b] ? series[b].t : 0 };
  }

  function stat(rs) {
    if (!rs) return null;
    var vals = rs.data.filter(function (v) { return v != null; });
    if (!vals.length) return null;
    return {
      peak: rs.peak,
      range: Math.max.apply(null, vals) - Math.min.apply(null, vals),
      peakAt: rs.peakAt,
      duration: Math.max(0.01, (rs.end - rs.start) / 1000),
    };
  }

  function drawChart(me, ref) {
    var cv = document.getElementById("chart");
    if (!cv || !me) return;
    var ctx = cv.getContext("2d"), w = cv.width, h = cv.height, pad = 34;
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(255,255,255,.18)";
    ctx.strokeRect(pad, 10, w - pad * 2, h - 34);
    ctx.fillStyle = "rgba(255,255,255,.6)";
    ctx.font = "14px sans-serif";
    ctx.fillText("بازشدن آرنج (درجه) در طول حرکت →", pad + 6, 24);
    var maxV = 180, i, seriesList = [{ s: me, color: "#4fd1ff" }];
    if (ref) seriesList.push({ s: ref, color: "#ffb454" });
    seriesList.forEach(function (item) {
      var rs = resampleFrom(item.s, "elbow");
      if (!rs) return;
      ctx.strokeStyle = item.color;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      rs.data.forEach(function (v, idx) {
        if (v == null) return;
        var x = pad + ((w - pad * 2) * idx) / (N - 1);
        var y = h - 20 - ((h - 60) * v) / maxV;
        if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    });
    ctx.fillStyle = "#4fd1ff";
    ctx.fillText("تو", w - 150, h - 6);
    if (ref) { ctx.fillStyle = "#ffb454"; ctx.fillText("مرجع", w - 95, h - 6); }
    for (i = 0; i <= 4; i++) {
      var yv = h - 20 - ((h - 60) * i * 45) / maxV;
      ctx.fillStyle = "rgba(255,255,255,.35)";
      ctx.fillText(String(i * 45), 4, yv + 4);
    }
  }

  var cache = {};
  function resampleFrom(series, key) {
    if (!series) return null;
    var id = (series.id || "") + key;
    if (!cache[id]) cache[id] = resample(series, key);
    return cache[id];
  }

  function fmt(v) { return v == null ? "—" : Math.round(v) + "°"; }

  function feedback(refStats, meStats) {
    var out = [];
    function add(name, delta, advice) {
      if (delta == null || isNaN(delta) || Math.abs(delta) < 10) return;
      out.push(name + ": " + (delta > 0 ? Math.round(delta) + " درجه بیشتر" : Math.round(-delta) + " درجه کمتر") + " از مرجع. " + advice);
    }
    if (refStats) {
      add("بازشدن آرنج در اوج ضربه", meStats.elbow.peak - refStats.elbow.peak,
          "برای ضربهٔ کشیده، آرنج را در لحظهٔ تماس کامل باز کن و بعد سریع به گارد برگرد.");
      add("چرخش تنه", meStats.twist.range - refStats.twist.range,
          "چرخش لگن و شانه را با هم انجام بده؛ قدرت ضربه از همین چرخش می‌آید.");
      add("بازشدن شانه", meStats.shoulder.peak - refStats.shoulder.peak,
          "زاویهٔ شانه را با گارد مرجع هم‌تراز کن تا مسیر مشت مستقیم بماند.");
      add("خم‌شدن زانوی پای جلو", meStats.knee.peak - refStats.knee.peak,
          "زانوی پای جلو را در لحظهٔ ضربه کمی خم نگه دار تا تعادل و برگشت سریع‌تر باشد.");
      var dt = (meStats.elbow.peakAt - refStats.elbow.peakAt) * 100;
      if (isNaN(dt)) dt = 0;
      if (Math.abs(dt) > 12) {
        out.push("زمان‌بندی: اوج سرعت ضربهٔ تو حدود " + Math.abs(Math.round(dt)) + " درصد " +
          (dt > 0 ? "دیرتر" : "زودتر") + " از مرجع است. تمرین: ضربه را با ضرب‌آهنگ مرجع اجرا کن.");
      }
    }
    out.push("آستانه‌های گزارش (۱۰ درجه و ۱۲ درصد زمان) پیش‌فرض باشگاه است و سرمربی می‌تواند آن را برای هر ورزشکار تغییر دهد.");
    return out;
  }

  function refresh(side) {
    if (!side || !side.frames) return;
    var meStats = {}, refStats = {};
    ["elbow", "shoulder", "twist", "knee"].forEach(function (k) {
      meStats[k] = stat(resampleFrom(side.frames, k)) || { peak: 0, range: 0, peakAt: 0, duration: 1 };
      refStats[k] = refSeries ? stat(resampleFrom(refSeries, k)) : null;
    });

    var card = document.getElementById("resultCard");
    card.hidden = false;
    document.getElementById("summary").innerHTML =
      "<p>دست تحلیل‌شده: <b>" + (side.arm === "left" ? "چپ" : "راست") + "</b> · مدت حرکت تو: " +
      meStats.elbow.duration.toFixed(1) + " ثانیه</p>";

    var tb = document.querySelector("#angleTable tbody");
    tb.innerHTML = "";
    var labels = { elbow: "بازشدن آرنج (اوج)", shoulder: "بازشدن شانه (اوج)", twist: "چرخش تنه (دامنه)", knee: "خم زانوی پای جلو (اوج)" };
    var pick = { elbow: "peak", shoulder: "peak", twist: "range", knee: "peak" };
    Object.keys(labels).forEach(function (k) {
      var a = refStats && refStats[k] ? refStats[k][pick[k]] : null;
      var b = meStats[k][pick[k]];
      var delta = a == null ? null : b - a;
      tb.innerHTML += "<tr><td>" + labels[k] + "</td><td>" + fmt(a) + "</td><td>" + fmt(b) +
        "</td><td>" + (delta == null ? "—" : (delta > 0 ? "+" : "") + Math.round(delta) + "°") + "</td></tr>";
    });

    drawChart(side.frames, refSeries);
    document.getElementById("feedback").innerHTML =
      "<h3>راه بهبود</h3><ul class='check-list'>" +
      feedback(refStats, meStats).map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
  }

  async function loadPose() {
    if (landmarker) return landmarker;
    var vision = await import(POSE_BASE + "vision_bundle.mjs");
    var fileset = await vision.FilesetResolver.forVisionTasks(POSE_BASE + "wasm");
    landmarker = await vision.PoseLandmarker.createFromOptions(fileset, {
      baseOptions: { modelAssetPath: POSE_BASE + "pose_landmarker_lite.task", delegate: "GPU" },
      runningMode: "VIDEO", numPoses: 1,
      minPoseDetectionConfidence: 0.5, minPosePresenceConfidence: 0.5, minTrackingConfidence: 0.5,
    });
    return landmarker;
  }

  function collect(video, ms) {
    return new Promise(async function (resolve) {
      var frames = [], t0 = performance.now(), det;
      try { det = await loadPose(); } catch (e) {
        console.warn("بارگذاری مدل حرکت ناموفق بود:", e);
        resolve(null);
        return;
      }
      function step(now) {
        var t = now - t0;
        if (video.readyState >= 2) {
          try {
            var res = det.detectForVideo(video, now);
            if (res && res.landmarks && res.landmarks[0]) frames.push({ t: t, lm: res.landmarks[0] });
          } catch (err) { console.warn("تحلیل فریم ناموفق:", err); }
        }
        if (t < ms && !video.ended) { requestAnimationFrame(step); } else { resolve(frames); }
      }
      requestAnimationFrame(step);
    });
  }

  function decorate(frames) {
    if (!frames || frames.length < 6) return null;
    var arm = pickArm(frames);
    var out = { id: "s" + Math.random().toString(36).slice(2), arm: arm, frames: [] };
    frames.forEach(function (f) {
      var m = metrics(f.lm, arm);
      out.frames.push({ t: f.t, elbow: m.elbow, shoulder: m.shoulder, twist: m.twist, knee: m.knee, wrist: m.wrist, lm: f.lm });
    });
    return out;
  }

  window.initTechniqueCompare = function (cfg) {
    var refVideo = document.getElementById("refVideo");
    var meVideo = document.getElementById("meVideo");
    var refBtn = document.getElementById("refBtn");
    var camBtn = document.getElementById("camBtn");
    var recBtn = document.getElementById("recBtn");
    var refState = document.getElementById("refState");
    var meState = document.getElementById("meState");
    var stream = null;

    if (refBtn) refBtn.addEventListener("click", async function () {
      if (!refVideo || !refVideo.src) return;
      refState.textContent = "در حال تحلیل فیلم مرجع…";
      refVideo.currentTime = 0;
      try { await refVideo.play(); } catch (e) { refVideo.muted = true; await refVideo.play(); }
      var frames = await collect(refVideo, Math.min(15000, (refVideo.duration || 6) * 1000 + 800));
      refVideo.pause();
      refSeries = decorate(frames);
      refState.textContent = refSeries
        ? "تحلیل مرجع آماده شد (" + refSeries.frames.length + " فریم)."
        : "در فیلم مرجع حرکت قابل تشخیصی پیدا نشد؛ فیلم واضح‌تری لازم است.";
    });

    if (camBtn) camBtn.addEventListener("click", async function () {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: 720, height: 960 }, audio: false });
        meVideo.srcObject = stream;
        await meVideo.play();
        meState.textContent = "دوربین روشن است. کادر را تنظیم کن و ضبط را بزن.";
        recBtn.disabled = false;
      } catch (e) {
        console.warn("دوربین در دسترس نبود:", e);
        meState.textContent = "دوربین در دسترس نیست. اجازهٔ دوربین را بده یا از مرورگر دیگری استفاده کن.";
      }
    });

    if (recBtn) recBtn.addEventListener("click", async function () {
      if (!stream) return;
      recBtn.disabled = true;
      meState.textContent = "ضبط و تحلیل حرکت…";
      var chunks = [], rec = null;
      try {
        rec = new MediaRecorder(stream, { mimeType: MediaRecorder.isTypeSupported("video/webm;codecs=vp9") ? "video/webm;codecs=vp9" : "video/webm" });
        rec.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
        rec.start();
      } catch (e) { console.warn("ضبط ویدیو پشتیبانی نشد:", e); }
      var frames = await collect(meVideo, RECORD_MS);
      if (rec && rec.state !== "inactive") {
        rec.stop();
        rec.onstop = function () {
          var blob = new Blob(chunks, { type: "video/webm" });
          if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
          meVideo.srcObject = null;
          meVideo.src = URL.createObjectURL(blob);
          meVideo.controls = true;
          meVideo.muted = false;
          meVideo.play().catch(function () {});
        };
      }
      var side = decorate(frames);
      if (!side) { meState.textContent = "حرکت در فیلم تشخیص داده نشد؛ نور و فاصله را بررسی کن."; recBtn.disabled = false; return; }
      meState.textContent = "تحلیل انجام شد.";
      refresh(side);
      recBtn.disabled = false;
    });
  };
})();

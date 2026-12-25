/* دکمهٔ به‌روزرسانی اپ: در سایت و داخل اپ، نسخهٔ نصب‌شده را با نسخهٔ سرور مقایسه می‌کند. */
(function () {
  "use strict";
  var box = document.getElementById("appUpdateBox");
  if (!box) return;
  var latest = parseInt(box.getAttribute("data-latest"), 10) || 0;
  var latestName = box.getAttribute("data-latest-name") || "";
  var url = box.getAttribute("data-apk") || "/media/app/boxing-academy.apk";
  var btn = document.getElementById("appUpdateBtn");
  var note = document.getElementById("appUpdateNote");
  var app = window.AndroidApp;
  var inApp = !!(app && typeof app.appVersionCode === "function");

  window.__appUpdate = function (state, msg) {
    if (note && msg) note.textContent = msg;
    if (!btn) return;
    if (state === "ready") {
      btn.textContent = "نصب نسخهٔ تازه";
    } else if (state === "permission") {
      btn.textContent = "دوباره تلاش کن";
    } else if (state === "downloading") {
      btn.textContent = "در حال دانلود…";
    }
  };

  function setNote(t) { if (note) note.textContent = t; }

  if (inApp) {
    var have = parseInt(app.appVersionCode(), 10) || 0;
    var haveName = (typeof app.appVersionName === "function") ? app.appVersionName() : have;
    if (have >= latest) {
      setNote("نسخهٔ نصب‌شدهٔ تو " + haveName + " است و به‌روز است.");
      if (btn) btn.hidden = true;
    } else {
      setNote("نسخهٔ نصب‌شدهٔ تو " + haveName + " است؛ نسخهٔ " + latestName + " آماده است.");
      if (btn) btn.textContent = "به‌روزرسانی اپ";
    }
  } else if (btn) {
    setNote("اگر سایت را داخل اپ باشگاه باز کنی، به‌روزرسانی را همین‌جا می‌توانی انجام دهی.");
  }

  if (btn) {
    btn.addEventListener("click", function (e) {
      if (inApp && typeof app.installUpdate === "function") {
        e.preventDefault();
        setNote("دانلود به‌روزرسانی شروع شد؛ چند لحظه صبر کن…");
        var abs = url.indexOf("http") === 0 ? url : (location.origin + url);
        try { app.installUpdate(abs); } catch (err) { setNote("شروع به‌روزرسانی نشد: " + err); }
      }
    });
  }
})();

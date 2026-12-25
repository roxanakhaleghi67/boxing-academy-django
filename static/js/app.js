(function () {
  "use strict";

  /* mobile nav */
  var nav = document.getElementById("mainNav");
  var toggle = document.getElementById("navToggle");
  if (toggle) toggle.addEventListener("click", function () { nav.classList.toggle("open"); });

  /* scroll reveal */
  var reveals = document.querySelectorAll("[data-reveal]");
  if ("IntersectionObserver" in window && reveals.length) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
    reveals.forEach(function (el) { io.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add("in"); });
  }
  /* safety net: reveal anything already inside the viewport (e.g. a tall window) */
  function revealInView() {
    var vh = window.innerHeight || 800;
    reveals.forEach(function (el) {
      if (el.classList.contains("in")) return;
      var r = el.getBoundingClientRect();
      if (r.top < vh - 30 && r.bottom > 0) el.classList.add("in");
    });
  }
  window.addEventListener("load", function () { revealInView(); setTimeout(revealInView, 900); });

  /* count-up */
  function fa(n) { try { return Number(n).toLocaleString("fa-IR"); } catch (e) { return String(n); } }
  var counters = document.querySelectorAll("[data-count]");
  function run(el) {
    var to = parseFloat(el.getAttribute("data-count")) || 0, suf = el.getAttribute("data-suffix") || "", t0 = null;
    function step(t) {
      if (!t0) t0 = t;
      var p = Math.min(1, (t - t0) / 1100);
      el.textContent = fa(Math.round(to * (1 - Math.pow(1 - p, 3)))) + suf;
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }
  if ("IntersectionObserver" in window && counters.length) {
    var co = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { run(e.target); co.unobserve(e.target); } });
    }, { threshold: 0.4 });
    counters.forEach(function (el) { co.observe(el); });
  } else { counters.forEach(run); }

  /* chat widget */
  var fab = document.getElementById("chatFab");
  var panel = document.getElementById("chatPanel");
  var close = document.getElementById("chatClose");
  var body = document.getElementById("chatBody");
  var form = document.getElementById("chatForm");
  var input = document.getElementById("chatInput");
  var quick = document.getElementById("chatQuick");
  function openChat() { panel.classList.add("open"); panel.setAttribute("aria-hidden", "false"); }
  function closeChat() { panel.classList.remove("open"); panel.setAttribute("aria-hidden", "true"); }
  if (fab) fab.addEventListener("click", function () { panel.classList.contains("open") ? closeChat() : openChat(); });
  if (close) close.addEventListener("click", closeChat);

  function add(role, text) {
    var d = document.createElement("div");
    d.className = "msg " + role;
    d.textContent = text;
    body.appendChild(d);
    body.scrollTop = body.scrollHeight;
    return d;
  }
  function ask(text) {
    add("me", text);
    var typing = add("bot", "…");
    var token = form.querySelector("[name=csrfmiddlewaretoken]");
    var data = new URLSearchParams();
    data.append("text", text);
    var headers = { "X-CSRFToken": token ? token.value : "", "Content-Type": "application/x-www-form-urlencoded" };
    var started = false;
    fetch("/chat/ask/stream/", { method: "POST", headers: headers, body: data })
      .then(function (r) {
        if (!r.ok || !r.body || !r.body.getReader) throw new Error("no-stream");
        var reader = r.body.getReader();
        var dec = new TextDecoder("utf-8");
        function pump() {
          return reader.read().then(function (res) {
            if (res.done) return;
            var chunk = dec.decode(res.value, { stream: true });
            if (chunk) {
              if (!started) { typing.textContent = ""; started = true; }
              typing.textContent += chunk;
              body.scrollTop = body.scrollHeight;
            }
            return pump();
          });
        }
        return pump();
      })
      .catch(function () {
        fetch("/chat/ask/", { method: "POST", headers: headers, body: data })
          .then(function (r) { return r.json(); })
          .then(function (j) { typing.textContent = j.reply || "پاسخی پیدا نشد."; })
          .catch(function () { typing.textContent = "ارتباط برقرار نشد؛ لطفاً دوباره تلاش کنید."; });
      });
  }
  if (form) form.addEventListener("submit", function (e) {
    e.preventDefault();
    var v = (input.value || "").trim();
    if (!v) return;
    input.value = "";
    ask(v);
  });
  if (quick) quick.querySelectorAll("button").forEach(function (b) {
    b.addEventListener("click", function () { ask(b.getAttribute("data-q")); });
  });
})();

/* PWA: register the service worker and offer an install button */
(function () {
  "use strict";
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }
  var btn = document.getElementById("pwaInstall");
  var deferred = null;
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferred = e;
    if (btn) btn.hidden = false;
  });
  if (btn) btn.addEventListener("click", function () {
    if (!deferred) { btn.hidden = true; return; }
    deferred.prompt();
    deferred.userChoice.then(function () { deferred = null; btn.hidden = true; });
  });
  window.addEventListener("appinstalled", function () { if (btn) btn.hidden = true; });
})();

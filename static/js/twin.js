/* Digital twin: light Three.js neon figure with a CSS fallback. */
(function () {
  "use strict";
  var stage = document.getElementById("twinStage");
  if (!stage) return;
  var data = { readiness: 60, fatigue: 40, level: "ok" };
  var raw = document.getElementById("twinData");
  if (raw) { try { data = JSON.parse(raw.textContent); } catch (e) {} }

  var PALETTE = {
    ok: { main: 0x2ee6c8, glow: 0x1e90ff, accent: 0xe8c15b },
    warning: { main: 0xe8c15b, glow: 0xff8a3d, accent: 0xffd166 },
    critical: { main: 0xff2b4a, glow: 0xff2b4a, accent: 0xff7a8a }
  };
  var pal = PALETTE[data.level] || PALETTE.ok;

  function cssFallback() {
    stage.classList.add("twin-stage--fallback", "is-" + data.level);
    stage.innerHTML = '<div class="neon-body"><span class="neon-ring"></span><span class="neon-head"></span><span class="neon-torso"></span><span class="neon-arm l"></span><span class="neon-arm r"></span><span class="neon-leg l"></span><span class="neon-leg r"></span></div>';
  }

  if (typeof THREE === "undefined") { cssFallback(); return; }

  var w = stage.clientWidth || 480, h = 380;
  var renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(w, h);
  stage.appendChild(renderer.domElement);

  var scene = new THREE.Scene();
  var camera = new THREE.PerspectiveCamera(38, w / h, 0.1, 100);
  camera.position.set(0, 1.25, 4.1);
  camera.lookAt(0, 1.0, 0);

  scene.add(new THREE.AmbientLight(0x88aaff, 0.55));
  var key = new THREE.PointLight(pal.main, 2.4, 20); key.position.set(3, 4, 3); scene.add(key);
  var rim = new THREE.PointLight(pal.glow, 2.0, 20); rim.position.set(-3, 2, -2); scene.add(rim);

  function mat(color, emis) {
    return new THREE.MeshStandardMaterial({ color: 0x101820, emissive: color, emissiveIntensity: emis, metalness: 0.55, roughness: 0.28 });
  }
  var group = new THREE.Group(); scene.add(group);
  var parts = [];
  function add(geo, color, emis, x, y, z, sx, sy, sz) {
    var m = new THREE.Mesh(geo, mat(color, emis));
    m.position.set(x, y, z);
    if (sx) m.scale.set(sx, sy, sz);
    group.add(m); parts.push(m);
    var wire = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: color, wireframe: true, transparent: true, opacity: 0.35 }));
    wire.scale.copy(m.scale).multiplyScalar(1.02); wire.position.copy(m.position);
    group.add(wire);
    return m;
  }

  /* head, torso, arms, gloves, legs (low poly, cheerful robot-boxer) */
  add(new THREE.IcosahedronGeometry(0.32, 1), pal.main, 0.9, 0, 2.05, 0);
  add(new THREE.CapsuleGeometry(0.34, 0.7, 4, 12), pal.glow, 0.7, 0, 1.35, 0);
  add(new THREE.CapsuleGeometry(0.11, 0.62, 4, 8), pal.main, 0.6, 0.52, 1.35, 0.05, 1, 1, 1);
  add(new THREE.CapsuleGeometry(0.11, 0.62, 4, 8), pal.main, 0.6, -0.52, 1.35, 0.05);
  add(new THREE.SphereGeometry(0.2, 16, 16), pal.accent, 1.1, 0.62, 0.98, 0.12);
  add(new THREE.SphereGeometry(0.2, 16, 16), pal.accent, 1.1, -0.62, 0.98, 0.12);
  add(new THREE.CapsuleGeometry(0.14, 0.7, 4, 8), pal.main, 0.55, 0.2, 0.5, 0);
  add(new THREE.CapsuleGeometry(0.14, 0.7, 4, 8), pal.main, 0.55, -0.2, 0.5, 0);
  add(new THREE.BoxGeometry(0.6, 0.12, 0.4), pal.accent, 0.9, 0, 1.75, 0.02);

  var ring = new THREE.Mesh(new THREE.TorusGeometry(0.75, 0.02, 8, 48), new THREE.MeshBasicMaterial({ color: pal.glow, transparent: true, opacity: 0.9 }));
  ring.rotation.x = Math.PI / 2; ring.position.y = 0.12; group.add(ring);

  var grid = new THREE.GridHelper(8, 16, pal.glow, 0x14304a);
  grid.material.transparent = true; grid.material.opacity = 0.28; grid.position.y = -0.1; scene.add(grid);

  var t = 0, energy = Math.max(0.4, Math.min(1.6, data.readiness / 70));
  function loop() {
    requestAnimationFrame(loop);
    t += 0.016;
    group.rotation.y = Math.sin(t * 0.5) * 0.5;
    group.position.y = Math.sin(t * 1.6) * 0.03;
    ring.rotation.z += 0.012;
    ring.scale.setScalar(1 + Math.sin(t * 2) * 0.03 * energy);
    var pulse = 0.7 + Math.sin(t * 3) * 0.28 * energy;
    for (var i = 0; i < parts.length; i++) {
      parts[i].material.emissiveIntensity = pulse;
      parts[i].material.emissive.copy(new THREE.Color(i % 3 === 0 ? pal.accent : pal.main));
    }
    renderer.render(scene, camera);
  }
  loop();

  window.addEventListener("resize", function () {
    var nw = stage.clientWidth || w;
    renderer.setSize(nw, h);
    camera.aspect = nw / h; camera.updateProjectionMatrix();
  });

  /* if WebGL fails, fall back to CSS */
  try {
    if (!renderer.getContext()) { stage.innerHTML = ""; cssFallback(); }
  } catch (e) {}
})();

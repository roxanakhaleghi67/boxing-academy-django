/* Digital twin engine — a live human body, built for the Khaleghi Boxing Club.
 *
 * The body is a real rigged human mesh with an idle animation, so the
 * silhouette is true human anatomy. When a profile has no measurements the twin
 * stays on a default athletic human; when height, weight and build are known the
 * body is scaled to the athlete.
 *
 * Layers: the rig's joint nodes glow like the reference hologram, and coloured
 * pulsing markers can be pinned to bones to flag injuries (green/amber/red).
 *
 * The mesh ships gzip+base64 (openbot.site cannot serve .glb) and is decoded
 * with DecompressionStream; if that is missing or the mesh fails we fall back to
 * a procedural signed-distance body, and then to a CSS silhouette.
 */
(function () {
  "use strict";

  var stage = document.getElementById("twinStage");
  if (!stage) return;
  document.body.setAttribute("data-twin", "loading");

  var data = {
    readiness: 60, fatigue: 40, recovery: 55, load: 50,
    power: 60, speed: 60, endurance: 60, technique: 60,
    resting_hr: 62, sleep_h: 7.5, hrv: 68,
    level: "ok", height_cm: 178, weight_kg: 76,
    stance: "orthodox", branch: "general", face_photo: "",
    is_default: false, injuries: [], body_factors: null, body: null,
    has_data: false, anny_url: "", anny_joints_url: ""
  };
  var raw = document.getElementById("twinData");
  if (raw) { try { data = Object.assign(data, JSON.parse(raw.textContent)); } catch (e) {} }

  var LEVEL = { ok: { rim: 0x39e6ff }, warning: { rim: 0xffb020 }, critical: { rim: 0xff3b52 } };
  var lv = LEVEL[data.level] || LEVEL.ok;
  var num = function (x, d) { var n = parseFloat(x); return isNaN(n) ? d : n; };
  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }

  function cssFallback() {
    stage.classList.add("twin-stage--fallback", "is-" + data.level);
    stage.innerHTML =
      '<div class="neon-body"><span class="neon-ring"></span><span class="neon-head"></span>' +
      '<span class="neon-torso"></span><span class="neon-arm l"></span><span class="neon-arm r"></span>' +
      '<span class="neon-leg l"></span><span class="neon-leg r"></span></div>';
  }
  if (typeof THREE === "undefined") { cssFallback(); return; }

  /* ---------- proportions from the profile ---------- */
  var H = clamp(num(data.height_cm, 178) / 100, 1.45, 2.10);   // metres
  var W = clamp(num(data.weight_kg, 76), 40, 140);
  var build = clamp(Math.sqrt((W / (H * H)) / 22), 0.86, 1.18); // 1.0 = ideal
  var southpaw = data.stance === "southpaw";
  var v = function (f) { return H * f; };

  /* ---------- renderer, scene, camera ---------- */
  var width = stage.clientWidth || 560, height = stage.clientHeight || 480;
  var renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(width, height);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  if (THREE.sRGBEncoding) renderer.outputEncoding = THREE.sRGBEncoding;
  stage.appendChild(renderer.domElement);

  var scene = new THREE.Scene();
  var camera = new THREE.PerspectiveCamera(32, width / height, 0.02, 60);
  var CAM_Y = v(0.56), CAM_Z = H * 2.02;
  camera.position.set(0, CAM_Y, CAM_Z);
  camera.lookAt(0, v(0.50), 0);

  scene.add(new THREE.HemisphereLight(0x9fc8ff, 0x081026, 0.9));
  var key = new THREE.DirectionalLight(0xffffff, 1.4);
  key.position.set(H * 1.7, H * 2.5, H * 2.0);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.camera.near = 0.5;
  key.shadow.camera.far = H * 9;
  key.shadow.camera.left = -H; key.shadow.camera.right = H;
  key.shadow.camera.top = H * 2.2; key.shadow.camera.bottom = -H;
  key.shadow.bias = -0.0015;
  scene.add(key);
  var fill = new THREE.DirectionalLight(0xc9dcff, 0.6);
  fill.position.set(-H * 2.2, H * 1.3, H * 0.7);
  scene.add(fill);
  var rim = new THREE.PointLight(lv.rim, 2.2, H * 7);
  rim.position.set(-H * 0.8, v(0.9), -H * 1.2);
  scene.add(rim);

  /* ---------- materials ---------- */
  var holoU = {
    uTime: { value: 0 },
    uColor: { value: new THREE.Color(0x35c4ff) },
    uTint: { value: new THREE.Color(0x8b5cf6) }
  };

  /* Hologram surface: a glowing fresnel rim plus the horizontal scan lines and
     vertical net lines of the reference, driven from world position so the net
     stays put while the body breathes. */
  /* The skin layer is a hollow net shell: only the grid lines and the rim
     glow emit light, the surface between them is empty, so you see straight
     through the body to the bones inside. This is the default layer. */
  function makeHoloMat() {
    var m = new THREE.MeshStandardMaterial({
      color: 0x000000, emissive: 0x000000, emissiveIntensity: 0.0,
      roughness: 1.0, metalness: 0.0, transparent: true,
      blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide
    });
    m.onBeforeCompile = function (shader) {
      shader.uniforms.uTime = holoU.uTime;
      shader.uniforms.uColor = holoU.uColor;
      shader.uniforms.uTint = holoU.uTint;
      shader.vertexShader = "varying vec3 vWpos;\n" + shader.vertexShader.replace(
        "#include <skinning_vertex>",
        "#include <skinning_vertex>\n  vWpos = (modelMatrix * vec4(transformed, 1.0)).xyz;"
      );
      shader.fragmentShader =
        "varying vec3 vWpos;\nuniform float uTime;\nuniform vec3 uColor;\nuniform vec3 uTint;\n" +
        shader.fragmentShader.replace(
          "#include <dithering_fragment>",
          "#include <dithering_fragment>\n" +
          "  float fres = pow(1.0 - abs(dot(normalize(vNormal), normalize(vViewPosition))), 2.4);\n" +
          "  float hline = abs(fract(vWpos.y * 46.0 - uTime * 0.22) - 0.5) * 2.0;\n" +
          "  float ang = atan(vWpos.z, vWpos.x);\n" +
          "  float vline = abs(fract(ang * 20.0 + uTime * 0.10) - 0.5) * 2.0;\n" +
          "  float net = pow(1.0 - min(hline, vline), 16.0);\n" +
          "  float scan = 0.5 + 0.5 * sin(vWpos.y * 52.0 - uTime * 3.0);\n" +
          "  vec3 col = uColor * net * 1.65 + mix(uColor, uTint, fres * 0.4) * fres * 0.55 + uColor * scan * 0.035;\n" +
          "  gl_FragColor = vec4(col, 1.0);"
        );
    };
    return m;
  }

  var MAT = {
    holo: makeHoloMat(),
    joint: new THREE.MeshBasicMaterial({ color: 0x9ff0ff, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false }),
    skin: new THREE.MeshStandardMaterial({ color: 0xd9a179, roughness: 0.62, metalness: 0.0 }),
    ground: new THREE.MeshStandardMaterial({ color: 0x070d1c, roughness: 1.0 })
  };
  var INJ = {
    1: new THREE.MeshBasicMaterial({ color: 0x4ade80, transparent: true, opacity: 0.9, depthWrite: false }),
    2: new THREE.MeshBasicMaterial({ color: 0xfbbf24, transparent: true, opacity: 0.95, depthWrite: false }),
    3: new THREE.MeshBasicMaterial({ color: 0xff3355, transparent: true, opacity: 0.98, depthWrite: false })
  };

  /* ---------- the figure group ---------- */
  var figure = new THREE.Group();
  figure.rotation.y = (southpaw ? -1 : 1) * 0.06;
  scene.add(figure);

  var surfaceMeshes = [], jointMeshes = [];
  var mixer = null, hasHuman = false;
  var injuryGroup = new THREE.Group();
  figure.add(injuryGroup);

  var mode = "holo";   // "holo" = hollow net skin (default), "real" = solid skin
  var bonesOn = true;  // the optional glass skeleton layer
  function applyMaterialSet(m) {
    mode = m === "real" ? "real" : "holo";
    var holo = mode === "holo";
    surfaceMeshes.forEach(function (mesh) { mesh.material = holo ? MAT.holo : MAT.skin; mesh.castShadow = !holo; });
    jointMeshes.forEach(function (mesh) { mesh.visible = bonesOn; });
    var btn = document.getElementById("twinModeBtn");
    if (btn) btn.textContent = holo ? "پوست واقعی" : "پوست شبکه‌ای";
  }
  function setBones(on) {
    bonesOn = !!on;
    jointMeshes.forEach(function (mesh) { mesh.visible = bonesOn; });
    if (typeof setLayer === "function") setLayer("bones", bonesOn);
    var b = document.getElementById("twinBoneBtn");
    if (b) b.classList.toggle("is-on", bonesOn);
  }

  /* ---------- injuries pinned to bones ---------- */
  var injuryMarks = [];
  /* Mixamo-style injury names (what the server sends) -> Anny joint labels */
  var BONE_ALIASES = {
    rightshoulder: "upperarm01.R", leftshoulder: "upperarm01.L",
    rightarm: "upperarm01.R", leftarm: "upperarm01.L",
    rightforearm: "lowerarm01.R", leftforearm: "lowerarm01.L",
    rightelbow: "lowerarm01.R", leftelbow: "lowerarm01.L",
    righthand: "wrist.R", lefthand: "wrist.L",
    rightupleg: "upperleg01.R", leftupleg: "upperleg01.L",
    rightleg: "lowerleg01.R", leftleg: "lowerleg01.L",
    rightknee: "lowerleg01.R", leftknee: "lowerleg01.L",
    rightankle: "foot.R", leftankle: "foot.L",
    rightfoot: "foot.R", leftfoot: "foot.L",
    hips: "root", spine: "spine03", spine1: "spine02", spine2: "spine01",
    chest: "spine01", neck: "neck01", head: "head"
  };
  function findBone(name) {
    var want = String(name).toLowerCase();
    var alias = (BONE_ALIASES[want.replace(/[^a-z0-9]/g, "")] || "").toLowerCase();
    var exact = null, loose = null;
    figure.traverse(function (o) {
      if (o.isMesh) return;
      var n = (o.name || "").toLowerCase();
      if (!n) return;
      if (alias && n === alias) exact = o;
      else if (!loose && n.indexOf(want) >= 0) loose = o;
    });
    return exact || loose;
  }
  function setInjuries(list) {
    while (injuryGroup.children.length) injuryGroup.remove(injuryGroup.children[0]);
    injuryMarks = [];
    (list || []).forEach(function (inj) {
      var bone = findBone(inj.bone || inj.region || "");
      if (!bone) return;
      var level = clamp(parseInt(inj.level, 10) || 1, 1, 3);
      var g = new THREE.Group();
      var core = new THREE.Mesh(new THREE.SphereGeometry(H * 0.013, 16, 12), INJ[level]);
      var ring = new THREE.Mesh(new THREE.TorusGeometry(H * 0.026, H * 0.0035, 8, 32), INJ[level]);
      ring.rotation.x = Math.PI / 2;
      g.add(core); g.add(ring);
      g.userData = { ring: ring, core: core, level: level };
      bone.add(g);
      injuryMarks.push(g);
    });
  }
  /* نقاط آسیب فقط از دادهٔ واقعی ورزشکار می‌آید؛ نمونهٔ ساختگی حذف شد. */
  function setNote(txt) {
    var el = document.getElementById("layerNote");
    if (el) el.textContent = txt || "";
  }

  /* ---------- pedestal, halo, floor, particles ---------- */
  function glowTexture(inner, outer) {
    var c = document.createElement("canvas");
    c.width = c.height = 256;
    var g = c.getContext("2d");
    var grd = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    grd.addColorStop(0, inner);
    grd.addColorStop(0.45, outer);
    grd.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = grd;
    g.fillRect(0, 0, 256, 256);
    var tex = new THREE.CanvasTexture(c);
    if (THREE.sRGBEncoding) tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  var ped = new THREE.Group();
  scene.add(ped);
  var disc = new THREE.Mesh(new THREE.CircleGeometry(H * 0.46, 64),
    new THREE.MeshBasicMaterial({ map: glowTexture("rgba(210,245,255,.95)", "rgba(46,168,255,.35)"), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  disc.rotation.x = -Math.PI / 2;
  disc.position.y = 0.001;
  ped.add(disc);

  var ringsPed = [];
  [[0.40, 0.006], [0.52, 0.004], [0.62, 0.003]].forEach(function (r, i) {
    var ring = new THREE.Mesh(new THREE.TorusGeometry(H * r[0], r[1], 8, 96),
      new THREE.MeshBasicMaterial({ color: i === 0 ? 0xd6f6ff : lv.rim, transparent: true, opacity: i === 0 ? 0.85 : 0.55, blending: THREE.AdditiveBlending, depthWrite: false }));
    ring.rotation.x = Math.PI / 2;
    ring.position.y = 0.002;
    ped.add(ring);
    ringsPed.push(ring);
  });

  var beam = new THREE.Mesh(new THREE.CylinderGeometry(H * 0.40, H * 0.46, H * 1.05, 40, 1, true),
    new THREE.MeshBasicMaterial({ map: glowTexture("rgba(120,220,255,0)", "rgba(70,180,255,.18)"), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, opacity: 0.5 }));
  beam.position.y = H * 0.52;
  ped.add(beam);

  var halo = new THREE.Group();
  halo.position.set(0, v(0.55), -H * 0.42);
  scene.add(halo);
  var haloRings = [];
  [[0.30, 0x39e6ff, 0.80, 0.0030], [0.375, 0xff4fa3, 0.50, 0.0026], [0.45, 0x2ea8ff, 0.35, 0.0022]].forEach(function (r) {
    var ring = new THREE.Mesh(new THREE.TorusGeometry(H * r[0], H * r[3], 8, 128),
      new THREE.MeshBasicMaterial({ color: r[1], transparent: true, opacity: r[2], blending: THREE.AdditiveBlending, depthWrite: false }));
    halo.add(ring);
    haloRings.push(ring);
  });
  var ticks = new THREE.Group();
  for (var ti = 0; ti < 60; ti++) {
    var ta = (ti / 60) * Math.PI * 2;
    var long = ti % 5 === 0;
    var tick = new THREE.Mesh(new THREE.BoxGeometry(H * 0.0022, H * (long ? 0.024 : 0.011), H * 0.0022),
      new THREE.MeshBasicMaterial({ color: long ? 0xff9ad0 : 0x7fe3ff, transparent: true, opacity: long ? 0.75 : 0.4, blending: THREE.AdditiveBlending, depthWrite: false }));
    tick.position.set(Math.cos(ta) * H * 0.47, Math.sin(ta) * H * 0.47, 0);
    tick.rotation.z = ta - Math.PI / 2;
    ticks.add(tick);
  }
  halo.add(ticks);
  var haloArc = new THREE.Mesh(new THREE.TorusGeometry(H * 0.52, H * 0.0016, 8, 96, Math.PI * 0.55),
    new THREE.MeshBasicMaterial({ color: 0x9be8ff, transparent: true, opacity: 0.45, blending: THREE.AdditiveBlending, depthWrite: false }));
  halo.add(haloArc);

  var gridFloor = new THREE.GridHelper(H * 7, 28, 0x2ea8ff, 0x14284d);
  gridFloor.material.transparent = true;
  gridFloor.material.opacity = 0.26;
  gridFloor.material.blending = THREE.AdditiveBlending;
  gridFloor.material.depthWrite = false;
  gridFloor.position.y = -0.002;
  scene.add(gridFloor);

  var pcount = 240, ppos = new Float32Array(pcount * 3), pspeed = new Float32Array(pcount);
  for (var pi = 0; pi < pcount; pi++) {
    var ang = Math.random() * Math.PI * 2, rad = Math.pow(Math.random(), 0.6) * H * 1.5;
    ppos[pi * 3] = Math.cos(ang) * rad;
    ppos[pi * 3 + 1] = Math.random() * H * 1.15;
    ppos[pi * 3 + 2] = Math.sin(ang) * rad;
    pspeed[pi] = 0.02 + Math.random() * 0.06;
  }
  var pgeo = new THREE.BufferGeometry();
  pgeo.setAttribute("position", new THREE.BufferAttribute(ppos, 3));
  scene.add(new THREE.Points(pgeo, new THREE.PointsMaterial({
    color: 0x8fd8ff, size: H * 0.012, transparent: true, opacity: 0.7,
    blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true
  })));

  /* ---------- load the real human, or fall back ---------- */
  function b64ToBytes(b64) {
    var bin = atob(b64), u = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    return u;
  }
  function gunzip(u) {
    var ds = new DecompressionStream("gzip");
    var s = new Blob([u]).stream().pipeThrough(ds);
    return new Response(s).arrayBuffer();
  }

  var NATIVE_H = 1.80; // the source rig's standing height, in its own units

  /* شکل بدن از ترکیب بدن می‌آید: سینه/شانه از عضله، کمر و باسن از چربی.
     فقط محورهای عرض و عمق هر استخوان بزرگ می‌شوند تا قد و طول اندام ثابت بماند. */
  function applyBodyShape(root) {
    var f = data.body_factors;
    if (!f) return;
    var bones = [];
    root.traverse(function (o) { if (o.isBone || o.type === "Bone") bones.push(o); });
    if (!bones.length) return;
    var norm = function (n) { return (n || "").toLowerCase().replace(/^mixamorig:?/, "").replace(/[^a-z]/g, ""); };
    function find(token) {
      token = token.toLowerCase();
      var loose = null;
      for (var i = 0; i < bones.length; i++) {
        var n = norm(bones[i].name);
        if (n === token) return bones[i];
        if (!loose && n.indexOf(token) >= 0) loose = bones[i];
      }
      return loose;
    }
    function setBone(token, sx, sz) {
      var b = find(token);
      if (b) b.scale.set(sx, 1, sz);
    }
    var sh = clamp(num(f.shoulder, 1), 0.85, 1.40);
    var wa = clamp(num(f.waist, 1), 0.80, 1.50);
    var hp = clamp(num(f.hip, 1), 0.85, 1.40);
    var ar = clamp(num(f.arm, 1), 0.85, 1.45);
    var lg = clamp(num(f.leg, 1), 0.85, 1.45);
    var cd = clamp(num(f.chest_depth, 1), 0.85, 1.40);
    setBone("chest", sh, cd);
    setBone("spine2", (sh + wa) / 2, (cd + wa) / 2);
    setBone("spine1", (sh + wa) / 2, wa);
    setBone("spine", wa, wa);
    setBone("hips", hp, hp * 0.95);
    ["left", "right"].forEach(function (side) {
      setBone(side + "shoulder", sh, sh);
      setBone(side + "forearm", ar * 0.9, ar * 0.9);
      setBone(side + "arm", ar, ar);
      setBone(side + "upleg", lg, lg);
      setBone(side + "leg", lg * 0.92, lg * 0.92);
    });
    root.updateWorldMatrix(true, true);
  }

  function mountHuman(root, animations) {
    hasHuman = true;
    surfaceMeshes = []; jointMeshes = [];
    root.traverse(function (o) {
      if (o.isSkinnedMesh || o.isMesh) {
        o.frustumCulled = false;
        /* the rig ships a second "joints" mesh (solid spheres); the thin
           skeleton line reads far cleaner, so hide that mesh. */
        if (/joint/i.test(o.name)) o.visible = false;
        else surfaceMeshes.push(o);
      }
    });
    var s = H / NATIVE_H;
    root.scale.set(s, s, s); // height only; body shape comes from body-composition scaling
    root.updateWorldMatrix(true, true);
    figure.add(root);
    try {
      var skel = new THREE.SkeletonHelper(root);
      skel.material.transparent = true;
      skel.material.opacity = 0.5;
      skel.material.blending = THREE.AdditiveBlending;
      skel.material.depthWrite = false;
      if (skel.material.color) skel.material.color.set(0x7fe3ff);
      figure.add(skel);
      jointMeshes = [skel];
    } catch (e) {}
    applyMaterialSet(mode);
    applyBodyShape(root);
    if (animations && animations.length) {
      mixer = new THREE.AnimationMixer(root);
      animations.forEach(function (a) { mixer.clipAction(a).play(); });
    }
    document.body.setAttribute("data-twin", "human");
    if (data.injuries && data.injuries.length) setInjuries(data.injuries);
  }

  /* ---------- research-grade body from NAVER Anny (served by the server) ---------- */
  function clearFigure() {
    for (var i = figure.children.length - 1; i >= 0; i--) {
      if (figure.children[i] !== injuryGroup) figure.remove(figure.children[i]);
    }
    surfaceMeshes = []; jointMeshes = []; mixer = null; hasHuman = false;
    layerGroups = {}; jointNodes = []; jointList = []; jointIndex = {};
    skinGrid = null; gridStamp = 0;
    heartMesh = null; lungMeshes = []; brainMesh = null;
    vesselMeshes = []; flowDots = []; flowCurves = []; flowMats = [];
    while (injuryGroup.children.length) injuryGroup.remove(injuryGroup.children[0]);
  }

  function mountAnny(gltf, meta) {
    var root = gltf.scene || (gltf.scenes && gltf.scenes[0]);
    var meshes = [];
    root.traverse(function (o) { if (o.isMesh) { o.frustumCulled = false; meshes.push(o); } });
    if (!meshes.length) { loadHuman(); return; }
    clearFigure();
    hasHuman = true;
    meshes.forEach(function (m) {
      if (m.geometry && !m.geometry.getAttribute("normal")) m.geometry.computeVertexNormals();
    });
    root.updateMatrixWorld(true);
    var box = new THREE.Box3().setFromObject(root);
    var mh = box.max.y - box.min.y;
    var k = (mh > 0.5 && Math.abs(mh - H) > 0.005) ? H / mh : 1;
    var ox = -((box.min.x + box.max.x) / 2) * k;
    var oy = -box.min.y * k;
    var oz = -((box.min.z + box.max.z) / 2) * k;
    root.scale.multiplyScalar(k);
    root.position.set(ox, oy, oz);
    figure.add(root);
    surfaceMeshes = meshes;

    // joints: invisible nodes for injury markers + a thin skeleton line layer
    var js = (meta && meta.joints) || [];
    if (js.length) {
      var nodes = js.map(function (j) {
        var o = new THREE.Object3D();
        o.name = j.n;
        o.position.set(j.x * k + ox, j.y * k + oy, j.z * k + oz);
        return o;
      });
      var pts = [];
      js.forEach(function (j, i) {
        if (j.p >= 0 && j.p < nodes.length) pts.push(nodes[i].position, nodes[j.p].position);
      });
      if (pts.length) {
        var lgeo = new THREE.BufferGeometry().setFromPoints(pts);
        var lmat = new THREE.LineBasicMaterial({ color: 0x7fe3ff, transparent: true, opacity: 0.34,
          blending: THREE.AdditiveBlending, depthWrite: false });
        var lines = new THREE.LineSegments(lgeo, lmat);
        lines.name = "anny_skeleton";
        figure.add(lines);
        jointMeshes.push(lines);
      }
      nodes.forEach(function (o) { figure.add(o); });
      buildLayers(js, nodes);
    }
    applyMaterialSet(mode);
    setBones(bonesOn);
    document.body.setAttribute("data-twin", "anny");
    if (data.injuries && data.injuries.length) setInjuries(data.injuries);
  }

  function fetchRetry(url, tries) {
    return fetch(url, { credentials: "same-origin" }).then(function (r) {
      if (!r.ok) throw new Error("mesh " + r.status);
      return r;
    }).catch(function (e) {
      if (tries <= 1) throw e;
      return new Promise(function (res) { setTimeout(res, 900); })
        .then(function () { return fetchRetry(url, tries - 1); });
    });
  }

  var meshRetries = 0;
  function fetchAnny() {
    return fetchRetry(data.anny_url, 3)
      .then(function (r) { return r.arrayBuffer(); })
      .then(function (ab) {
        var metaP = data.anny_joints_url
          ? fetch(data.anny_joints_url, { credentials: "same-origin" })
              .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
          : Promise.resolve(null);
        return Promise.all([
          new Promise(function (res, rej) { new THREE.GLTFLoader().parse(ab, "", res, rej); }),
          metaP
        ]);
      });
  }

  /* اگر ساخت شکل در سرور چند ثانیه طول بکشد، مدل ساده می‌ماند ولی در پس‌زمینه
     دوباره تلاش می‌کنیم تا شکل پژوهشی خودش جایگزین شود (بدون تازه‌کردن صفحه). */
  function retryMeshLater() {
    if (meshRetries >= 4) return;
    meshRetries++;
    var wait = 12000 * meshRetries;
    setTimeout(function () {
      fetchAnny()
        .then(function (pair) { clearMeshNote(); mountAnny(pair[0], pair[1]); })
        .catch(function () { retryMeshLater(); });
    }, wait);
  }

  /* پیام کوتاه روی صحنهٔ دوقلو (مثلاً وقتی مش پژوهشی چند ثانیه‌ای ساخته می‌شود).
     این دو تابع قبلاً تعریف نشده بودند و یک خطای بی‌صدا در مرورگر می‌ساختند. */
  function setMeshNote(text) {
    if (!text) { clearMeshNote(); return; }
    var n = document.getElementById("meshNoteBox");
    if (!n) {
      n = document.createElement("div");
      n.id = "meshNoteBox";
      n.className = "mesh-note";
      stage.appendChild(n);
    }
    n.textContent = text;
  }

  function clearMeshNote() {
    var n = document.getElementById("meshNoteBox");
    if (n && n.parentNode) n.parentNode.removeChild(n);
  }

  function loadAnnyOrHuman() {
    if (!data.anny_url || typeof fetch !== "function" || typeof THREE.GLTFLoader !== "function") { loadHuman(); return; }
    fetchAnny()
      .then(function (pair) { clearMeshNote(); mountAnny(pair[0], pair[1]); })
      .catch(function (e) {
        try { console.warn("anny mesh failed:", (e && e.message) || e); } catch (x) {}
        setMeshNote("شکل پژوهشی چند ثانیه‌ای ساخته می‌شود؛ تا آن موقع مدل ساده نمایش داده می‌شود و خودکار عوض می‌شود.");
        loadHuman();
        retryMeshLater();
      });
  }

  function loadHuman() {
    if (!window.__HUMAN_GLB_GZ__ || typeof THREE.GLTFLoader !== "function") { buildProcedural(); return; }
    if (typeof DecompressionStream !== "function") { buildProcedural(); return; }
    gunzip(b64ToBytes(window.__HUMAN_GLB_GZ__)).then(function (ab) {
      new THREE.GLTFLoader().parse(ab, "", function (gltf) {
        mountHuman(gltf.scene, gltf.animations);
      }, function () { buildProcedural(); });
    }).catch(function () { buildProcedural(); });
  }

  /* ---------- procedural body: the fallback when the mesh cannot load ---------- */
  function buildProcedural() {
    if (hasHuman) return;
    document.body.setAttribute("data-twin", "procedural");
    function sdRoundCone(px, py, pz, a, b, r1, r2) {
      var bax = b[0] - a[0], bay = b[1] - a[1], baz = b[2] - a[2];
      var l2 = bax * bax + bay * bay + baz * baz, rr = r1 - r2, a2 = l2 - rr * rr, il2 = 1 / l2;
      var pax = px - a[0], pay = py - a[1], paz = pz - a[2];
      var y = pax * bax + pay * bay + paz * baz, z = y - l2;
      var qx = pax * l2 - bax * y, qy = pay * l2 - bay * y, qz = paz * l2 - baz * y;
      var x2 = qx * qx + qy * qy + qz * qz, y2 = y * y * l2, z2 = z * z * l2;
      var k = (rr < 0 ? -1 : 1) * rr * rr * x2;
      var sg = function (t) { return t < 0 ? -1 : 1; };
      if (sg(z) * a2 * z2 > k) return Math.sqrt(x2 + z2) * il2 - r2;
      if (sg(y) * a2 * y2 < k) return Math.sqrt(x2 + y2) * il2 - r1;
      return (Math.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1;
    }
    function sdEll(px, py, pz, c, r) {
      var dx = (px - c[0]) / r[0], dy = (py - c[1]) / r[1], dz = (pz - c[2]) / r[2];
      var k0 = Math.sqrt(dx * dx + dy * dy + dz * dz);
      var ex = dx / r[0], ey = dy / r[1], ez = dz / r[2];
      var k1 = Math.sqrt(ex * ex + ey * ey + ez * ez);
      return k1 < 1e-6 ? -Math.min(r[0], r[1], r[2]) : (k0 - 1) / k1;
    }
    function smin(a, b, k) { var h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * 0.25; }
    var J = {
      pelvis: [0, v(0.545), 0], waist: [0, v(0.642), 0.006], chest: [0, v(0.775), 0.004],
      shoulderL: [H * 0.108, v(0.812), 0], shoulderR: [-H * 0.108, v(0.812), 0],
      elbowL: [H * 0.120, v(0.630), -0.012], elbowR: [-H * 0.120, v(0.630), -0.012],
      wristL: [H * 0.116, v(0.478), 0.024], wristR: [-H * 0.116, v(0.478), 0.024],
      hipL: [H * 0.050, v(0.520), 0], hipR: [-H * 0.050, v(0.520), 0],
      kneeL: [H * 0.046, v(0.285), 0.010], kneeR: [-H * 0.046, v(0.285), -0.008],
      ankL: [H * 0.042, v(0.045), 0.006], ankR: [-H * 0.042, v(0.045), -0.006]
    };
    var K = H * 0.011;
    function sdf(px, py, pz) {
      var d = sdRoundCone(px, py, pz, J.pelvis, J.waist, H * 0.074 * build, H * 0.066 * build);
      d = smin(d, sdRoundCone(px, py, pz, J.waist, J.chest, H * 0.066 * build, H * 0.082 * build), K * 1.3);
      d = smin(d, sdEll(px, py, pz, [0, v(0.768), 0.004], [H * 0.084 * build, H * 0.058, H * 0.056]), K * 1.2);
      d = smin(d, sdEll(px, py, pz, [0, v(0.545), 0], [H * 0.082 * build, H * 0.050, H * 0.060]), K * 1.2);
      d = smin(d, sdRoundCone(px, py, pz, J.shoulderL, J.elbowL, H * 0.026 * build, H * 0.018 * build), K * 0.7);
      d = smin(d, sdRoundCone(px, py, pz, J.shoulderR, J.elbowR, H * 0.026 * build, H * 0.018 * build), K * 0.7);
      d = smin(d, sdRoundCone(px, py, pz, J.elbowL, J.wristL, H * 0.019 * build, H * 0.013 * build), K * 0.7);
      d = smin(d, sdRoundCone(px, py, pz, J.elbowR, J.wristR, H * 0.019 * build, H * 0.013 * build), K * 0.7);
      d = smin(d, sdRoundCone(px, py, pz, J.hipL, J.kneeL, H * 0.042 * build, H * 0.024 * build), K * 0.8);
      d = smin(d, sdRoundCone(px, py, pz, J.hipR, J.kneeR, H * 0.042 * build, H * 0.024 * build), K * 0.8);
      d = smin(d, sdRoundCone(px, py, pz, J.kneeL, J.ankL, H * 0.027 * build, H * 0.014 * build), K * 0.7);
      d = smin(d, sdRoundCone(px, py, pz, J.kneeR, J.ankR, H * 0.027 * build, H * 0.014 * build), K * 0.7);
      d = smin(d, sdEll(px, py, pz, [J.ankL[0], v(0.024), J.ankL[2] + H * 0.048], [H * 0.023, H * 0.022, H * 0.070]), K * 0.55);
      d = smin(d, sdEll(px, py, pz, [J.ankR[0], v(0.024), J.ankR[2] + H * 0.048], [H * 0.023, H * 0.022, H * 0.070]), K * 0.55);
      d = smin(d, sdRoundCone(px, py, pz, [0, v(0.782), 0.004], [0, v(0.856), 0.010], H * 0.030 * build, H * 0.026 * build), K * 0.9);
      d = smin(d, sdEll(px, py, pz, [0, v(0.934), 0.006], [H * 0.039, H * 0.062, H * 0.049]), K * 1.2);
      d = smin(d, sdEll(px, py, pz, [0, v(0.902), 0.024], [H * 0.033, H * 0.035, H * 0.036]), K * 1.4);
      return d;
    }
    var CORNER = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0], [0, 0, 1], [1, 0, 1], [0, 1, 1], [1, 1, 1]];
    var EDGES = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];
    function surfaceNets(fn, min, max, res) {
      var nx = res[0], ny = res[1], nz = res[2];
      var dx = (max[0] - min[0]) / (nx - 1), dy = (max[1] - min[1]) / (ny - 1), dz = (max[2] - min[2]) / (nz - 1);
      var field = new Float32Array(nx * ny * nz), i, j, k, p = 0;
      for (k = 0; k < nz; k++) for (j = 0; j < ny; j++) for (i = 0; i < nx; i++) field[p++] = fn(min[0] + i * dx, min[1] + j * dy, min[2] + k * dz);
      var cx = nx - 1, cy = ny - 1, cz = nz - 1, cellIdx = new Int32Array(cx * cy * cz), pos = [];
      for (i = 0; i < cellIdx.length; i++) cellIdx[i] = -1;
      var at = function (i, j, k) { return field[i + nx * (j + ny * k)]; };
      for (k = 0; k < cz; k++) for (j = 0; j < cy; j++) for (i = 0; i < cx; i++) {
        var sx = 0, sy = 0, sz = 0, n = 0;
        for (var e = 0; e < 12; e++) {
          var c0 = CORNER[EDGES[e][0]], c1 = CORNER[EDGES[e][1]];
          var aa = at(i + c0[0], j + c0[1], k + c0[2]), bb = at(i + c1[0], j + c1[1], k + c1[2]);
          if ((aa < 0) === (bb < 0)) continue;
          var t = aa / (aa - bb);
          sx += c0[0] + (c1[0] - c0[0]) * t; sy += c0[1] + (c1[1] - c0[1]) * t; sz += c0[2] + (c1[2] - c0[2]) * t; n++;
        }
        if (!n) continue;
        cellIdx[i + cx * (j + cy * k)] = pos.length / 3;
        pos.push(min[0] + (i + sx / n) * dx, min[1] + (j + sy / n) * dy, min[2] + (k + sz / n) * dz);
      }
      var ci = function (i, j, k) { return cellIdx[i + cx * (j + cy * k)]; }, tris = [];
      function quad(q, flip) {
        if (q[0] < 0 || q[1] < 0 || q[2] < 0 || q[3] < 0) return;
        if (flip) tris.push(q[0], q[2], q[1], q[0], q[3], q[2]); else tris.push(q[0], q[1], q[2], q[0], q[2], q[3]);
      }
      for (k = 1; k < cz; k++) for (j = 1; j < cy; j++) for (i = 0; i < cx; i++) {
        var a1 = at(i, j, k), b1 = at(i + 1, j, k); if ((a1 < 0) === (b1 < 0)) continue;
        quad([ci(i, j - 1, k - 1), ci(i, j, k - 1), ci(i, j, k), ci(i, j - 1, k)], a1 < 0);
      }
      for (k = 1; k < cz; k++) for (i = 1; i < cx; i++) for (j = 0; j < cy; j++) {
        var a2 = at(i, j, k), b2 = at(i, j + 1, k); if ((a2 < 0) === (b2 < 0)) continue;
        quad([ci(i - 1, j, k - 1), ci(i, j, k - 1), ci(i, j, k), ci(i - 1, j, k)], a2 >= 0);
      }
      for (j = 1; j < cy; j++) for (i = 1; i < cx; i++) for (k = 0; k < cz; k++) {
        var a3 = at(i, j, k), b3 = at(i, j, k + 1); if ((a3 < 0) === (b3 < 0)) continue;
        quad([ci(i - 1, j - 1, k), ci(i, j - 1, k), ci(i, j, k), ci(i - 1, j, k)], a3 < 0);
      }
      var h = Math.min(dx, dy, dz) * 0.6, nrm = new Float32Array(pos.length);
      for (var q = 0; q < pos.length; q += 3) {
        var x = pos[q], y = pos[q + 1], z = pos[q + 2];
        var gx = fn(x + h, y, z) - fn(x - h, y, z), gy = fn(x, y + h, z) - fn(x, y - h, z), gz = fn(x, y, z + h) - fn(x, y, z - h);
        var l = Math.sqrt(gx * gx + gy * gy + gz * gz) || 1;
        nrm[q] = gx / l; nrm[q + 1] = gy / l; nrm[q + 2] = gz / l;
      }
      return { position: pos, normal: nrm, index: tris };
    }
    var padY = H * 0.09, resY = 78, voxel = (H + padY * 2) / resY;
    var surf = surfaceNets(sdf, [-0.55, -padY, -0.42], [0.55, H + padY, 0.42],
      [Math.max(12, Math.round(1.10 / voxel)), resY + 2, Math.max(12, Math.round(0.84 / voxel))]);
    var geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(surf.position, 3));
    geo.setAttribute("normal", new THREE.Float32BufferAttribute(surf.normal, 3));
    geo.setIndex(surf.index);
    var mesh = new THREE.Mesh(geo, MAT.holo);
    figure.add(mesh);
    surfaceMeshes = [mesh];
    applyMaterialSet(mode);
  }

  /* ---------- mode switch ---------- */
  var btnEl = document.getElementById("twinModeBtn");
  if (btnEl) btnEl.addEventListener("click", function () {
    applyMaterialSet(mode === "holo" ? "real" : "holo");
  });
  var boneBtn = document.getElementById("twinBoneBtn");
  if (boneBtn) boneBtn.addEventListener("click", function () { setBones(!bonesOn); });
  var injBtn = document.getElementById("twinInjuryBtn");
  if (injBtn) injBtn.addEventListener("click", function () {
    injBtn.classList.toggle("is-on");
    var on = injBtn.classList.contains("is-on");
    var list = data.injuries || [];
    setInjuries(on ? list : []);
    if (on && !list.length) {
      setNote("نقطه‌ای از دادهٔ تو ثبت نشده؛ در کارت «نقاط آسیب» ناحیه‌های درد را ثبت کن تا روی استخوان نشان داده شود.");
    } else if (on) {
      setNote(list.length + " نقطه روی لایهٔ استخوان، بر پایهٔ دادهٔ خودت.");
    } else {
      setNote("");
    }
  });
  var anatBtn = document.getElementById("twinAnatomyBtn");
  if (anatBtn) anatBtn.addEventListener("click", function () { setAnatomy(!anatOn); });

  /* ---------- HUD charts ---------- */
  var charts = [];
  Array.prototype.forEach.call(document.querySelectorAll(".hud-chart"), function (cv) {
    charts.push({ cv: cv, kind: cv.getAttribute("data-chart"), ctx: null, w: 0, h: 0, hgt: parseInt(cv.getAttribute("height"), 10) || 80 });
  });
  function sizeCharts() {
    charts.forEach(function (c) {
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      var w = c.cv.clientWidth || (c.cv.parentNode && c.cv.parentNode.clientWidth) || 240;
      c.dpr = dpr; c.w = w; c.h = c.hgt;
      c.cv.width = Math.max(1, Math.round(w * dpr)); c.cv.height = Math.max(1, Math.round(c.h * dpr));
      c.cv.style.height = c.h + "px";
      c.ctx = c.cv.getContext("2d");
      c.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    });
  }
  sizeCharts();

  var CY = "#39e6ff", BL = "#2ea8ff", VI = "#8b5cf6", PK = "#ff5470", GR = "#3ecf8e";
  function frame(g, w, h) {
    g.clearRect(0, 0, w, h);
    g.strokeStyle = "rgba(120,180,255,.14)"; g.lineWidth = 1;
    for (var i = 1; i < 4; i++) { var y = (h / 4) * i + 0.5; g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); }
  }
  function label(g, x, y, text, color, size, align) {
    g.fillStyle = color || "rgba(190,220,255,.85)";
    g.font = (size || 11) + "px Vazirmatn, Tahoma, sans-serif";
    g.textAlign = align || "center"; g.textBaseline = "middle"; g.fillText(text, x, y);
  }
  var trend = [];
  (function () {
    var seed = Math.round(num(data.readiness, 60));
    for (var i = 0; i < 14; i++) trend.push(clamp(seed + Math.sin(i * 1.7) * 6 + Math.cos(i * 0.6) * 4 - (13 - i) * 0.8, 12, 100));
  })();
  /* نمونه‌های واقعی ضربان که از بلوتوث/سنسور می‌رسند (پنجرهٔ آخر). */
  var liveSamples = [];
  /* بلوتوث در یک بلوک جدا (IIFE دوم) است و به این متغیرها دسترسی ندارد،
     پس یک پل می‌سازیم: هر ضربان واقعی هم نمودار و هم لایه‌های بدن را زنده می‌کند. */
  window.__twinLiveSample = function (hr, hrv) {
    var n = parseFloat(hr);
    if (!isNaN(n) && n > 0) {
      liveSamples.push(n);
      if (liveSamples.length > 60) liveSamples.shift();
      liveHr = n;
      liveAt = Date.now();
    }
    var hv = parseFloat(hrv);
    if (!isNaN(hv) && hv > 0) liveHrv = hv;
    layerReadout();
  };
  function drawLiveTrace(g, w, h, color) {
    g.clearRect(0, 0, w, h);
    if (liveSamples.length < 2) {
      g.strokeStyle = "rgba(140,180,220,.3)"; g.lineWidth = 1;
      g.beginPath(); g.moveTo(2, h * 0.62); g.lineTo(w - 2, h * 0.62); g.stroke();
      label(g, w / 2, h * 0.62 - 12, "بدون سیگنال واقعی", "rgba(170,205,240,.9)", 11);
      label(g, w / 2, h * 0.62 + 18, "با ضربان‌ساز بلوتوث وصل شو", "rgba(140,175,215,.75)", 10);
      return;
    }
    var mn = Math.min.apply(null, liveSamples), mx = Math.max.apply(null, liveSamples);
    var span = Math.max(6, mx - mn), pad = 6;
    g.beginPath();
    liveSamples.forEach(function (v, i) {
      var x = pad + (w - pad * 2) * i / (liveSamples.length - 1);
      var y = h - pad - (h - pad * 2) * (v - mn) / span;
      if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
    });
    g.strokeStyle = color; g.lineWidth = 1.6; g.shadowColor = color; g.shadowBlur = 8; g.stroke(); g.shadowBlur = 0;
    label(g, w - pad, 12, liveSamples[liveSamples.length - 1] + " bpm", "rgba(220,240,255,.95)", 11, "right");
  }
  function drawEcg(g, w, h) {
    frame(g, w, h);
    drawLiveTrace(g, w, h, CY);
  }
  function drawBars(g, w, h) {
    frame(g, w, h);
    var items = [["قدرت", data.power, BL], ["سرعت", data.speed, CY], ["استقامت", data.endurance, VI], ["تکنیک", data.technique, GR]];
    var pad = 6, bw = (w - pad * 5) / 4, base = h - 14;
    items.forEach(function (it, i) {
      var val = clamp(num(it[1], 50), 0, 100), bh = (base - 8) * val / 100, x = pad + i * (bw + pad);
      var grd = g.createLinearGradient(0, base - bh, 0, base);
      grd.addColorStop(0, it[2]); grd.addColorStop(1, "rgba(46,168,255,.15)");
      g.fillStyle = grd; g.fillRect(x, base - bh, bw, bh);
      g.fillStyle = "rgba(200,230,255,.9)"; g.fillRect(x, base - bh, bw, 2);
      label(g, x + bw / 2, base - bh - 8, String(Math.round(val)), "rgba(215,240,255,.95)", 10);
      label(g, x + bw / 2, h - 6, it[0], "rgba(160,200,240,.85)", 10);
    });
  }
  function drawTrend(g, w, h) {
    frame(g, w, h);
    var pad = 4, n = trend.length, step = (w - pad * 2) / (n - 1);
    g.beginPath(); g.moveTo(pad, h - pad);
    trend.forEach(function (val, i) { g.lineTo(pad + i * step, h - pad - (h - pad * 3) * val / 100); });
    g.lineTo(w - pad, h - pad); g.closePath();
    var grd = g.createLinearGradient(0, 0, 0, h);
    grd.addColorStop(0, "rgba(57,230,255,.45)"); grd.addColorStop(1, "rgba(57,230,255,0)");
    g.fillStyle = grd; g.fill();
    g.beginPath();
    trend.forEach(function (val, i) { var x = pad + i * step, y = h - pad - (h - pad * 3) * val / 100; if (i === 0) g.moveTo(x, y); else g.lineTo(x, y); });
    g.strokeStyle = CY; g.lineWidth = 1.8; g.shadowColor = CY; g.shadowBlur = 8; g.stroke(); g.shadowBlur = 0;
    g.beginPath(); g.arc(w - pad, h - pad - (h - pad * 3) * trend[n - 1] / 100, 3, 0, Math.PI * 2); g.fillStyle = "#fff"; g.fill();
  }
  function drawPulse(g, w, h) {
    drawLiveTrace(g, w, h, PK);
  }
  function ringGauge(g, cx, cy, r, val, color, text, sub) {
    g.beginPath(); g.arc(cx, cy, r, 0, Math.PI * 2); g.strokeStyle = "rgba(120,180,255,.18)"; g.lineWidth = 5; g.stroke();
    g.beginPath(); g.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * clamp(val, 0, 100) / 100);
    g.strokeStyle = color; g.lineWidth = 5; g.lineCap = "round"; g.shadowColor = color; g.shadowBlur = 8; g.stroke(); g.shadowBlur = 0;
    label(g, cx, cy - 2, text, "rgba(230,245,255,.96)", 15);
    label(g, cx, cy + 15, sub, "rgba(150,195,240,.85)", 10);
  }
  function drawRings(g, w, h) {
    frame(g, w, h);
    var r = Math.min(h * 0.34, w / 7), cy = h / 2;
    ringGauge(g, w * 0.18, cy, r, num(data.readiness, 60), CY, String(Math.round(num(data.readiness, 60))), "آمادگی");
    ringGauge(g, w * 0.50, cy, r, num(data.fatigue, 40), PK, String(Math.round(num(data.fatigue, 40))), "خستگی");
    ringGauge(g, w * 0.82, cy, r, num(data.recovery, 55), VI, String(Math.round(num(data.recovery, 55))), "ریکاوری");
  }
  function drawGauge(g, w, h) {
    frame(g, w, h);
    var sleep = clamp(num(data.sleep_h, 7.5), 0, 12), hrv = clamp(num(data.hrv, 60), 0, 150);
    function bar(y, frac, c0, c1, text, name) {
      var bw = w - 60;
      g.fillStyle = "rgba(120,180,255,.16)"; g.fillRect(8, y - 5, bw, 10);
      var grd = g.createLinearGradient(8, 0, 8 + bw, 0); grd.addColorStop(0, c0); grd.addColorStop(1, c1);
      g.fillStyle = grd; g.fillRect(8, y - 5, bw * frac, 10);
      label(g, w - 22, y, text, "rgba(220,240,255,.95)", 11, "right");
      label(g, 8, y - 16, name, "rgba(150,195,240,.85)", 10, "left");
    }
    bar(h * 0.34, clamp(sleep / 10, 0, 1), BL, CY, sleep.toFixed(1) + " ساعت", "خواب");
    bar(h * 0.74, clamp(hrv / 120, 0, 1), VI, PK, String(Math.round(hrv)), "HRV");
  }

  /* ---------- body layers: skin / bones / muscle / organs / vessels ---------- */
  /* همهٔ لایه‌ها از مفصل‌های واقعی مدل ساخته می‌شوند تا با شکل بدن هم‌اندازه باشند.
     استخوان از خودِ اسکلت مدل درمی‌آید؛ عضله، عروق و اعضا شکل تقریبی و برای نمایش زنده‌اند. */
  var layers = { skin: true, bones: true, muscle: false, organs: false, vessels: false };
  var layerGroups = {};
  var jointNodes = [], jointIndex = {}, jointList = [];
  var liveHr = 0, liveHrv = 0, liveAt = 0;
  var heartMesh = null, heartBase = 1, lungMeshes = [], brainMesh = null;
  var vesselMeshes = [], flowDots = [], flowCurves = [], flowMats = [];
  var pulseT = 0, breathT = 0;

  function layerGroup(name) {
    if (!layerGroups[name]) {
      layerGroups[name] = new THREE.Group();
      layerGroups[name].name = "layer_" + name;
      figure.add(layerGroups[name]);
    }
    return layerGroups[name];
  }

  /* ---------- آناتومی مرجع: قطعه‌های واقعی و آزاد Z-Anatomy (CC BY-SA 4.0) ----------
     این مدل جدا از شکل ورزشکار است. قطعه‌ها در یک دستگاه مختصات مشترک و بر حسب
     متر ساخته شده‌اند و کف پا روی y=۰ است، پس فقط قد کل با قد ورزشکار مقیاس می‌شود.
     شکل بدن مرجع است، نه شکل ورزشکار؛ در صفحه همین را می‌نویسیم. */
  var anatGroup = new THREE.Group();
  anatGroup.name = "anatomy_ref";
  anatGroup.visible = false;
  figure.add(anatGroup);
  var anatParts = {}, anatLoaded = {}, anatOn = false;
  var ANAT_REF_H = 1.70, ANAT_REF_FLOOR = 0.055;
  var ANAT_MAT = {
    bones: new THREE.MeshStandardMaterial({ color: 0xe6eeff, roughness: 0.6, metalness: 0.04, transparent: true, opacity: 0.95 }),
    muscle: new THREE.MeshStandardMaterial({ color: 0xd8536a, roughness: 0.72, transparent: true, opacity: 0.85 }),
    organs: new THREE.MeshStandardMaterial({ color: 0x66cfff, roughness: 0.5, transparent: true, opacity: 0.82 }),
    vessels: new THREE.MeshStandardMaterial({ color: 0xff5c5c, roughness: 0.45, transparent: true, opacity: 0.85, emissive: 0x4a1010 })
  };

  function loadAnatomy(layer, cb) {
    if (anatLoaded[layer]) { if (cb) cb(); return; }
    var url = (data.anatomy || {})[layer];
    if (!url) { if (cb) cb(); return; }
    anatLoaded[layer] = true;
    fetch(url, { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("http"); return r.arrayBuffer(); })
      .then(function (ab) {
        return new Promise(function (res, rej) { new THREE.GLTFLoader().parse(ab, "", res, rej); });
      })
      .then(function (gltf) {
        var g = new THREE.Group();
        gltf.scene.traverse(function (o) {
          if (o.isMesh) { o.material = ANAT_MAT[layer]; o.castShadow = false; o.receiveShadow = false; }
        });
        g.add(gltf.scene);
        var s = H / ANAT_REF_H;
        g.scale.set(s, s, s);
        g.position.y = -ANAT_REF_FLOOR * s;
        g.visible = !!layers[layer];
        anatGroup.add(g);
        anatParts[layer] = g;
        if (cb) cb();
      })
      .catch(function () {
        anatLoaded[layer] = false;
        setNote("بارگذاری لایهٔ آناتومی مرجع نشد.");
        if (cb) cb();
      });
  }

  function setAnatomy(on) {
    anatOn = !!on;
    anatGroup.visible = anatOn;
    var b = document.getElementById("twinAnatomyBtn");
    if (b) { b.classList.toggle("is-on", anatOn); b.setAttribute("aria-pressed", anatOn ? "true" : "false"); }
    if (anatOn) {
      surfaceMeshes.forEach(function (m) { m.visible = false; });
      jointMeshes.forEach(function (m) { m.visible = false; });
      Object.keys(layerGroups).forEach(function (k) { layerGroups[k].visible = false; });
      ["bones", "muscle", "organs", "vessels"].forEach(function (name) {
        if (layers[name]) loadAnatomy(name, null);
      });
      setNote("آناتومی مرجع روشن است: مدل واقعی و آزاد Z-Anatomy (CC BY-SA 4.0)؛ ارتفاع کل با قد تو مقیاس شده، ولی شکل بدن مرجع است، نه شکل تو. دکمه‌های لایه، لایه‌های همین مدل را روشن و خاموش می‌کنند.");
    } else {
      surfaceMeshes.forEach(function (m) { m.visible = layers.skin; });
      jointMeshes.forEach(function (m) { m.visible = layers.bones; });
      ["skin", "bones", "muscle", "organs", "vessels"].forEach(function (n) {
        if (layerGroups[n]) layerGroups[n].visible = layers[n];
      });
      setNote("");
    }
    layerReadout();
  }

  function layerLive() {
    return liveHr > 0 && (Date.now() - liveAt) < 90000;
  }

  function liveHrValue() {
    if (layerLive()) return liveHr;
    var v = num(data.heart_rate, 0);
    if (!v) v = num(data.resting_hr, 0);
    return v || 0;
  }

  function _val(x, unit) {
    var n = parseFloat(x);
    return isNaN(n) ? "—" : n + (unit || "");
  }

  function layerReadout() {
    var el = document.getElementById("layerLive");
    if (!el) return;
    var hr = liveHrValue();
    var src = layerLive() ? "بلوتوث، زنده" : (hr ? "آخرین دادهٔ ثبت‌شده" : "بدون داده");
    var parts = ["ضربان: " + (hr ? hr + " bpm" : "—") + " · منبع: " + src];
    if (liveHrv > 0) parts.push("HRV: " + liveHrv + " ms");
    var b = data.body || {};
    /* هر لایه عدد واقعی خودش را نشان می‌دهد؛ جای عدد غایب خط تیره می‌آید. */
    if (layers.skin) {
      parts.push("پوست ← وزن " + _val(data.weight_kg, " kg") +
        (b.bf ? " · چربی " + b.bf + "٪" : "") + (b.shape ? " · " + b.shape : ""));
    }
    if (layers.muscle) {
      parts.push("عضله ← تودهٔ عضلانی " + _val(b.lean_mass, " kg") + (b.ffmi ? " · FFMI " + b.ffmi : ""));
    }
    if (layers.organs) {
      parts.push("اعضا ← بار تمرین " + _val(data.load) + "/۱۰۰ · آمادگی " + _val(data.readiness) + "/۱۰۰");
    }
    if (layers.bones) {
      parts.push("استخوان ← " + (jointList.length || 104) + " مفصل مدل" +
        ((data.injuries && data.injuries.length) ? " · " + data.injuries.length + " نقطهٔ آسیب" : ""));
    }
    if (layers.vessels) {
      parts.push("عروق ← " + (hr ? "جریان با ضربان زنده" : "بدون ضربان زنده، ثابت"));
    }
    el.textContent = parts.join(" · ");
  }

  function setLayer(name, on) {
    if (!(name in layers)) return;
    layers[name] = !!on;
    if (anatOn) {
      /* در حالت آناتومی مرجع، دکمه‌ها همان لایهٔ مدل واقعی را روشن/خاموش می‌کنند. */
      if (name !== "skin") {
        var part = anatParts[name];
        if (part) part.visible = layers[name];
        else if (layers[name]) loadAnatomy(name, function () {
          var p = anatParts[name];
          if (p) p.visible = layers[name];
        });
      }
    } else {
      if (layerGroups[name]) layerGroups[name].visible = layers[name];
      if (name === "skin") surfaceMeshes.forEach(function (m) { m.visible = layers.skin; });
      if (name === "bones") jointMeshes.forEach(function (m) { m.visible = layers.bones; });
    }
    var b = document.getElementById("layerBtn_" + name);
    if (b) {
      b.classList.toggle("is-on", layers[name]);
      b.setAttribute("aria-pressed", layers[name] ? "true" : "false");
    }
    if (name === "bones") {
      var old = document.getElementById("twinBoneBtn");
      if (old) old.classList.toggle("is-on", layers.bones);
    }
    layerReadout();
  }

  function layerSeg(a, b, r1, r2, mat) {
    var dir = new THREE.Vector3().subVectors(b, a);
    var len = dir.length();
    if (len < 1e-5) return null;
    var g = new THREE.CylinderGeometry(r2, r1, len, 10, 1, false);
    var m = new THREE.Mesh(g, mat);
    m.position.copy(a).addScaledVector(dir, 0.5);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());
    return m;
  }

  function layerBall(p, r, mat, sy, sz) {
    var m = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 10), mat);
    m.position.copy(p);
    if (sy || sz) m.scale.set(1, sy || 1, sz || 1);
    return m;
  }

  function boneRadius(name) {
    var n = String(name || "");
    if (/^upperleg01/.test(n)) return 0.019;
    if (/^upperleg02/.test(n)) return 0.016;
    if (/^lowerleg01/.test(n)) return 0.015;
    if (/^lowerleg02/.test(n)) return 0.012;
    if (/^foot/.test(n)) return 0.011;
    if (/^toe/.test(n)) return 0.005;
    if (/^pelvis/.test(n)) return 0.017;
    if (/^spine/.test(n)) return 0.014;
    if (/^clavicle/.test(n)) return 0.010;
    if (/^shoulder01/.test(n)) return 0.014;
    if (/^upperarm01/.test(n)) return 0.015;
    if (/^upperarm02/.test(n)) return 0.013;
    if (/^lowerarm01/.test(n)) return 0.012;
    if (/^lowerarm02/.test(n)) return 0.010;
    if (/^wrist/.test(n)) return 0.009;
    if (/^metacarpal/.test(n)) return 0.006;
    if (/^finger/.test(n)) return 0.0035;
    if (/^neck/.test(n)) return 0.012;
    if (/^head/.test(n)) return 0.016;
    if (/^root/.test(n)) return 0.014;
    if (/^eye/.test(n)) return 0.004;
    return 0.010;
  }

  /* ---------- اندازه‌گیری از خودِ مش پوست ----------
     لایه‌های داخلی باید داخل پوست بمانند و با آن هم‌راستا باشند. برای همین از
     مثلث‌های خودِ مش پوست یک گرید فضایی می‌سازیم و با پرتاب پرتو، فاصله تا سطح
     و «داخل/بیرون» را حساب می‌کنیم. هیچ عددی از خودمان درنمی‌آوریم: شعاع هر
     استخوان، عضله، عروق و عضو به اندازهٔ واقعی همان نقطه از بدن محدود می‌شود. */
  var skinGrid = null, gridStamp = 0;

  function buildSkinGrid() {
    var tris = [], meshes = [];
    surfaceMeshes.forEach(function (m) {
      var g = m.geometry;
      if (!g || !g.attributes || !g.attributes.position) return;
      var cnt = g.index ? g.index.count : g.attributes.position.count;
      if (cnt < 2400) return;              // کارت‌های ریز (مو، مژه) را رد می‌کنیم تا تقارن پرتو خراب نشود
      meshes.push(m);
    });
    if (!meshes.length) meshes = surfaceMeshes.slice();
    meshes.forEach(function (m) {
      var g = m.geometry, pos = g.attributes.position, idx = g.index, mat = m.matrixWorld;
      var n = idx ? idx.count : pos.count;
      var a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
      for (var i = 0; i + 2 < n; i += 3) {
        var ia = idx ? idx.getX(i) : i, ib = idx ? idx.getX(i + 1) : i + 1, ic = idx ? idx.getX(i + 2) : i + 2;
        a.fromBufferAttribute(pos, ia).applyMatrix4(mat);
        b.fromBufferAttribute(pos, ib).applyMatrix4(mat);
        c.fromBufferAttribute(pos, ic).applyMatrix4(mat);
        tris.push([a.clone(), b.clone(), c.clone()]);
      }
    });
    if (tris.length < 8) return null;
    var box = new THREE.Box3();
    tris.forEach(function (t) { box.expandByPoint(t[0]); box.expandByPoint(t[1]); box.expandByPoint(t[2]); });
    var cell = 0.04;
    var nx = Math.max(1, Math.ceil((box.max.x - box.min.x) / cell) + 1);
    var ny = Math.max(1, Math.ceil((box.max.y - box.min.y) / cell) + 1);
    var nz = Math.max(1, Math.ceil((box.max.z - box.min.z) / cell) + 1);
    var cells = new Array(nx * ny * nz);
    function ci(v, m) { v = Math.floor(v); return v < 0 ? 0 : (v >= m ? m - 1 : v); }
    tris.forEach(function (t, ti) {
      var i0 = ci((Math.min(t[0].x, t[1].x, t[2].x) - box.min.x) / cell, nx);
      var i1 = ci((Math.max(t[0].x, t[1].x, t[2].x) - box.min.x) / cell, nx);
      var j0 = ci((Math.min(t[0].y, t[1].y, t[2].y) - box.min.y) / cell, ny);
      var j1 = ci((Math.max(t[0].y, t[1].y, t[2].y) - box.min.y) / cell, ny);
      var k0 = ci((Math.min(t[0].z, t[1].z, t[2].z) - box.min.z) / cell, nz);
      var k1 = ci((Math.max(t[0].z, t[1].z, t[2].z) - box.min.z) / cell, nz);
      for (var ix = i0; ix <= i1; ix++) for (var iy = j0; iy <= j1; iy++) for (var iz = k0; iz <= k1; iz++) {
        var key = (iz * ny + iy) * nx + ix;
        (cells[key] || (cells[key] = [])).push(ti);
      }
    });
    skinGrid = { tris: tris, cells: cells, box: box, cell: cell, nx: nx, ny: ny, nz: nz, seen: new Int32Array(tris.length) };
    return skinGrid;
  }

  function triHit(o, d, t) {
    var a = t[0], b = t[1], c = t[2];
    var e1x = b.x - a.x, e1y = b.y - a.y, e1z = b.z - a.z;
    var e2x = c.x - a.x, e2y = c.y - a.y, e2z = c.z - a.z;
    var hx = d.y * e2z - d.z * e2y, hy = d.z * e2x - d.x * e2z, hz = d.x * e2y - d.y * e2x;
    var det = e1x * hx + e1y * hy + e1z * hz;
    if (det > -1e-10 && det < 1e-10) return null;
    var inv = 1 / det;
    var sx = o.x - a.x, sy = o.y - a.y, sz = o.z - a.z;
    var u = (sx * hx + sy * hy + sz * hz) * inv;
    if (u < 0 || u > 1) return null;
    var qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
    var v = (d.x * qx + d.y * qy + d.z * qz) * inv;
    if (v < 0 || u + v > 1) return null;
    var tt = (e2x * qx + e2y * qy + e2z * qz) * inv;
    return tt > 1e-6 ? tt : null;
  }

  /* همهٔ برخوردهای یک پرتو با پوست، مرتب از نزدیک به دور (بدون حذف پشت‌رو) */
  function gridHits(o, d, maxT) {
    var g = skinGrid;
    if (!g) return [];
    var hits = [], seen = g.seen, stamp = ++gridStamp;
    var far = maxT || 2.4, step = g.cell * 0.4;
    for (var s = 0; s <= far; s += step) {
      var ix = Math.floor((o.x + d.x * s - g.box.min.x) / g.cell);
      var iy = Math.floor((o.y + d.y * s - g.box.min.y) / g.cell);
      var iz = Math.floor((o.z + d.z * s - g.box.min.z) / g.cell);
      if (ix < 0 || iy < 0 || iz < 0 || ix >= g.nx || iy >= g.ny || iz >= g.nz) continue;
      var list = g.cells[(iz * g.ny + iy) * g.nx + ix];
      if (!list) continue;
      for (var j = 0; j < list.length; j++) {
        var ti = list[j];
        if (seen[ti] === stamp) continue;
        seen[ti] = stamp;
        var h = triHit(o, d, g.tris[ti]);
        if (h != null && h <= far) hits.push(h);
      }
    }
    hits.sort(function (a, b) { return a - b; });
    return hits;
  }

  var PARITY_D = [new THREE.Vector3(1, 0, 0), new THREE.Vector3(0.31, 0.83, 0.46), new THREE.Vector3(-0.47, 0.62, 0.63)];
  var BALL_D = (function () {
    // ۳۲ جهت تقریباً یکنواخت روی کره (مارپیچ فیبوناچی) تا کوتاه‌ترین فاصله از دست نرود
    var out = [], n = 32, ga = Math.PI * (3 - Math.sqrt(5));
    for (var i = 0; i < n; i++) {
      var y = 1 - (i / (n - 1)) * 2;
      var r = Math.sqrt(Math.max(0, 1 - y * y));
      var th = ga * i;
      out.push(new THREE.Vector3(Math.cos(th) * r, y, Math.sin(th) * r));
    }
    return out;
  })();

  function insideBody(p) {
    if (!skinGrid) return true;
    var odd = 0;
    for (var i = 0; i < PARITY_D.length; i++) {
      if (gridHits(p, PARITY_D[i], 3).length % 2 === 1) odd++;
    }
    return odd >= 2;
  }

  function surfaceDist(p, d, far) {
    if (!skinGrid) return null;
    var h = gridHits(p, d, far || 1.0);
    return h.length ? h[0] : null;
  }

  function bodyCenter() {
    var r = jointPos("root");
    if (r) return r;
    return skinGrid ? skinGrid.box.getCenter(new THREE.Vector3()) : new THREE.Vector3(0, 1, 0);
  }

  function pullInside(p) {
    if (!skinGrid || insideBody(p)) return p;
    var c = bodyCenter();
    for (var i = 0; i < 30 && !insideBody(p); i++) p.lerp(c, 0.1);
    return p;
  }

  function perpBasis(axis) {
    var ref = Math.abs(axis.x) < 0.85 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0);
    var u = new THREE.Vector3().crossVectors(axis, ref).normalize();
    var v = new THREE.Vector3().crossVectors(axis, u).normalize();
    return [u, v];
  }

  /* کوتاه‌ترین فاصلهٔ مرکز تا سطح، در صفحهٔ عمود بر محور */
  function radiusAt(p, axis, rays) {
    var b = perpBasis(axis), best = Infinity, n = rays || 10;
    for (var i = 0; i < n; i++) {
      var a = (i / n) * Math.PI * 2;
      var d = b[0].clone().multiplyScalar(Math.cos(a)).addScaledVector(b[1], Math.sin(a));
      var h = surfaceDist(p, d, 0.9);
      if (h != null && h < best) best = h;
    }
    return best;
  }

  function fitBall(p, r, margin) {
    if (!skinGrid) return r;
    pullInside(p);
    var best = Infinity;
    BALL_D.forEach(function (d) { var h = surfaceDist(p, d, 0.9); if (h != null && h < best) best = h; });
    if (!isFinite(best)) return r * 0.5;
    return Math.max(0.0015, Math.min(r, best - (margin == null ? 0.004 : margin)));
  }

  function fitSeg(a, b, r, margin) {
    if (!skinGrid) return r;
    var dir = new THREE.Vector3().subVectors(b, a), len = dir.length();
    if (len < 1e-5) return fitBall(a.clone(), r, margin);
    dir.normalize();
    var best = Infinity, N = 14;
    for (var i = 0; i <= N; i++) {
      var p = a.clone().addScaledVector(dir, len * i / N);
      pullInside(p);
      var rr = radiusAt(p, dir, 12);
      if (rr < best) best = rr;
    }
    if (!isFinite(best)) return r * 0.5;
    return Math.max(0.0015, Math.min(r, best - (margin == null ? 0.0045 : margin)));
  }

  /* برجستگی عضله: رشته‌ای از گلوله‌ها که شعاع هر کدام با اندازهٔ واقعی همان
     مقطع از بدن محدود می‌شود، پس هیچ‌وقت از پوست بیرون نمی‌زند. */
  function bulge(g, a, b, rNom, mat, taper) {
    var dir = new THREE.Vector3().subVectors(b, a), len = dir.length();
    if (len < 1e-4) return;
    dir.normalize();
    var N = 9;
    for (var i = 0; i <= N; i++) {
      var t = i / N;
      var p = a.clone().addScaledVector(dir, len * t);
      pullInside(p);
      var meas = radiusAt(p, dir, 12);
      var r = Math.min(rNom, isFinite(meas) ? meas - 0.004 : rNom * 0.6);
      if (r <= 0.0025) continue;
      var tf = taper ? (0.7 + 0.3 * Math.sin(Math.PI * t)) : 1;
      g.add(layerBall(p, r * tf, mat));
    }
  }

  function buildBones() {
    var g = layerGroup("bones");
    var sc = H / 1.78;
    var mat = new THREE.MeshStandardMaterial({ color: 0xf1e9d2, roughness: 0.52, metalness: 0.06 });
    jointList.forEach(function (j, i) {
      if (j.p >= 0 && j.p < jointNodes.length) {
        var a = pullInside(jointNodes[j.p].position.clone());
        var b = pullInside(jointNodes[i].position.clone());
        var r = fitSeg(a, b, boneRadius(j.n) * sc, 0.0045);
        var m = layerSeg(a, b, r, r * 0.9, mat);
        if (m) { m.name = "bone_" + j.n; g.add(m); }
      }
    });
    jointList.forEach(function (j, i) {
      var p = pullInside(jointNodes[i].position.clone());
      var r = fitBall(p, boneRadius(j.n) * sc * 1.15, 0.0035);
      if (r > 0.002) g.add(layerBall(p, r, mat));
    });
    // قفسهٔ سینه: حلقه‌های بیضی، هر کدام به فضای واقعی داخل سینه محدود می‌شود
    var p01 = jointPos("spine01"), p04 = jointPos("spine04");
    var cl = jointPos("clavicle.L"), cr = jointPos("clavicle.R");
    if (p01 && p04 && cl && cr) {
      var halfW = Math.abs(cl.x - cr.x) / 2 * 1.22;
      var depth = halfW * 0.7;
      var cx = (cl.x + cr.x) / 2, cz = (cl.z + cr.z) / 2;
      var ex = new THREE.Vector3(1, 0, 0), ez = new THREE.Vector3(0, 0, 1);
      for (var i = 0; i < 6; i++) {
        var f = i / 5;
        var y = p04.y + (p01.y - p04.y) * f;
        var k = 0.72 + 0.36 * Math.sin(Math.PI * (0.22 + 0.62 * f));
        var w = halfW * k, d = depth * k;
        var c = new THREE.Vector3(cx, y, cz);
        pullInside(c);
        var xr = surfaceDist(c, ex, 0.9), xl = surfaceDist(c, ex.clone().negate(), 0.9);
        var zf = surfaceDist(c, ez, 0.9), zb = surfaceDist(c, ez.clone().negate(), 0.9);
        var wMax = Math.min(xr == null ? w : xr, xl == null ? w : xl) - 0.007;
        var dMax = Math.min(zf == null ? d : zf, zb == null ? d : zb) - 0.007;
        w = Math.max(0.02, Math.min(w, wMax));
        d = Math.max(0.015, Math.min(d, dMax));
        var ring = new THREE.Mesh(new THREE.TorusGeometry(w, 0.0052 * sc, 6, 28), mat);
        ring.rotation.x = Math.PI / 2;
        ring.scale.set(1, 1, d / w);
        ring.position.copy(c);
        g.add(ring);
      }
    }
    // جمجمه و لگن
    var head = jointPos("head");
    if (head) {
      var hp = pullInside(head.clone().add(new THREE.Vector3(0, 0.012 * sc, 0)));
      var hr = fitBall(hp, 0.078 * sc, 0.006);
      if (hr > 0.004) g.add(layerBall(hp, hr, mat, 1.14, 1.06));
    }
    var pl = jointPos("pelvis.L"), pr = jointPos("pelvis.R"), root = jointPos("root");
    if (pl && pr && root) {
      var wl = pullInside(pl.clone().add(new THREE.Vector3(0.012 * sc, 0.004 * sc, 0)));
      var wr = pullInside(pr.clone().add(new THREE.Vector3(-0.012 * sc, 0.004 * sc, 0)));
      var rl = fitBall(wl, 0.048 * sc, 0.005), rr = fitBall(wr, 0.048 * sc, 0.005);
      if (rl > 0.004) g.add(layerBall(wl, rl, mat, 0.85, 0.62));
      if (rr > 0.004) g.add(layerBall(wr, rr, mat, 0.85, 0.62));
      var rb = pullInside(root.clone().add(new THREE.Vector3(0, -0.02 * sc, 0)));
      var sacrum = layerSeg(rb, pullInside(pl.clone()), fitSeg(rb, pl, 0.014 * sc, 0.003), 0.010 * sc, mat);
      var sacrum2 = layerSeg(rb, pullInside(pr.clone()), fitSeg(rb, pr, 0.014 * sc, 0.003), 0.010 * sc, mat);
      if (sacrum) g.add(sacrum);
      if (sacrum2) g.add(sacrum2);
    }
    g.visible = layers.bones;
  }

  /* پوستهٔ عضلانی: سطح خودِ مش پوست که به سمت داخل فشرده می‌شود، پس صد‌درصد
     هم‌راستا با پوست است. ضخامت هر ناحیه از موقعیت همان رأس روی مدل می‌آید. */
  function muscleShell(mat, depth) {
    var src = null, best = 0;
    surfaceMeshes.forEach(function (m) {
      var c = m.geometry && m.geometry.attributes.position ? m.geometry.attributes.position.count : 0;
      if (c > best) { best = c; src = m; }
    });
    if (!src) return null;
    var geo = src.geometry, pos = geo.attributes.position, nor = geo.attributes.normal;
    if (!pos || !nor) return null;
    var sh = jointPos("shoulder01.L") || jointPos("clavicle.L") || jointPos("spine04");
    var pel = jointPos("pelvis.L") || jointPos("root");
    var kn = jointPos("lowerleg01.L");
    var shY = sh ? sh.y : 1.45, pelY = pel ? pel.y : 0.95, knY = kn ? kn.y : 0.5;
    function regionDepth(v) {
      if (v.y > shY + 0.02) return 0.5;
      if (v.y > pelY) return Math.abs(v.x) > 0.17 ? 1.0 : 1.5;
      if (v.y > knY) return 1.15;
      return 0.95;
    }
    var nmat = new THREE.Matrix3().getNormalMatrix(src.matrixWorld);
    var out = new Float32Array(pos.count * 3);
    var v = new THREE.Vector3(), n = new THREE.Vector3(), q = new THREE.Vector3();
    var down = new THREE.Vector3();
    for (var i = 0; i < pos.count; i++) {
      v.fromBufferAttribute(pos, i).applyMatrix4(src.matrixWorld);
      n.fromBufferAttribute(nor, i).applyMatrix3(nmat).normalize();
      var d = depth * regionDepth(v);
      down.copy(n).negate();
      var dn = surfaceDist(v, down, 0.7);
      var suspect = (dn == null) || (dn < d * 4);
      if (suspect) {
        if (dn != null) d = Math.min(d, dn * 0.85);
        q.copy(v).addScaledVector(n, -d);
        if (!insideBody(q)) {
          d *= 0.3;
          q.copy(v).addScaledVector(n, -d);
          if (!insideBody(q)) q.copy(v);
        }
      } else {
        q.copy(v).addScaledVector(n, -d);
      }
      out[i * 3] = q.x; out[i * 3 + 1] = q.y; out[i * 3 + 2] = q.z;
    }
    var g2 = new THREE.BufferGeometry();
    g2.setAttribute("position", new THREE.BufferAttribute(out, 3));
    if (geo.index) g2.setIndex(geo.index.clone());
    g2.computeVertexNormals();
    var shell = new THREE.Mesh(g2, mat);
    shell.name = "muscle_shell";
    return shell;
  }

  function buildMuscles() {
    var g = layerGroup("muscle");
    var sc = H / 1.78;
    var f = (data.body && data.body.factors) || {};
    var armF = clamp(num(f.arm, 1), 0.85, 1.45), legF = clamp(num(f.leg, 1), 0.85, 1.45);
    var ffmi = num(data.body && data.body.ffmi, 20);
    var deep = clamp((ffmi - 18) / 8, 0, 1);
    var col = new THREE.Color(0xe08a90).lerp(new THREE.Color(0xa8243a), deep);
    var mat = new THREE.MeshStandardMaterial({ color: col, roughness: 0.62, metalness: 0.02,
      transparent: true, opacity: 0.9, side: THREE.DoubleSide });
    var shell = muscleShell(mat, 0.018 * sc);
    if (shell) g.add(shell);
    var groups = [
      ["upperarm01.L", "lowerarm01.L", 0.043 * armF],
      ["upperarm01.R", "lowerarm01.R", 0.043 * armF],
      ["lowerarm01.L", "wrist.L", 0.034 * armF],
      ["lowerarm01.R", "wrist.R", 0.034 * armF],
      ["upperleg01.L", "lowerleg01.L", 0.075 * legF],
      ["upperleg01.R", "lowerleg01.R", 0.075 * legF],
      ["lowerleg01.L", "foot.L", 0.050 * legF],
      ["lowerleg01.R", "foot.R", 0.050 * legF],
      ["neck01", "neck03", 0.034]
    ];
    groups.forEach(function (it) {
      var a = jointPos(it[0]), b = jointPos(it[1]);
      if (!a || !b) return;
      bulge(g, pullInside(a), pullInside(b), it[2] * sc, mat, true);
    });
    // سرشانه، سینه، پشت، شکم، باسن
    ["shoulder01.L", "shoulder01.R"].forEach(function (n) {
      var p = jointPos(n);
      if (!p) return;
      var q = pullInside(p.clone());
      var r = fitBall(q, 0.046 * sc * armF, 0.005);
      if (r > 0.003) g.add(layerBall(q, r, mat, 0.9, 0.95));
    });
    var p01 = jointPos("spine01"), p03 = jointPos("spine03"), p05 = jointPos("spine05");
    if (p01 && p03) {
      var mid = pullInside(p01.clone().add(p03).multiplyScalar(0.5));
      var cr = fitBall(mid, 0.10 * sc, 0.008);
      if (cr > 0.004) g.add(layerBall(mid, cr, mat, 1.15, 0.72));
    }
    if (p05) {
      var q5 = pullInside(p05.clone().add(new THREE.Vector3(0, -0.01 * sc, 0)));
      var r5 = fitBall(q5, 0.085 * sc, 0.008);
      if (r5 > 0.004) g.add(layerBall(q5, r5, mat, 1.0, 0.72));
    }
    var root = jointPos("root");
    if (root) {
      var qr = pullInside(root.clone().add(new THREE.Vector3(0, -0.03 * sc, -0.022 * sc)));
      var rrr = fitBall(qr, 0.078 * sc, 0.006);
      if (rrr > 0.004) g.add(layerBall(qr, rrr, mat, 0.95, 0.85));
    }
    g.visible = layers.muscle;
  }

  function buildOrgans() {
    var g = layerGroup("organs");
    var sc = H / 1.78;
    var l = jointPos("shoulder01.L"), r = jointPos("shoulder01.R");
    var side = (l && r) ? (l.x >= r.x ? 1 : -1) : 1;
    var p01 = jointPos("spine01"), p02 = jointPos("spine02"), p03 = jointPos("spine03");
    var head = jointPos("head");
    if (p01 && p02) {
      var hp = p02.clone().add(p01).multiplyScalar(0.5);
      hp.x += side * 0.028 * sc;
      hp.z += 0.020 * sc;
      pullInside(hp);
      var hr = fitBall(hp, 0.042 * sc * 1.25, 0.008) / 1.25;
      if (hr > 0.004) {
        var hmat = new THREE.MeshStandardMaterial({ color: 0xd6485a, roughness: 0.45, emissive: 0x5a0d18, emissiveIntensity: 0.5 });
        heartMesh = new THREE.Mesh(new THREE.SphereGeometry(hr, 16, 14), hmat);
        heartMesh.scale.set(1.0, 1.25, 0.95);
        heartMesh.position.copy(hp);
        heartBase = 1;
        g.add(heartMesh);
      }
    }
    if (p01 && p03) {
      var lmat = new THREE.MeshStandardMaterial({ color: 0xe8a0ad, roughness: 0.7, transparent: true, opacity: 0.55 });
      var base = p03.clone().add(p01).multiplyScalar(0.5);
      [-1, 1].forEach(function (s) {
        var lp = base.clone();
        lp.x += s * side * 0.052 * sc;
        lp.y += 0.01 * sc;
        pullInside(lp);
        var lr = fitBall(lp, 0.045 * sc * 2.0, 0.008) / 2.0;
        if (lr <= 0.003) return;
        var lung = new THREE.Mesh(new THREE.SphereGeometry(lr, 14, 12), lmat);
        lung.scale.set(0.85, 2.0, 0.8);
        lung.position.copy(lp);
        lungMeshes.push(lung);
        g.add(lung);
      });
    }
    if (head) {
      var bp = pullInside(head.clone().add(new THREE.Vector3(0, 0.012 * sc, 0)));
      var br = fitBall(bp, 0.062 * sc * 1.1, 0.006) / 1.1;
      if (br > 0.004) {
        var bmat = new THREE.MeshStandardMaterial({ color: 0xf0b7c4, roughness: 0.75, transparent: true, opacity: 0.6 });
        brainMesh = new THREE.Mesh(new THREE.SphereGeometry(br, 14, 12), bmat);
        brainMesh.scale.set(1.05, 0.92, 1.1);
        brainMesh.position.copy(bp);
        g.add(brainMesh);
      }
    }
    g.visible = layers.organs;
  }

  /* نقطه و مماس روی یک چندضلعی داخلی (برای حرکت ذره‌های خون) */
  function polyPoint(pts, f) {
    var n = pts.length - 1;
    if (n < 1) return pts[0] ? pts[0].clone() : new THREE.Vector3();
    f = Math.max(0, Math.min(1, f));
    var x = f * n, i = Math.min(n - 1, Math.floor(x)), t = x - i;
    return pts[i].clone().lerp(pts[i + 1], t);
  }

  function polyTangent(pts, f) {
    var n = pts.length - 1;
    if (n < 1) return new THREE.Vector3(0, 1, 0);
    f = Math.max(0, Math.min(1, f));
    var x = f * n, i = Math.min(n - 1, Math.floor(x));
    return new THREE.Vector3().subVectors(pts[i + 1], pts[i]).normalize();
  }

  function vesselBall(p, r, mat) {
    var m = new THREE.Mesh(new THREE.SphereGeometry(r, 7, 6), mat);
    m.position.copy(p);
    return m;
  }

  function buildVessels() {
    var g = layerGroup("vessels");
    var sc = H / 1.78;
    var mat = new THREE.MeshBasicMaterial({ color: 0xff4d63, transparent: true, opacity: 0.55,
      blending: THREE.AdditiveBlending, depthWrite: false });
    flowMats.push(mat);
    var hp = heartMesh ? heartMesh.position.clone() : null;
    if (!hp) return;
    var neck = jointPos("neck01");
    var root = jointPos("root");
    function chain(names) {
      var pts = [];
      names.forEach(function (n) { var p = jointPos(n); if (p) pts.push(pullInside(p)); });
      return pts;
    }
    var paths = [];
    if (neck) paths.push([hp.clone()].concat(chain(["spine01", "neck01", "neck03"])));
    ["L", "R"].forEach(function (s) {
      var p = chain(["neck01", "clavicle." + s, "shoulder01." + s, "upperarm01." + s, "lowerarm01." + s, "wrist." + s]);
      if (p.length >= 3) paths.push([hp.clone()].concat(p));
      var q = chain(["root", "pelvis." + s, "upperleg01." + s, "lowerleg01." + s, "foot." + s]);
      if (q.length >= 3) paths.push([hp.clone()].concat(q));
    });
    var dotMat = new THREE.MeshBasicMaterial({ color: 0xffd6dd, transparent: true, opacity: 0.95,
      blending: THREE.AdditiveBlending, depthWrite: false });
    paths.forEach(function (pts) {
      if (pts.length < 3) return;
      // مسیر را با تقسیم و هموارسازی می‌سازیم و بعد از هر مرحله هر نقطه را داخل بدن
      // می‌بریم؛ پس هیچ نقطه‌ای از مسیر بیرون نمی‌ماند (و درون‌یابی centripetal از
      // بیرون‌زدگی بین نقاط جلوگیری می‌کند).
      var pts2 = pts.map(function (p) { return pullInside(p.clone()); });
      for (var it = 0; it < 5; it++) {
        var next = [];
        for (var j = 0; j < pts2.length; j++) {
          next.push(pts2[j]);
          if (j + 1 < pts2.length) {
            var mid = pts2[j].clone().add(pts2[j + 1]).multiplyScalar(0.5);
            next.push(pullInside(mid));
          }
        }
        for (var j2 = 1; j2 < next.length - 1; j2++) {
          next[j2].lerp(next[j2 - 1].clone().add(next[j2 + 1]).multiplyScalar(0.5), 0.5);
          pullInside(next[j2]);
        }
        pts2 = next;
      }
      var rMax = 0.006 * sc;
      for (var i = 0; i <= 20; i++) {
        var t = i / 20;
        var p = polyPoint(pts2, t);
        var rr = radiusAt(p, polyTangent(pts2, t), 12);
        if (isFinite(rr)) rMax = Math.min(rMax, rr - 0.005);
      }
      rMax = Math.max(0.002, Math.min(0.006 * sc, rMax));
      // اسکلت رگ: زنجیرهٔ گلوله‌های اندازه‌گیری‌شده روی همان مسیر داخلی. هر گلوله
      // جداگانه با اندازهٔ واقعی همان نقطه از بدن محدود می‌شود، پس بیرون نمی‌زند.
      for (var i2 = 0; i2 < pts2.length; i2 += 2) {
        var q = pts2[i2].clone();
        var r = fitBall(q, rMax, 0.0035);
        if (r > 0.002) g.add(vesselBall(q, r, mat));
      }
      flowCurves.push(pts2);
      var dot = new THREE.Mesh(new THREE.SphereGeometry(rMax * 0.8, 8, 8), dotMat);
      dot.position.copy(pts2[0]);
      g.add(dot);
      flowDots.push(dot);
    });
    g.visible = layers.vessels;
  }

  function jointPos(name) {
    var i = jointIndex[name];
    return (i == null) ? null : jointNodes[i].position.clone();
  }

  function buildLayers(js, nodes) {
    jointList = js || [];
    jointNodes = nodes || [];
    jointIndex = {};
    jointList.forEach(function (j, i) { jointIndex[j.n] = i; });
    if (!jointList.length || !jointNodes.length) return;
    // اندازه‌گیری باید در حالت بی‌چرخش انجام شود تا مختصات لایه‌ها با پوست یکی باشد
    var sp = figure.position.clone(), sr = figure.rotation.clone(), ss = figure.scale.clone();
    figure.position.set(0, 0, 0); figure.rotation.set(0, 0, 0); figure.scale.set(1, 1, 1);
    figure.updateMatrixWorld(true);
    try {
      skinGrid = null;
      buildSkinGrid();
      buildBones();
      buildMuscles();
      buildOrgans();
      buildVessels();
    } finally {
      figure.position.copy(sp); figure.rotation.copy(sr); figure.scale.copy(ss);
      figure.updateMatrixWorld(true);
    }
    ["skin", "bones", "muscle", "organs", "vessels"].forEach(function (n) { setLayer(n, layers[n]); });
    layerReadout();
  }

  /* برای بررسی: چند رأس از هر لایه بیرون از پوست است؟ (باید صفر باشد)
     رأسی که دقیقاً روی سطح پوست است «لبه» شمرده می‌شود، نه بیرون‌زده. */
  window.__twinLayerCheck = function () {
    if (!skinGrid) return { error: "no grid" };
    figure.updateMatrixWorld(true);
    var out = {};
    var dirs = BALL_D.slice(0, 12);
    ["bones", "muscle", "organs", "vessels"].forEach(function (n) {
      var grp = layerGroups[n];
      if (!grp) { out[n] = null; return; }
      var total = 0, outside = 0, edge = 0, worst = 0, v = new THREE.Vector3();
      grp.traverse(function (o) {
        if (!o.isMesh || !o.geometry || !o.geometry.attributes || !o.geometry.attributes.position) return;
        var pos = o.geometry.attributes.position;
        var stepV = Math.max(1, Math.floor(pos.count / 500));
        for (var i = 0; i < pos.count; i += stepV) {
          v.fromBufferAttribute(pos, i);
          o.localToWorld(v);
          figure.worldToLocal(v);
          total++;
          if (insideBody(v)) continue;
          var d = Infinity;
          for (var k = 0; k < dirs.length; k++) {
            var h = surfaceDist(v, dirs[k], 0.25);
            if (h != null && h < d) d = h;
          }
          if (d > 0.002) { outside++; if (d > worst) worst = d; } else edge++;
        }
      });
      out[n] = { checked: total, outside: outside, edge: edge, worst_mm: Math.round(worst * 1000) };
    });
    return out;
  };

  /* برای بررسی و اشکال‌زدایی: window.__twinLayers() وضعیت لایه‌ها را برمی‌گرداند. */
  window.__twinLayers = function () {
    var out = { joints: jointNodes.length, hr: liveHrValue(), live: layerLive(), layers: {} };
    ["skin", "bones", "muscle", "organs", "vessels"].forEach(function (n) {
      out.layers[n] = !!(layers[n] && (!layerGroups[n] || layerGroups[n].visible));
    });
    out.counts = {
      skin: surfaceMeshes.length,
      bones: layerGroups.bones ? layerGroups.bones.children.length : 0,
      muscle: layerGroups.muscle ? layerGroups.muscle.children.length : 0,
      organs: layerGroups.organs ? layerGroups.organs.children.length : 0,
      vessels: layerGroups.vessels ? layerGroups.vessels.children.length : 0
    };
    out.hasHeart = !!heartMesh;
    out.lungs = lungMeshes.length;
    return out;
  };

  ["skin", "bones", "muscle", "organs", "vessels"].forEach(function (n) {
    var b = document.getElementById("layerBtn_" + n);
    if (!b) return;
    b.addEventListener("click", function () { setLayer(n, !layers[n]); });
  });

  function layersTick(dt) {
    if (!jointNodes.length) return;
    var hr = liveHrValue();
    var bps = hr > 0 ? hr / 60 : 0;
    pulseT += dt * bps;
    var beat = hr > 0 ? Math.pow(Math.max(0, Math.sin(pulseT * Math.PI * 2)), 8) : 0;
    if (heartMesh && layers.organs) {
      heartMesh.scale.set(1.0 + 0.10 * beat, 1.25 + 0.12 * beat, 0.95 + 0.10 * beat);
      heartMesh.material.emissiveIntensity = 0.35 + 0.9 * beat;
    }
    var rr = hr > 0 ? clamp(12 + (hr - 60) * 0.18, 10, 34) : 14;
    breathT += dt * rr / 60;
    var br = 0.5 + 0.5 * Math.sin(breathT * Math.PI * 2);
    if (lungMeshes.length && layers.organs) {
      lungMeshes.forEach(function (m) {
        m.scale.set(0.85 + 0.06 * br, 2.0 + 0.16 * br, 0.8 + 0.06 * br);
      });
    }
    if (brainMesh && layers.organs) {
      var rd = num(data.readiness, 60) / 100;
      brainMesh.material.opacity = 0.45 + 0.25 * rd + 0.08 * Math.sin(pulseT * Math.PI * 2);
    }
    if (layers.vessels) {
      var speed = 0.22 + bps * 0.9;
      flowDots.forEach(function (d, i) {
        var c = flowCurves[i];
        if (!c) return;
        var f = (pulseT * speed + i * 0.17) % 1;
        d.position.copy(polyPoint(c, f));
        d.material.opacity = 0.55 + 0.45 * beat;
      });
      flowMats.forEach(function (m) { m.opacity = 0.42 + 0.35 * beat; });
    }
    if (layers.muscle) {
      var load = num(data.load, 50) / 100;
      layerGroups.muscle.scale.setScalar(1 + 0.012 * Math.sin(pulseT * Math.PI * 2) * (0.5 + load));
    }
  }

  /* ---------- animation ---------- */
  var t = 0;
  var energy = clamp(num(data.readiness, 60) / 70, 0.35, 1.35);
  var tired = clamp(num(data.fatigue, 40) / 100, 0, 1);
  var clock = new THREE.Clock();

  function loop() {
    requestAnimationFrame(loop);
    var dt = Math.min(clock.getDelta(), 0.05);
    t += dt * (0.7 + energy * 0.5);
    holoU.uTime.value = t;

    if (mixer) mixer.update(dt * (0.85 + energy * 0.35));
    figure.position.y = Math.sin(t * 1.2) * 0.006;
    figure.rotation.x = tired * 0.04;
    figure.rotation.y = (southpaw ? -1 : 1) * 0.06 + Math.sin(t * 0.3) * 0.28;

    ringsPed.forEach(function (r, i) {
      r.rotation.z += (i % 2 === 0 ? 0.004 : -0.006) * (1 + i * 0.4);
      r.scale.setScalar(1 + Math.sin(t * 1.6 + i) * 0.012);
    });
    haloRings[0].rotation.z += 0.0016;
    haloRings[1].rotation.z -= 0.0022;
    ticks.rotation.z += 0.0009;
    haloArc.rotation.z -= 0.0030;
    disc.material.opacity = 0.75 + Math.sin(t * 2.0) * 0.12;
    beam.material.opacity = 0.32 + Math.sin(t * 1.3) * 0.10;

    injuryMarks.forEach(function (g, i) {
      var s = 1 + Math.sin(t * 3 + i) * 0.22;
      g.userData.ring.scale.setScalar(s);
      g.userData.ring.rotation.z += 0.02;
    });

    if (typeof layersTick === "function") layersTick(dt);

    var arr = pgeo.attributes.position.array;
    for (var i = 0; i < pcount; i++) {
      arr[i * 3 + 1] += pspeed[i] * dt * 8;
      if (arr[i * 3 + 1] > H * 1.2) arr[i * 3 + 1] = 0;
    }
    pgeo.attributes.position.needsUpdate = true;

    charts.forEach(function (c) {
      if (!c.ctx) return;
      if (c.kind === "ecg") drawEcg(c.ctx, c.w, c.h);
      else if (c.kind === "bars") drawBars(c.ctx, c.w, c.h);
      else if (c.kind === "trend") drawTrend(c.ctx, c.w, c.h);
      else if (c.kind === "pulse") drawPulse(c.ctx, c.w, c.h);
      else if (c.kind === "rings") drawRings(c.ctx, c.w, c.h);
      else if (c.kind === "gauge") drawGauge(c.ctx, c.w, c.h);
    });

    renderer.render(scene, camera);
  }

  /* ---------- drag to turn, wheel to zoom ---------- */
  var dragging = false, lastX = 0, yaw = 0, zoom = 1;
  function applyCamera() {
    camera.position.set(Math.sin(yaw) * CAM_Z * zoom, CAM_Y, Math.cos(yaw) * CAM_Z * zoom);
    camera.lookAt(0, v(0.50), 0);
  }
  stage.style.cursor = "grab";
  stage.addEventListener("pointerdown", function (e) { dragging = true; lastX = e.clientX; stage.style.cursor = "grabbing"; });
  window.addEventListener("pointerup", function () { dragging = false; stage.style.cursor = "grab"; });
  window.addEventListener("pointermove", function (e) { if (!dragging) return; yaw += (e.clientX - lastX) * 0.008; lastX = e.clientX; applyCamera(); });
  stage.addEventListener("wheel", function (e) {
    e.preventDefault();
    zoom = clamp(zoom + e.deltaY * 0.0008, 0.55, 1.9);
    applyCamera();
  }, { passive: false });

  window.addEventListener("resize", function () {
    var nw = stage.clientWidth || width, nh = stage.clientHeight || height;
    renderer.setSize(nw, nh);
    camera.aspect = nw / nh;
    camera.updateProjectionMatrix();
    sizeCharts();
  });

  /* ---------- public API for the app ---------- */
  window.TwinEngine = {
    setInjuries: setInjuries,
    setMode: function (m) { applyMaterialSet(m); },
    setBones: setBones,
    getMode: function () { return mode; },
    getBones: function () { return bonesOn; },
    isHuman: function () { return hasHuman; },
    heightM: H,
    build: build
  };

  loadAnnyOrHuman();
  loop();
})();

/* ---------- real device data: Web Bluetooth heart-rate + ingest link ---------- */
(function () {
  var d = {};
  var raw = document.getElementById("twinData");
  if (raw) { try { d = JSON.parse(raw.textContent); } catch (e) {} }
  var token = d.ingest_token || "";
  var ingestUrl = (d.ingest_url || (location.origin + "/twin/ingest/")).replace(/\/?$/, "/");

  var copyBtn = document.getElementById("copyIngestBtn");
  if (copyBtn) {
    copyBtn.addEventListener("click", function () {
      var full = ingestUrl + "?token=" + encodeURIComponent(token);
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(full).then(function () { copyBtn.textContent = "کپی شد ✓"; })
          .catch(function () { window.prompt("آدرس را کپی کن:", full); });
      } else { window.prompt("آدرس را کپی کن:", full); }
    });
  }

  var btn = document.getElementById("bleConnectBtn");
  var statusEl = document.getElementById("bleStatus");
  var hrEl = document.getElementById("bleHr");
  if (!btn) return;
  // در اپ اندروید، پل بومی کار بلوتوث را انجام می‌دهد (WebView بلوتوث ندارد)
  var nativeApp = (typeof window !== "undefined" && window.AndroidApp) ? window.AndroidApp : null;
  var nativeBle = !!(nativeApp && typeof nativeApp.startBle === "function");
  if (!navigator.bluetooth && !nativeBle) {
    btn.disabled = true;
    if (statusEl) statusEl.textContent = "بلوتوث در این مرورگر در دسترس نیست (Chrome/Edge روی HTTPS یا اپ اندروید باشگاه).";
    return;
  }
  var BLE_FA = {
    scanning: "در حال جست‌وجوی سنسور ضربان…",
    connected: "وصل شد؛ ضربان زنده می‌رسد.",
    disconnected: "اتصال قطع شد.",
    nofind: "سنسوری پیدا نشد. ضربان‌ساز را روشن کن و کنار گوشی نگه دار، بعد دوباره بزن.",
    denied: "دسترسی بلوتوث داده نشد؛ از تنظیمات گوشی به اپ اجازهٔ «دستگاه‌های مجاور» بده.",
    off: "بلوتوث گوشی خاموش است؛ روشنش کن.",
    unsupported: "این گوشی بلوتوث ندارد.",
    error: "اتصال انجام نشد."
  };
  window.__twinBleState = function (state, msg) {
    if (statusEl) statusEl.textContent = msg || BLE_FA[state] || state;
    var card = btn.closest(".card");
    if (card) {
      card.classList.remove("ble--ok", "ble--warn", "ble--err");
      card.classList.add(state === "connected" ? "ble--ok" : (state === "scanning" ? "ble--warn" : "ble--err"));
    }
  };
  window.__twinHr = function (hr, hrv) {
    /* این متغیرها در بلوک اول تعریف شده‌اند؛ از پل استفاده می‌کنیم. */
    try { if (window.__twinLiveSample) window.__twinLiveSample(hr, hrv); } catch (e) {}
    if (hrEl) hrEl.textContent = hr;
    var hud = document.querySelector('[data-hud="live-hr"]');
    if (hud) hud.textContent = hr;
    var n = parseFloat(hr);
    if (!isNaN(n) && n > 0) {
      var hv = parseFloat(hrv);
      if (!isNaN(hv) && hv > 0) {
        var hrvEl = document.getElementById("liveHrv");
        if (hrvEl) hrvEl.textContent = hv;
        window.__twinBleState("connected", "ضربان زنده " + n + " · HRV " + hv + " میلی‌ثانیه (از خود سنسور)");
      } else {
        window.__twinBleState("connected");
      }
    }
  };
  var lastPost = 0;
  btn.addEventListener("click", async function () {
    if (nativeBle) {
      try {
        window.__twinBleState("scanning");
        nativeApp.startBle(location.origin + ingestUrl, token || "");
      } catch (e) {
        window.__twinBleState("error", "شروع بلوتوث در اپ نشد: " + ((e && e.message) || e));
      }
      return;
    }
    try {
      window.__twinBleState("scanning");
      var device = await navigator.bluetooth.requestDevice({
        filters: [{ services: ["heart_rate"] }],
        optionalServices: ["battery_service"]
      });
      window.__twinBleState("scanning", "اتصال به " + (device.name || "دستگاه") + "…");
      var server = await device.gatt.connect();
      var svc = await server.getPrimaryService("heart_rate");
      var ch = await svc.getCharacteristic("heart_rate_measurement");
      await ch.startNotifications();
      window.__twinBleState("connected");
      ch.addEventListener("characteristicvaluechanged", function (ev) {
        var v = ev.target.value;
        var flags = v.getUint8(0);
        var hr = (flags & 1) ? v.getUint16(1, true) : v.getUint8(1);
        if (hrEl) hrEl.textContent = hr;
        var hud = document.querySelector('[data-hud="live-hr"]');
        if (hud) hud.textContent = hr;
        var now = Date.now();
        if (token && now - lastPost > 10000) {
          lastPost = now;
          fetch(ingestUrl, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ token: token, heart_rate: hr, source: "bluetooth" })
          }).catch(function () {});
        }
      });
      device.addEventListener("gattserverdisconnected", function () {
        window.__twinBleState("disconnected");
      });
    } catch (e) {
      window.__twinBleState("error", "اتصال انجام نشد: " + (e && e.message ? e.message : e));
    }
  });
})();

/* ---------- Health Connect: خواندن مستقیم در اپ اندروید ---------- */
(function () {
  var permBtn = document.getElementById("hcPermBtn");
  var syncBtn = document.getElementById("hcSyncBtn");
  var statusEl = document.getElementById("hcStatus");
  if (!permBtn || !syncBtn) { return; }
  var d = {};
  var raw = document.getElementById("twinData");
  if (raw) { try { d = JSON.parse(raw.textContent); } catch (e) {} }
  var token = d.ingest_token || "";
  var ingestUrl = (d.ingest_url || (location.origin + "/twin/ingest/")).replace(/\/?$/, "/");
  var app = window.AndroidApp;

  function setStatus(text) { if (statusEl) statusEl.textContent = text; }

  window.__twinHealth = function (state, msg) {
    if (msg) { setStatus(msg); }
    permBtn.disabled = (state === "working");
    syncBtn.disabled = (state === "working");
    setTimeout(refreshBridge, 600);   // وضعیت پل سلامت هم تازه شود
  };

  var bridgeBtn = document.getElementById("hcBridgeBtn");
  var bridgeStopBtn = document.getElementById("hcBridgeStopBtn");
  var bridgeStatusEl = document.getElementById("hcBridgeStatus");
  var settingsBtn = document.getElementById("hcSettingsBtn");

  function setBridge(text, running) {
    if (bridgeStatusEl) bridgeStatusEl.textContent = text;
    if (bridgeBtn) { bridgeBtn.disabled = !!running; bridgeBtn.classList.toggle("is-on", !!running); }
    if (bridgeStopBtn) bridgeStopBtn.disabled = !running;
  }

  function refreshBridge() {
    try {
      var running = app && app.healthBridgeRunning ? app.healthBridgeRunning() : false;
      var txt = app && app.healthBridgeStatus ? app.healthBridgeStatus() : "";
      setBridge(txt || (running ? "پل سلامت روشن است." : "پل سلامت خاموش است."), running);
    } catch (e) {
      setBridge("وضعیت پل سلامت خوانده نشد.", false);
    }
  }

  if (!app || typeof app.syncHealthConnect !== "function") {
    permBtn.disabled = true;
    syncBtn.disabled = true;
    setStatus("خواندن مستقیم Health Connect فقط در اپ اندروید نسخهٔ ۱٫۴ به بالا کار می‌کند. در مرورگر از همان راه فایل خروجی استفاده کن.");
    if (bridgeBtn) bridgeBtn.disabled = true;
    if (bridgeStopBtn) bridgeStopBtn.disabled = true;
    if (settingsBtn) settingsBtn.disabled = true;
    if (bridgeStatusEl) bridgeStatusEl.textContent = "پل سلامت فقط داخل اپ اندروید نسخهٔ ۱٫۹ به بالا کار می‌کند.";
    return;
  }
  permBtn.addEventListener("click", function () {
    setStatus("صفحهٔ اجازهٔ Health Connect باز می‌شود…");
    try { app.requestHealthConnect(); } catch (e) { setStatus("باز کردن صفحهٔ اجازه نشد."); }
  });
  function showDiag() {
    try { setStatus(app.healthConnectDiag()); } catch (e) {}
  }
  var diagBtn = document.getElementById("hcDiagBtn");  if (diagBtn) {
    diagBtn.addEventListener("click", function () {
      var txt = "";
      try { txt = app.healthConnectDiag(); } catch (e) { txt = "گزارش گرفته نشد."; }
      setStatus(txt);
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt).then(function () { diagBtn.textContent = "کپی شد ✓"; })
          .catch(function () {});
      }
    });
  }
  /* باز کردن خودِ Health Connect تا کاربر بتواند اجازهٔ برنامه را روشن کند */
  if (settingsBtn && typeof app.openHealthConnectSettings === "function") {
    settingsBtn.addEventListener("click", function () {
      setStatus("صفحهٔ Health Connect باز می‌شود…");
      try { app.openHealthConnectSettings(); } catch (e) { setStatus("باز کردن تنظیمات نشد."); return; }
      setTimeout(function () {
        var g = 0;
        try { g = app.healthConnectGranted(); } catch (e) { g = 0; }
        if (g > 0) {
          setStatus("دسترسی داده شد (" + g + " مورد از ۸). حالا «روشن کردن پل سلامت» را بزن.");
        } else {
          var miss = "";
          try { miss = app.healthConnectMissing ? app.healthConnectMissing() : ""; } catch (e) { miss = ""; }
          setStatus("هنوز اجازه‌ای ثبت نشده" + (miss && miss !== "[]" ? " (نداده: " + miss + ")" : "") +
            ". در Health Connect → «دسترسی برنامه‌ها» → kh boxing همه را روشن کن و برگرد.");
        }
      }, 9000);
    });
  }

  syncBtn.addEventListener("click", function () {
    var st = 3;
    try { st = app.healthConnectStatus(); } catch (e) { st = 1; }
    if (st !== 3) {
      setStatus(st === 2
        ? "اپ Health Connect روی این گوشی باید به‌روز شود."
        : "Health Connect روی این گوشی در دسترس نیست. گزارش گوشی:");
      showDiag();
      return;
    }
    var granted = 0;
    try { granted = app.healthConnectGranted(); } catch (e) { granted = 0; }
    if (!granted) {
      setStatus("دسترسی داده نشده. اگر صفحهٔ اجازه باز نشد، گزارش گوشی را بفرست:");
      showDiag();
      return;
    }
    setStatus("خواندن ۳۰ روز داده از Health Connect…");
    syncBtn.disabled = true;
    try { app.syncHealthConnect(location.origin + ingestUrl, token, 30); }
    catch (e) { setStatus("خواندن نشد: " + (e && e.message ? e.message : e)); syncBtn.disabled = false; }
  });

  /* پل سلامت: یک بار روشن می‌شود و خودش هر چند دقیقه دادهٔ تازه را می‌فرستد. */
  if (bridgeBtn && typeof app.healthBridgeStart === "function") {
    bridgeBtn.addEventListener("click", function () {
      var st = 1;
      try { st = app.healthConnectStatus(); } catch (e) { st = 1; }
      if (st !== 3) {
        setBridge(st === 2 ? "اول اپ Health Connect را به‌روز کن." : "Health Connect روی این گوشی در دسترس نیست.", false);
        showDiag();
        return;
      }
      var granted = 0;
      try { granted = app.healthConnectGranted(); } catch (e) { granted = 0; }
      if (!granted) {
        setBridge("اول دکمهٔ «اجازهٔ دسترسی به Health Connect» را بزن و اجازه بده.", false);
        return;
      }
      setBridge("روشن کردن پل سلامت…", false);
      try { app.healthBridgeStart(location.origin + ingestUrl, token); }
      catch (e) { setBridge("روشن نشد: " + (e && e.message ? e.message : e), false); }
      setTimeout(refreshBridge, 1500);
    });
  }
  if (bridgeStopBtn && typeof app.healthBridgeStop === "function") {
    bridgeStopBtn.addEventListener("click", function () {
      try { app.healthBridgeStop(); } catch (e) {}
      setTimeout(refreshBridge, 900);
    });
  }
  refreshBridge();
  setInterval(refreshBridge, 30000);
})();

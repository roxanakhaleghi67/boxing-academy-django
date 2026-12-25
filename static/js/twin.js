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
    is_default: false, injuries: [], body_factors: null,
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
  var SAMPLE_INJURIES = [
    { bone: "RightShoulder", level: 2, label: "شانهٔ راست" },
    { bone: "LeftKnee", level: 1, label: "زانوی چپ" },
    { bone: "Spine1", level: 3, label: "کمر" }
  ];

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

  function loadAnnyOrHuman() {
    if (!data.anny_url || typeof fetch !== "function" || typeof THREE.GLTFLoader !== "function") { loadHuman(); return; }
    fetchAnny()
      .then(function (pair) { clearMeshNote(); mountAnny(pair[0], pair[1]); })
      .catch(function (e) {
        try { console.warn("anny mesh failed:", (e && e.message) || e); } catch (x) {}
        meshNote("شکل پژوهشی چند ثانیه‌ای ساخته می‌شود؛ تا آن موقع مدل ساده نمایش داده می‌شود و خودکار عوض می‌شود.");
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
    setInjuries(injBtn.classList.contains("is-on") ? SAMPLE_INJURIES : []);
  });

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
    if (hrEl) hrEl.textContent = hr;
    var hud = document.querySelector('[data-hud="live-hr"]');
    if (hud) hud.textContent = hr;
    var n = parseFloat(hr);
    if (!isNaN(n) && n > 0) {
      liveSamples.push(n);
      if (liveSamples.length > 60) liveSamples.shift();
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
  };

  if (!app || typeof app.syncHealthConnect !== "function") {
    permBtn.disabled = true;
    syncBtn.disabled = true;
    setStatus("خواندن مستقیم Health Connect فقط در اپ اندروید نسخهٔ ۱٫۴ به بالا کار می‌کند. در مرورگر از همان راه فایل خروجی استفاده کن.");
    return;
  }
  permBtn.addEventListener("click", function () {
    setStatus("صفحهٔ اجازهٔ Health Connect باز می‌شود…");
    try { app.requestHealthConnect(); } catch (e) { setStatus("باز کردن صفحهٔ اجازه نشد."); }
  });
  function showDiag() {
    try { setStatus(app.healthConnectDiag()); } catch (e) {}
  }
  var diagBtn = document.getElementById("hcDiagBtn");
  if (diagBtn) {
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
  syncBtn.addEventListener("click", function () {
    var st = 3;
    try { st = app.healthConnectStatus(); } catch (e) { st = 3; }
    if (st !== 1) {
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
})();

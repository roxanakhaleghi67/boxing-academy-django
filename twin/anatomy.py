"""Real anatomy layers from open-licensed GLB pieces (Z-Anatomy subset).

Source: https://github.com/Campvs/z-anatomy-glb (CC BY-SA 4.0), 271 pieces
derived from the Z-Anatomy atlas (which itself is built on BodyParts3D).

Why this repository: every piece is already in one shared world coordinate
system in metres with the feet at y = 0, which is exactly the frame of the
Anny research mesh we draw the athlete with. So the pieces can be placed on
the figure without guessing a position or a scale, and the bone layer stops
being an approximation of cylinders between joints.

Honest limits, shown in the page:
- the reference skeleton is low-poly ("registration" pieces) and misses the
  hands, the feet and the first two neck vertebrae;
- the muscle set covers only part of the body (deltoid, triceps, abdominal
  wall, glutes, calf and face), not every muscle;
- the organ and vessel sets cover the thorax only (lungs, bronchi, thyroid,
  oesophagus, pulmonary vessels, vena cava, heart valves); there is no heart
  muscle, brain, liver or kidney mesh here.

Nothing in this module is measured from the athlete. The shape is the
reference anatomy; only the whole-body scale follows the athlete's height.

Attribution (required by the licence, kept in the page):
3D model: Z-Anatomy (z-anatomy.com) by Kousaku Okubo and Gauthier Kervyn,
based on BodyParts3D (Database Center for Life Science), CC BY-SA 4.0,
simplified and converted to glTF by Campvs AI.
"""
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from django.conf import settings

REPO = "https://github.com/Campvs/z-anatomy-glb"
TARBALL = "https://codeload.github.com/Campvs/z-anatomy-glb/tar.gz/refs/heads/main"
FOLDER = "z-anatomy-glb-main"

# layer name -> source folders inside the repository
LAYERS = {
    "bones": ("skeletal", "joints"),
    "muscle": ("muscular",),
    "organs": ("organs",),
    "vessels": ("vascular",),
}

LICENCE = "CC BY-SA 4.0"
ATTRIBUTION = (
    "مدل آناتومی: Z-Anatomy (z-anatomy.com) اثر Kousaku Okubo و Gauthier Kervyn، "
    "بر پایهٔ BodyParts3D (Database Center for Life Science)، پروانهٔ CC BY-SA 4.0؛ "
    "ساده‌سازی و تبدیل به glTF توسط Campvs AI."
)


def _base():
    return Path(settings.MEDIA_ROOT) / "twin" / "anatomy"


def src_dir():
    return _base() / "src"


def out_path(layer):
    return _base() / (layer + ".glb")


def meta_path(layer):
    return _base() / (layer + ".json")


def available():
    """True when the source pieces and the mesh library are on disk."""
    try:
        import trimesh  # noqa: F401
    except Exception:
        return False
    root = src_dir() / "glb"
    return root.is_dir()


def _download():
    """Fetch the repository once (about 17 MB) with git, tarball as fallback."""
    dest = src_dir()
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            ["git", "clone", "--depth", "1", "-q", REPO, str(dest)],
            check=True, timeout=600,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if (dest / "glb").is_dir():
            return True
    except Exception:
        pass
    try:
        tmp = tempfile.mkdtemp(prefix="zat-")
        tar = os.path.join(tmp, "src.tar.gz")
        urllib.request.urlretrieve(TARBALL, tar)
        with tarfile.open(tar, "r:gz") as tf:
            tf.extractall(tmp)
        shutil.move(os.path.join(tmp, FOLDER), str(dest))
        shutil.rmtree(tmp, ignore_errors=True)
        return (dest / "glb").is_dir()
    except Exception:
        return False


def build(layer, force=False):
    """Merge the pieces of one layer into a single cached GLB.

    Returns (path, meta). Raises RuntimeError when the source is missing.
    """
    import trimesh

    if layer not in LAYERS:
        raise ValueError("unknown layer")
    out = out_path(layer)
    if out.exists() and meta_path(layer).exists() and not force:
        try:
            meta = json.loads(meta_path(layer).read_text(encoding="utf-8"))
            return out, meta
        except Exception:
            pass
    if not available() and not _download():
        raise RuntimeError("anatomy source is not available")
    root = src_dir() / "glb"
    files = []
    for folder in LAYERS[layer]:
        files.extend(sorted((root / folder).glob("*.glb")))
    if not files:
        raise RuntimeError("no pieces for " + layer)
    meshes = []
    for f in files:
        try:
            scene = trimesh.load(str(f), force="scene")
            mesh = scene.dump(concatenate=True) if hasattr(scene, "dump") else scene
            if mesh is None or not len(getattr(mesh, "vertices", [])):
                continue
            meshes.append(mesh)
        except Exception:
            continue
    if not meshes:
        raise RuntimeError("pieces could not be read")
    merged = trimesh.util.concatenate(meshes)
    _base().mkdir(parents=True, exist_ok=True)
    merged.export(str(out))
    bounds = [float(x) for x in merged.bounds.flatten()]
    meta = {
        "layer": layer,
        "pieces": len(meshes),
        "vertices": int(len(merged.vertices)),
        "faces": int(len(merged.faces)),
        "size_mb": round(out.stat().st_size / 1048576.0, 2),
        "bbox": [round(x, 3) for x in bounds],
        "height_m": round(bounds[4] - bounds[1], 3),
        "licence": LICENCE,
        "attribution": ATTRIBUTION,
        "source": REPO,
    }
    meta_path(layer).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return out, meta


def build_all(force=False):
    out = {}
    for layer in LAYERS:
        try:
            _, meta = build(layer, force=force)
            out[layer] = meta
        except Exception as exc:  # keep going; a missing layer must not break the page
            out[layer] = {"error": str(exc)[:200]}
    return out

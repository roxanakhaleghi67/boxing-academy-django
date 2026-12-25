"""Build one athlete's body mesh with NAVER Anny (Apache-2.0, runs locally).

Run as a short-lived subprocess so the PyTorch model is unloaded right after:
    python anny_worker.py <input.json>

Input keys: height_cm, weight_kg, sex, age, ffmi, waist_cm,
            out_glb, out_json
Output: a binary glTF (y-up, metres, feet on the ground) plus a JSON with
joint positions (for injury markers / skeleton layer) and the solved stats.
"""
import json
import struct
import sys

import numpy as np
import torch
import anny
from anny import Anthropometry


def clamp(v, a, b):
    return max(a, min(b, v))


def write_glb(path, verts, faces):
    pos = np.ascontiguousarray(verts, dtype=np.float32).tobytes()
    idx = np.ascontiguousarray(faces.reshape(-1), dtype=np.uint32).tobytes()
    n = int(len(verts))
    gltf = {
        "asset": {"version": "2.0", "generator": "anny-worker"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "anny_body"}],
        "meshes": [{"name": "anny_body", "primitives": [{
            "attributes": {"POSITION": 0}, "indices": 1, "material": 0, "mode": 4}]}],
        "materials": [{"name": "body", "doubleSided": True, "pbrMetallicRoughness": {
            "baseColorFactor": [0.85, 0.85, 0.85, 1], "metallicFactor": 0, "roughnessFactor": 0.6}}],
        "buffers": [{"byteLength": len(pos) + len(idx)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos), "byteLength": len(idx), "target": 34963},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": n, "type": "VEC3",
             "min": [float(x) for x in verts.min(0)], "max": [float(x) for x in verts.max(0)]},
            {"bufferView": 1, "componentType": 5125, "count": int(faces.size), "type": "SCALAR"},
        ],
    }
    js = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    blob = pos + idx
    blob += b"\x00" * ((4 - len(blob) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON"))
        f.write(js)
        f.write(struct.pack("<I4s", len(blob), b"BIN\x00"))
        f.write(blob)


def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    model = anny.Anny(local_changes="default")
    anth = Anthropometry(model)
    pose = torch.eye(4)[None, None].repeat(1, model.bone_count, 1, 1)
    labels = list(model.phenotype_labels)

    male = cfg.get("sex") != "female"
    years = clamp(float(cfg.get("age") or 30), 10, 70)
    age_p = (0.333 + (years - 10) / 15.0 * 0.334) if years < 25 else (0.667 + (years - 25) / 45.0 * 0.333)
    ffmi = float(cfg.get("ffmi") or 19.5)
    ph = {k: 0.5 for k in labels}
    ph["gender"] = 0.0 if male else 1.0
    ph["age"] = age_p
    ph["muscle"] = clamp((ffmi - 15.0) / 9.0, 0.05, 1.0)
    ph["proportions"] = 0.5
    lc = {}

    def run():
        out = model(pose_parameters=pose, phenotype_kwargs=ph, local_changes_kwargs=lc)
        m = anth(out["rest_vertices"])
        return out, float(m["height"][0]) * 100.0, float(m["mass"][0]), float(m["waist_circumference"][0]) * 100.0

    def bisect(setter, getter, target, lo, hi, iters=12):
        for _ in range(iters):
            mid = (lo + hi) / 2.0
            setter(mid)
            _, h, mass, waist = run()
            if getter(h, mass, waist) < target:
                lo = mid
            else:
                hi = mid
        setter((lo + hi) / 2.0)

    # 1) height phenotype -> target height in cm
    bisect(lambda v: ph.__setitem__("height", v), lambda h, m, w: h, float(cfg["height_cm"]), 0.0, 1.0)
    target_mass = float(cfg["weight_kg"])
    waist_target = float(cfg.get("waist_cm") or 0)

    def solve_mass():
        ph["weight"] = 1.0
        _, _, max_mass, _ = run()
        if max_mass > target_mass:
            bisect(lambda v: ph.__setitem__("weight", v), lambda h, m, w: m, target_mass, 0.0, 1.0)

    def solve_waist():
        if waist_target > 30:
            bisect(lambda v: lc.__setitem__("measure-waist-circ-incr", v),
                   lambda h, m, w: w, waist_target, -1.0, 1.0, iters=9)

    # 2) weight <-> waist interact, so alternate a few times
    solve_mass()
    solve_waist()
    solve_mass()
    solve_waist()
    solve_mass()

    out, h_cm, mass_kg, waist_cm = run()
    verts = out["vertices"][0].detach().cpu().numpy().astype(np.float32)
    faces = model.faces
    faces = (faces.detach().cpu().numpy() if torch.is_tensor(faces) else np.asarray(faces)).astype(np.uint32)
    heads = out["rest_bone_heads"][0].detach().cpu().numpy().astype(np.float32)

    # Anny is z-up; glTF/three.js is y-up: (x, y, z) -> (x, z, -y)
    def to_gl(v):
        return np.stack([v[..., 0], v[..., 2], -v[..., 1]], axis=-1)

    verts = to_gl(verts)
    heads = to_gl(heads)
    minv, maxv = verts.min(0), verts.max(0)
    target_h = float(cfg["height_cm"]) / 100.0
    cur_h = float(maxv[1] - minv[1])
    k = (target_h / cur_h) if cur_h > 0.5 else 1.0
    shift = np.array([(minv[0] + maxv[0]) / 2.0, minv[1], (minv[2] + maxv[2]) / 2.0], dtype=np.float32)
    verts = (verts - shift) * k
    heads = (heads - shift) * k

    write_glb(cfg["out_glb"], verts, faces)

    meta = {
        "stats": {
            "height_cm": round(h_cm, 1), "mass_kg": round(mass_kg, 1),
            "waist_cm": round(waist_cm, 1), "scale": round(float(k), 4),
            "phenotype": {key: round(float(val), 3) for key, val in ph.items()},
            "local": {key: round(float(val), 3) for key, val in lc.items()},
            "verts": int(len(verts)), "faces": int(len(faces)),
        },
        "joints": [
            {"n": name, "p": int(parent), "x": float(heads[i][0]),
             "y": float(heads[i][1]), "z": float(heads[i][2])}
            for i, (name, parent) in enumerate(zip(model.bone_labels, model.bone_parents))
        ],
    }
    with open(cfg["out_json"], "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)


if __name__ == "__main__":
    main()

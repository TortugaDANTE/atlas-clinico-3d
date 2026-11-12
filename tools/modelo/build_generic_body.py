#!/usr/bin/env python3
"""Build the generic full-body example GLBs from official BodyParts3D 4.0 99% OBJ meshes.

Source (do not commit the raw archive):
  https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
  License (official lic.html, updated 2025-02-27): CC BY 4.0
  Required attribution:
    BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International

Inputs (private, outside the repo):
  /workspace/_private_bp3d/{partof_obj,isa_obj,partof_element_parts.txt,isa_element_parts.txt,
                            partof_parts_list_e.txt,isa_parts_list_e.txt}

Outputs (in the repo worktree):
  assets/generic_abdomen.glb
  assets/generic_abdomen_ar.glb
  tools/modelo/build_report.json
  tools/modelo/anchors.json

The GLB is in millimetres, patient axes x=left, y=cranial, z=anterior, origin at mid-abdomen
so the existing abdomen-focused camera still looks at the viscera. AR GLB is the same
geometry in metres, without shell layers (piel, pared_abdominal).
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(os.environ.get("REPO_ROOT") or Path(__file__).resolve().parents[2])
BP3D = Path(os.environ.get("BP3D_DIR") or "/workspace/_private_bp3d")
PARTOF_OBJ = BP3D / "partof_obj"
ISA_OBJ = BP3D / "isa_obj"
OUT_GLB = ROOT / "assets" / "generic_abdomen.glb"
OUT_AR = ROOT / "assets" / "generic_abdomen_ar.glb"
REPORT = ROOT / "tools" / "modelo" / "build_report.json"
ANCHORS = ROOT / "tools" / "modelo" / "anchors.json"

# Face budgets chosen so the desktop + AR pair stays near or under ~15 MB
# without Draco (the viewer has no DRACOLoader).
ORGANS = [
    # id, label, FMA concepts, face target, source preference
    ("piel", "Piel y contorno corporal", ["FMA7163"], 35000, "partof"),
    ("pared_abdominal", "Pared abdominal (músculo)", ["FMA78435"], 12000, "partof"),
    ("musculos", "Psoas y musculatura corporal", [
        "FMA22342", "FMA22343",  # psoas major R/L
        "FMA13295",              # diaphragm
        "FMA13373", "FMA13374",  # pectoralis major R/L
        "FMA22328", "FMA22329",  # gluteus maximus R/L
        "FMA13408", "FMA13409",  # sternocleidomastoid R/L
        "FMA22354", "FMA22355",  # sartorius R/L
        "FMA22358", "FMA22359",  # semitendinosus R/L
        "FMA22544", "FMA22545",  # tibialis anterior R/L
        "FMA22558", "FMA22559",  # soleus R/L
        "FMA32544", "FMA32545",  # supraspinatus R/L
        "FMA37684", "FMA37685", "FMA37686", "FMA37687",  # biceps brachii heads
        "FMA37695", "FMA37696", "FMA37697", "FMA37698", "FMA37699", "FMA37700",  # triceps heads
        "FMA45888", "FMA45889", "FMA45891", "FMA45892",  # biceps femoris heads
        "FMA45957", "FMA45958", "FMA45960", "FMA45961",  # gastrocnemius heads
        "FMA32529",  # zone of trapezius (if present)
        "FMA34676",  # zone of deltoid
    ], 40000, "either"),
    ("columna", "Columna vertebral", ["FMA13478"], 22000, "partof"),
    ("costillas", "Caja torácica (costillas y esternón)", ["FMA7480"], 18000, "partof"),
    ("pelvis", "Pelvis ósea", ["FMA16580"], 14000, "partof"),
    ("craneo", "Cráneo y mandíbula", ["FMA46565", "FMA52748"], 18000, "partof"),
    ("miembros", "Huesos de miembros y cinturas", [
        "FMA23130", "FMA23131",  # humerus
        "FMA23464", "FMA23465", "FMA23467", "FMA23468",  # radius, ulna
        "FMA13322", "FMA13323", "FMA13395", "FMA13396",  # clavicle, scapula
        "FMA9713", "FMA9714",  # hands
        "FMA24474", "FMA24475", "FMA24477", "FMA24478", "FMA24480", "FMA24481",
        "FMA24486", "FMA24487",  # femur, tibia, fibula, patella
        "FMA11343", "FMA11344",  # feet
    ], 35000, "partof"),
    ("rinon_derecho", "Riñón derecho", ["FMA7204"], 8000, "partof"),
    ("rinon_izquierdo", "Riñón izquierdo", ["FMA7205"], 8000, "partof"),
    ("ureteres", "Uréteres", ["FMA15571", "FMA15572"], 4000, "partof"),
    ("vejiga", "Vejiga urinaria", ["FMA15900"], 4000, "partof"),
    ("prostata", "Próstata", ["FMA9600"], 3000, "partof"),
    ("aorta", "Aorta", ["FMA3734"], 12000, "partof"),
    ("vena_cava", "Vena cava (inferior y superior)", ["FMA10951", "FMA4720"], 8000, "partof"),
    ("higado", "Hígado", ["FMA7197"], 28000, "partof"),
    ("vesicula", "Vesícula biliar", ["FMA7202"], 2500, "partof"),
    ("bazo", "Bazo", ["FMA7196"], 8000, "isa"),
    ("estomago", "Estómago", ["FMA7148"], 10000, "partof"),
    ("pancreas", "Páncreas", ["FMA7198"], 8000, "partof"),
    ("colon", "Intestino grueso", ["FMA7201"], 20000, "partof"),
    ("intestino_delgado", "Intestino delgado", ["FMA7200"], 28000, "partof"),
    ("esofago", "Esófago", ["FMA7131"], 3000, "partof"),
    ("corazon", "Corazón", ["FMA7088"], 18000, "partof"),
    ("pulmon_derecho", "Pulmón derecho", ["FMA7309"], 22000, "partof"),
    ("pulmon_izquierdo", "Pulmón izquierdo", ["FMA7310"], 22000, "partof"),
    ("encefalo", "Encéfalo", ["FMA50801"], 15000, "partof"),
]

SHELL_IDS = {"piel", "pared_abdominal"}

# Approximate anatomical colours baked as vertex colours (viewer also applies case colours).
COLORS = {
    "piel": (217, 169, 143, 255),
    "pared_abdominal": (168, 90, 78, 255),
    "musculos": (142, 47, 43, 255),
    "columna": (230, 220, 195, 255),
    "costillas": (230, 220, 195, 255),
    "pelvis": (230, 220, 195, 255),
    "craneo": (236, 228, 210, 255),
    "miembros": (230, 220, 195, 255),
    "rinon_derecho": (138, 59, 48, 255),
    "rinon_izquierdo": (138, 59, 48, 255),
    "ureteres": (214, 186, 150, 255),
    "vejiga": (196, 176, 130, 255),
    "prostata": (176, 120, 130, 255),
    "aorta": (180, 50, 55, 255),
    "vena_cava": (70, 100, 170, 255),
    "higado": (130, 55, 45, 255),
    "vesicula": (80, 130, 80, 255),
    "bazo": (140, 50, 60, 255),
    "estomago": (196, 130, 110, 255),
    "pancreas": (214, 186, 140, 255),
    "colon": (196, 150, 90, 255),
    "intestino_delgado": (210, 150, 120, 255),
    "esofago": (180, 110, 110, 255),
    "corazon": (170, 45, 55, 255),
    "pulmon_derecho": (180, 120, 130, 255),
    "pulmon_izquierdo": (180, 120, 130, 255),
    "encefalo": (230, 200, 180, 255),
}


def load_parts_index():
    """concept id -> name, and name -> concept id, plus concept -> [FJ] from both trees."""
    names = {}
    by_name = {}
    for fn in ("partof_parts_list_e.txt", "isa_parts_list_e.txt"):
        for line in (BP3D / fn).read_text().splitlines()[1:]:
            a = line.split("\t")
            if len(a) >= 3:
                names[a[0]] = a[2]
                by_name.setdefault(a[2].lower(), a[0])
    elements = {"partof": defaultdict(list), "isa": defaultdict(list)}
    for key, fn in (("partof", "partof_element_parts.txt"), ("isa", "isa_element_parts.txt")):
        for line in (BP3D / fn).read_text().splitlines()[1:]:
            a = line.split("\t")
            if len(a) >= 3:
                elements[key][a[0]].append(a[2])
    return names, by_name, elements


def resolve_fma(token: str, names, by_name) -> str | None:
    if token.startswith("FMA") and token in names:
        return token
    return by_name.get(token.lower())


def find_obj(fj: str) -> Path | None:
    for folder in (PARTOF_OBJ, ISA_OBJ):
        for name in (f"{fj}.obj", f"{fj}M.obj"):
            p = folder / name
            if p.exists():
                return p
    return None


def load_obj(path: Path) -> trimesh.Trimesh | None:
    m = trimesh.load(path, force="mesh", process=False, maintain_order=False)
    if isinstance(m, trimesh.Scene):
        geoms = [g for g in m.dump() if isinstance(g, trimesh.Trimesh) and len(g.faces)]
        if not geoms:
            return None
        m = trimesh.util.concatenate(geoms)
    if not isinstance(m, trimesh.Trimesh) or len(m.faces) == 0:
        return None
    return m


def merge_fjs(fjs: list[str]) -> tuple[trimesh.Trimesh | None, list[str], list[str]]:
    meshes, used, missing = [], [], []
    seen = set()
    for fj in fjs:
        if fj in seen:
            continue
        seen.add(fj)
        path = find_obj(fj)
        if not path:
            missing.append(fj)
            continue
        m = load_obj(path)
        if m is None:
            missing.append(fj)
            continue
        meshes.append(m)
        used.append(fj)
    if not meshes:
        return None, used, missing
    mesh = meshes[0] if len(meshes) == 1 else trimesh.util.concatenate(meshes)
    try:
        mesh.process(validate=False)
    except Exception:
        pass
    return mesh, used, missing


def elements_for(fmas: list[str], prefer: str, elements) -> list[str]:
    fjs = []
    order = ("partof", "isa") if prefer != "isa" else ("isa", "partof")
    if prefer == "either":
        order = ("partof", "isa")
    for fma in fmas:
        got = []
        if prefer == "either":
            got = elements["partof"].get(fma) or elements["isa"].get(fma) or []
        else:
            for src in order:
                if elements[src].get(fma):
                    got = elements[src][fma]
                    break
        fjs.extend(got)
    # unique, stable
    out, seen = [], set()
    for fj in fjs:
        if fj not in seen:
            seen.add(fj)
            out.append(fj)
    return out


def decimate(mesh: trimesh.Trimesh, target: int) -> trimesh.Trimesh:
    if target <= 0 or len(mesh.faces) <= target:
        return mesh
    try:
        out = mesh.simplify_quadric_decimation(face_count=int(target))
        if out is not None and len(out.faces) > 0:
            return out
    except Exception as e:
        print(f"  warn: simplify failed ({e}); keeping {len(mesh.faces)} faces")
    return mesh


def paint(mesh: trimesh.Trimesh, rgba) -> None:
    rgba = np.array(rgba, dtype=np.uint8)
    mesh.visual = trimesh.visual.ColorVisuals(mesh, vertex_colors=np.tile(rgba, (len(mesh.vertices), 1)))


def orthonormal_basis(left, cran, ant_hint):
    # Cranial first so the midline (mid-kidneys -> skull) stays on +Y and the
    # head is not pushed sideways by a kidney-to-kidney vector that is not
    # perfectly horizontal.
    y = cran / (np.linalg.norm(cran) + 1e-12)
    x = left - y * y.dot(left)
    xn = np.linalg.norm(x)
    if xn < 1e-8:
        tmp = np.array([1.0, 0, 0]) if abs(y[0]) < 0.9 else np.array([0, 0, 1.0])
        x = tmp - y * y.dot(tmp)
        xn = np.linalg.norm(x)
    x = x / xn
    z = np.cross(x, y)
    z = z / (np.linalg.norm(z) + 1e-12)
    if ant_hint.dot(z) < 0:
        z = -z
        x = -x  # keep right-handed: if z flips, flip x so x×y still = z
    return np.column_stack([x, y, z])  # columns: raw direction of new X,Y,Z


def apply_frame(mesh: trimesh.Trimesh, R, origin) -> trimesh.Trimesh:
    # p_new = R.T @ (p_raw - origin)
    v = (mesh.vertices - origin) @ R
    mesh = mesh.copy()
    mesh.vertices = v
    return mesh


def surface_point(mesh: trimesh.Trimesh, prefer, inward=3.0):
    """Vertex closest to `prefer`, then pull slightly toward the centroid."""
    v = np.asarray(mesh.vertices)
    d = np.linalg.norm(v - np.asarray(prefer), axis=1)
    i = int(np.argmin(d))
    p = v[i]
    c = np.asarray(mesh.centroid)
    n = c - p
    ln = np.linalg.norm(n)
    if ln > 1e-6:
        p = p + n / ln * inward
    return [round(float(x), 2) for x in p]


def region_point(mesh, pred, inward=3.0):
    v = np.asarray(mesh.vertices)
    mask = pred(v)
    if not np.any(mask):
        return surface_point(mesh, mesh.centroid, inward)
    sub = v[mask]
    # take the median of the region, then nearest vertex
    target = np.median(sub, axis=0)
    return surface_point(mesh, target, inward)


def main():
    t0 = time.time()
    names, by_name, elements = load_parts_index()
    print(f"indexes: {len(names)} concepts")

    # Resolve FMA tokens
    planned = []
    for oid, label, tokens, faces, prefer in ORGANS:
        fmas = []
        for tok in tokens:
            fma = resolve_fma(tok, names, by_name)
            if fma:
                fmas.append(fma)
            else:
                print(f"  unresolved token {tok} for {oid}")
        # unique
        uf, seen = [], set()
        for f in fmas:
            if f not in seen:
                seen.add(f)
                uf.append(f)
        fjs = elements_for(uf, prefer, elements)
        planned.append({"id": oid, "label": label, "fmas": uf, "fjs": fjs, "faces": faces, "prefer": prefer})
        print(f"  map {oid}: {len(uf)} FMA, {len(fjs)} FJ  ({', '.join(names.get(f,f) for f in uf)})")

    # Load landmarks for orientation: kidneys, skull, heart (or sternum / rib cage)
    def mesh_for_fma_name(name, prefer="partof"):
        fma = resolve_fma(name, names, by_name)
        if not fma:
            return None
        fjs = elements_for([fma], prefer, elements)
        m, used, miss = merge_fjs(fjs)
        return m

    rk = mesh_for_fma_name("right kidney")
    lk = mesh_for_fma_name("left kidney")
    skull = mesh_for_fma_name("skull")
    heart = mesh_for_fma_name("heart")
    if rk is None or lk is None or skull is None:
        sys.exit("missing landmark organs (kidneys/skull)")
    rk_c, lk_c = np.asarray(rk.centroid), np.asarray(lk.centroid)
    sk_c = np.asarray(skull.centroid)
    mid_k = (rk_c + lk_c) / 2
    # left direction: left kidney minus right kidney
    left = lk_c - rk_c
    cran = sk_c - mid_k
    if heart is not None:
        ant_hint = np.asarray(heart.centroid) - mid_k
        # remove cranial component so hint is more anterior
        ant_hint = ant_hint - cran * (ant_hint.dot(cran) / (cran.dot(cran) + 1e-12))
    else:
        ant_hint = np.cross(left, cran)
    R = orthonormal_basis(left, cran, ant_hint)
    print("raw landmarks mm:")
    print("  right kidney", rk_c)
    print("  left kidney ", lk_c)
    print("  skull       ", sk_c)
    if heart is not None:
        print("  heart       ", heart.centroid)
    print("basis columns (raw dirs of +X left, +Y cran, +Z ant):\n", R)

    # Origin: mid-abdomen (kidney midpoint), after rotation, XZ at midline, Y at kidney height
    mid_new = (mid_k)  # we'll subtract mid_k then rotate; origin is mid_k
    origin = mid_k

    # Build every organ
    built = {}
    report_organs = []
    for item in planned:
        oid = item["id"]
        print(f"building {oid} ({len(item['fjs'])} meshes, target {item['faces']} faces)...")
        t1 = time.time()
        mesh, used, missing = merge_fjs(item["fjs"])
        if mesh is None:
            print(f"  SKIP {oid}: no meshes (missing {missing})")
            report_organs.append({**item, "status": "missing", "used": used, "missing": missing})
            continue
        mesh = apply_frame(mesh, R, origin)
        n0 = int(len(mesh.faces))
        mesh = decimate(mesh, item["faces"])
        try:
            mesh.remove_degenerate_faces()
            mesh.remove_unreferenced_vertices()
            mesh.fix_normals()
        except Exception:
            pass
        paint(mesh, COLORS.get(oid, (200, 200, 200, 255)))
        # name the geometry
        mesh.metadata["name"] = oid
        built[oid] = mesh
        b = mesh.bounds
        rec = {
            "id": oid,
            "status": "ok",
            "fmas": item["fmas"],
            "fma_names": [names.get(f, f) for f in item["fmas"]],
            "n_fj": len(used),
            "used_fj_sample": used[:8],
            "missing_fj": missing,
            "faces_before": n0,
            "faces_after": int(len(mesh.faces)),
            "verts": int(len(mesh.vertices)),
            "centroid_mm": [round(float(x), 2) for x in mesh.centroid],
            "bounds_mm": [[round(float(x), 1) for x in b[0]], [round(float(x), 1) for x in b[1]]],
            "seconds": round(time.time() - t1, 2),
        }
        report_organs.append(rec)
        print(f"  {oid}: {n0} -> {rec['faces_after']} faces, centroid {rec['centroid_mm']}, {rec['seconds']}s")

    if "rinon_derecho" not in built or "rinon_izquierdo" not in built:
        sys.exit("kidneys failed; aborting")

    # Sanity: left kidney should have +X, skull +Y, heart +Z vs spine
    lk_n = np.asarray(built["rinon_izquierdo"].centroid)
    rk_n = np.asarray(built["rinon_derecho"].centroid)
    print("sanity: left kidney X (want +)", lk_n, "right kidney X (want -)", rk_n)
    if "craneo" in built:
        print("sanity: skull Y (want +)", built["craneo"].centroid)
    if "corazon" in built and "columna" in built:
        print("sanity: heart Z vs spine Z (heart should be more +Z)",
              built["corazon"].centroid, built["columna"].centroid)

    # Flip safety (should already be handled by basis)
    if lk_n[0] < rk_n[0]:
        print("WARNING: left kidney is not on +X; flipping X")
        for m in built.values():
            m.vertices[:, 0] *= -1
            try:
                m.fix_normals()
            except Exception:
                pass
        # also flip Z to keep right-handed? If we only flip X we become left-handed.
        # Flip Z as well to restore RH: x'=-x, z'=-z, y same.
        for m in built.values():
            m.vertices[:, 2] *= -1
            try:
                m.fix_normals()
            except Exception:
                pass

    # Finding anchors on the new organs
    anchors = {}
    if "rinon_derecho" in built:
        rk = built["rinon_derecho"]
        v = np.asarray(rk.vertices)
        # inferior calyx region: lowest Y, slightly posterior (smaller Z), mid-lateral
        anchors["H1"] = region_point(rk, lambda p: (p[:, 1] < np.percentile(v[:, 1], 30)) & (p[:, 2] < np.percentile(v[:, 2], 55)), 4.0)
        anchors["H2"] = region_point(rk, lambda p: (p[:, 1] < np.percentile(v[:, 1], 25)) & (p[:, 0] < np.percentile(v[:, 0], 40)), 4.0)
    if "rinon_izquierdo" in built:
        lk = built["rinon_izquierdo"]
        v = np.asarray(lk.vertices)
        anchors["H3"] = region_point(lk, lambda p: p[:, 1] < np.percentile(v[:, 1], 30), 4.0)
    if "intestino_delgado" in built:
        sm = built["intestino_delgado"]
        v = np.asarray(sm.vertices)
        anchors["H4"] = region_point(sm, lambda p: (np.abs(p[:, 0]) < 40) & (p[:, 2] > np.percentile(v[:, 2], 60)), 2.0)
    if "pared_abdominal" in built:
        w = built["pared_abdominal"]
        v = np.asarray(w.vertices)
        # right flank (patient right = -X), mid height
        anchors["H5"] = region_point(w, lambda p: (p[:, 0] < np.percentile(v[:, 0], 20)) & (np.abs(p[:, 1]) < 80), 2.0)
    elif "piel" in built:
        anchors["H5"] = region_point(built["piel"], lambda p: p[:, 0] < -80, 6.0)
    if "piel" in built:
        sk = built["piel"]
        v = np.asarray(sk.vertices)
        # subcutaneous, right flank, mid-abdomen
        anchors["H6"] = region_point(sk, lambda p: (p[:, 0] < np.percentile(v[:, 0], 15)) & (np.abs(p[:, 1]) < 60) & (p[:, 2] > 0), 6.0)
    if "costillas" in built:
        rb = built["costillas"]
        v = np.asarray(rb.vertices)
        # inferior right rib tip: low Y, patient right (-X), lateral
        anchors["H7"] = region_point(rb, lambda p: (p[:, 1] < np.percentile(v[:, 1], 15)) & (p[:, 0] < np.percentile(v[:, 0], 20)), 2.0)

    # View / floor from skin (or all bones)
    ref = built.get("piel") or next(iter(built.values()))
    bb = ref.bounds
    # union bounds
    mins = np.min([m.bounds[0] for m in built.values()], axis=0)
    maxs = np.max([m.bounds[1] for m in built.values()], axis=0)
    floor_y = float(mins[1]) - 8.0
    # abdomen-focused fit: ~ kidney height ± ~300 mm, width of thorax
    view = {
        "target": [0.0, 0.0, 0.0],
        "pos": [210.0, 80.0, 980.0],
        "fit_h_mm": 700,
        "fit_w_mm": 520,
        "max_distance": 4200,
        "camera_far": 8000,
        "floor_y": round(floor_y, 1),
        "floor_size": 1800,
    }
    # slice frame covering the full body but initialized at mid-abdomen
    pad = 20
    slice_frame = {
        "axial": {
            "u": [round(float(mins[0]) - pad), round(float(maxs[0]) + pad)],
            "v": [round(-(float(maxs[2]) + pad)), round(-(float(mins[2]) - pad))],
            "range": [round(float(mins[1]) - pad), round(float(maxs[1]) + pad)],
            "init": 0,
        },
        "coronal": {
            "u": [round(float(mins[0]) - pad), round(float(maxs[0]) + pad)],
            "v": [round(-(float(maxs[1]) + pad)), round(-(float(mins[1]) - pad))],
            "range": [round(float(mins[2]) - pad), round(float(maxs[2]) + pad)],
            "init": 0,
        },
        "sagital": {
            "u": [round(-(float(maxs[2]) + pad)), round(-(float(mins[2]) - pad))],
            "v": [round(-(float(maxs[1]) + pad)), round(-(float(mins[1]) - pad))],
            "range": [round(float(mins[0]) - pad), round(float(maxs[0]) + pad)],
            "init": 0,
        },
    }

    # Explode vectors: from origin through centroid, magnitude by organ
    explode = {}
    MAG = {
        "piel": 0, "pared_abdominal": 0,
        "musculos": 80, "columna": 110, "costillas": 90, "pelvis": 90,
        "craneo": 80, "miembros": 70, "encefalo": 50,
        "rinon_derecho": 140, "rinon_izquierdo": 140, "ureteres": 70,
        "vejiga": 90, "prostata": 80,
        "aorta": 60, "vena_cava": 60,
        "higado": 150, "vesicula": 140, "bazo": 140, "estomago": 130,
        "pancreas": 90, "colon": 120, "intestino_delgado": 140, "esofago": 50,
        "corazon": 80, "pulmon_derecho": 110, "pulmon_izquierdo": 110,
    }
    for oid, mesh in built.items():
        c = np.asarray(mesh.centroid)
        n = np.linalg.norm(c)
        if MAG.get(oid, 80) == 0 or n < 1:
            explode[oid] = [0, 0, 0]
        else:
            vec = (c / n) * MAG.get(oid, 80)
            explode[oid] = [int(round(x)) for x in vec]

    # Export desktop GLB
    def scene_of(ids, scale=1.0):
        sc = trimesh.Scene()
        for oid in ids:
            m = built[oid].copy()
            if scale != 1.0:
                m.apply_scale(scale)
            # ensure a name
            m.metadata["name"] = oid
            sc.add_geometry(m, node_name=oid, geom_name=oid)
        return sc

    order = [o["id"] for o in planned if o["id"] in built]
    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    scene = scene_of(order, 1.0)
    scene.export(OUT_GLB)
    # AR: metres, no shells
    ar_ids = [i for i in order if i not in SHELL_IDS]
    scene_ar = scene_of(ar_ids, 0.001)
    scene_ar.export(OUT_AR)

    def glb_nodes(path):
        from pygltflib import GLTF2
        g = GLTF2().load(str(path))
        nodes = []
        for n in (g.nodes or []):
            nodes.append(n.name)
        return nodes

    nodes = glb_nodes(OUT_GLB)
    nodes_ar = glb_nodes(OUT_AR)
    print("desktop nodes:", nodes)
    print("AR nodes:", nodes_ar)
    missing_nodes = [i for i in order if i not in nodes]
    if missing_nodes:
        print("WARNING missing node names in GLB:", missing_nodes)

    size_d = OUT_GLB.stat().st_size
    size_a = OUT_AR.stat().st_size
    print(f"wrote {OUT_GLB} {size_d/1e6:.2f} MB")
    print(f"wrote {OUT_AR} {size_a/1e6:.2f} MB  total {(size_d+size_a)/1e6:.2f} MB")

    report = {
        "source": "BodyParts3D 4.0 (99% reduced OBJ), Database Center for Life Science",
        "source_url": "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International",
        "license_page_updated": "2025-02-27",
        "units": "mm (AR: m)",
        "axes": "x=izquierda del paciente, y=craneal, z=anterior",
        "origin": "midpoint of left and right kidneys after orientation",
        "files": {
            "desktop": {"path": str(OUT_GLB.relative_to(ROOT)), "bytes": size_d, "mb": round(size_d / 1e6, 2), "nodes": nodes},
            "ar": {"path": str(OUT_AR.relative_to(ROOT)), "bytes": size_a, "mb": round(size_a / 1e6, 2), "nodes": nodes_ar},
        },
        "bounds_mm": {"min": [round(float(x), 1) for x in mins], "max": [round(float(x), 1) for x in maxs]},
        "organs": report_organs,
        "anchors": anchors,
        "explode_mm": explode,
        "view": view,
        "slice": slice_frame,
        "seconds": round(time.time() - t0, 1),
        "gaps": [
            "No renal pelvis/calyx meshes in BodyParts3D 4.0 99%; colector_* layers omitted rather than invented.",
            "No visceral adipose mesh; grasa_visceral omitted.",
        ],
    }
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    ANCHORS.write_text(json.dumps({"anchors": anchors, "explode_mm": explode, "view": view, "slice": slice_frame, "present": order}, indent=2))
    print("report", REPORT, "elapsed", report["seconds"], "s")
    if size_d + size_a > 16_000_000:
        print("WARNING: combined size exceeds 15 MB target; consider tighter decimation")
    return 0


if __name__ == "__main__":
    sys.exit(main())

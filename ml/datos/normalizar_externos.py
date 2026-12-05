#!/usr/bin/env python3
"""
Normalizar datasets externos a formato comun (solo lectura de originales).
- MRL -> data/external_derived/mrl/manifest_clasificacion.jsonl (recorte + OPEN/CLOSED + sujeto + condiciones)
- WFLW (json mmpose) -> data/external_derived/wflw/manifest_localizacion.jsonl
  (caja ocular derivada de landmarks 60-67/68-75 + bbox rostro; images_missing=True si no hay JPG)
No inventa PARTIAL. No mezcla conjuntos. No entrena.
"""
import os
import sys
import json
import argparse
from glob import glob

DERIVED = "data/external_derived"
RAW = "data/external_raw"


def norm_mrl():
    root = os.path.join(RAW, "mrl", "mrlEyes_2018_01")
    out = os.path.join(DERIVED, "mrl")
    os.makedirs(out, exist_ok=True)
    files = sorted(glob(os.path.join(root, "**", "*.png"), recursive=True))
    n = 0
    with open(os.path.join(out, "manifest_clasificacion.jsonl"), "w", encoding="utf-8") as f:
        for fp in files:
            p = os.path.splitext(os.path.basename(fp))[0].split("_")
            if len(p) < 8:
                continue
            subj, img_id, gender, glasses, state, refl, light, sensor = p[:8]
            if state not in ("0", "1"):
                continue
            f.write(json.dumps({
                "id": os.path.splitext(os.path.basename(fp))[0],
                "crop_path": fp.replace("\\", "/"),
                "label": "CLOSED" if state == "0" else "OPEN",
                "subject": subj,
                "source": "mrl",
                "modality": "IR-grayscale",
                "conditions": {"glasses": glasses == "1", "reflections": int(refl),
                               "lighting_good": light == "1", "sensor": sensor,
                               "gender": gender},
                "note": "Recorte ocular original del dataset; sin PARTIAL.",
            }, ensure_ascii=False) + "\n")
            n += 1
    print(f"[OK] mrl clasificacion: {n} registros")


def _eye_bbox(kps, idx):
    xs = [kps[i * 3] for i in idx]
    ys = [kps[i * 3 + 1] for i in idx]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    return [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]


def norm_wflw():
    ann_dir = os.path.join(RAW, "wflw", "annotations")
    out = os.path.join(DERIVED, "wflw")
    os.makedirs(out, exist_ok=True)
    n = 0
    for jf in sorted(glob(os.path.join(ann_dir, "*.json"))):
        d = json.load(open(jf, encoding="utf-8"))
        imgs = {im["id"]: im["file_name"] for im in d.get("images", [])}
        with open(os.path.join(out, "manifest_localizacion_%s.jsonl" % os.path.splitext(os.path.basename(jf))[0].replace("face_landmarks_", "")), "w", encoding="utf-8") as f:
            for a in d.get("annotations", []):
                kps = a["keypoints"]
                f.write(json.dumps({
                    "image_ref": imgs.get(a["image_id"]),
                    "images_missing": True,
                    "face_bbox": [int(v) for v in a.get("bbox", [])],
                    "left_eye_box": _eye_bbox(kps, range(60, 68)),
                    "right_eye_box": _eye_bbox(kps, range(68, 76)),
                    "n_landmarks": 98,
                    "source": "wflw-mmpose-mirror",
                    "split_file": os.path.basename(jf),
                    "subject": None,
                    "note": "Cajas oculares = bbox de landmarks oficiales (60-67 izq, 68-75 der). Requiere JPG para entrenar.",
                }, ensure_ascii=False) + "\n")
                n += 1
    print(f"[OK] wflw localizacion: {n} registros (images_missing=True)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="all", choices=["all", "mrl", "wflw"])
    a = ap.parse_args()
    if a.dataset in ("all", "mrl"):
        norm_mrl()
    if a.dataset in ("all", "wflw"):
        norm_wflw()

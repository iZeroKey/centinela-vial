#!/usr/bin/env python3
"""
Inventario de datasets externos (solo lectura).
Soporta: MRL (zip oficial), WFLW (imagenes + anotaciones txt/mmpose json).
No modifica originales. Genera INVENTARIO.md + stats.json por dataset.
Uso:
  python ml/datos/inventariar_externos.py --dataset mrl
  python ml/datos/inventariar_externos.py --dataset wflw
  python ml/datos/inventariar_externos.py --dataset all
"""
import os
import sys
import json
import argparse
import statistics
from collections import Counter

from PIL import Image

RAW = "data/external_raw"


def inv_mrl(root):
    from glob import glob
    files = sorted(glob(os.path.join(root, "**", "*.png"), recursive=True)
                   + glob(os.path.join(root, "**", "*.jpg"), recursive=True))
    # Formato oficial: <subject>_<img>_<gender>_<glasses>_<state>_<refl>_<light>_<sensor>.ext
    states, glasses, lights, sensors, subjects, genders, refls = ([] for _ in range(7))
    sizes = []
    bad = 0
    for i, f in enumerate(files):
        if i % 97 == 0:
            try:
                sizes.append(Image.open(f).size)
            except Exception:
                bad += 1
        parts = os.path.splitext(os.path.basename(f))[0].split("_")
        if len(parts) >= 8:
            subjects.append(parts[0])
            genders.append(parts[2])
            glasses.append(parts[3])
            states.append(parts[4])
            refls.append(parts[5])
            lights.append(parts[6])
            sensors.append(parts[7])
    ws = sorted(s[0] for s in sizes)
    hs = sorted(s[1] for s in sizes)
    return {
        "dataset": "mrl",
        "n_imagenes": len(files),
        "ilegibles": bad,
        "dimensiones_unicas": sorted(set(sizes))[:10],
        "ancho_med": statistics.median(ws) if ws else None,
        "alto_med": statistics.median(hs) if hs else None,
        "sujetos_unicos": len(set(subjects)),
        "estados_ojo": dict(Counter(states)),
        "gafas": dict(Counter(glasses)),
        "iluminacion": dict(Counter(lights)),
        "sensores": dict(Counter(sensors)),
        "reflejos": dict(Counter(refls)),
        "modalidad": "infrarroja (grayscale) segun pagina oficial",
    }


def inv_wflw(root):
    from glob import glob
    imgs = sorted(glob(os.path.join(root, "**", "*.jpg"), recursive=True))
    sizes = []
    bad = 0
    for f in imgs[:2000]:
        try:
            sizes.append(Image.open(f).size)
        except Exception:
            bad += 1
    # Anotaciones: txt oficial (98 pts) o json mmpose
    ann_info = {}
    for pat in ("**/list_98pt_rect_attr_train.txt", "**/list_98pt_rect_attr_test.txt",
                "**/face_landmarks_wflw_train.json", "**/face_landmarks_wflw_test.json"):
        hits = glob(os.path.join(root, pat), recursive=True)
        for h in hits:
            if h.endswith(".txt"):
                with open(h, encoding="utf-8", errors="replace") as fh:
                    n = sum(1 for _ in fh)
                ann_info[os.path.basename(h)] = {"filas": n, "formato": "98 landmarks + bbox + atributos"}
            else:
                d = json.load(open(h, encoding="utf-8"))
                ann_info[os.path.basename(h)] = {"registros": len(d.get("annotations", d) if isinstance(d, dict) else d),
                                                "formato": "json estilo COCO (espejo mmpose)"}
    return {
        "dataset": "wflw",
        "n_imagenes": len(imgs),
        "muestra_dimensiones": sorted(set(sizes))[:10],
        "ilegibles_muestra": bad,
        "anotaciones": ann_info,
        "modalidad": "RGB in-the-wild",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="all", choices=["all", "mrl", "wflw"])
    a = ap.parse_args()
    targets = ["mrl", "wflw"] if a.dataset == "all" else [a.dataset]
    for ds in targets:
        root = os.path.join(RAW, ds)
        if not os.path.isdir(root):
            print(f"[OMITIDO] {ds}: sin carpeta en {root}")
            continue
        inv = inv_mrl(root) if ds == "mrl" else inv_wflw(root)
        with open(os.path.join(root, "stats.json"), "w", encoding="utf-8") as f:
            json.dump(inv, f, indent=2, ensure_ascii=False)
        with open(os.path.join(root, "INVENTARIO.md"), "w", encoding="utf-8") as f:
            f.write(f"# Inventario {ds}\n\n```json\n" + json.dumps(inv, indent=2, ensure_ascii=False) + "\n```\n")
        print(f"[OK] {ds}: {json.dumps({k: v for k, v in inv.items() if k in ('n_imagenes', 'sujetos_unicos', 'estados_ojo')}, ensure_ascii=False)}")


if __name__ == "__main__":
    main()

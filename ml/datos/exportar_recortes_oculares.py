#!/usr/bin/env python3
"""
Exportar recortes oculares anotados (solo lectura de originales).
Lee imagenes originales + JSONL, extrae left/right_eye_box con dimensiones
exactas (sin margenes, sin ampliacion), guarda en data/ocular_v2_derived/<ID>/.
No modifica fotos ni anotaciones originales. No entrena.
"""
import os
import sys
import json
import hashlib
import argparse
import datetime
import statistics

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAW_DIR = "data/ocular_v2_raw"
ANN_DIR = "data/ocular_v2_annotations"
DERIVED_BASE = "data/ocular_v2_derived"
VALID_LABELS = {"OPEN", "PARTIAL", "CLOSED", "UNKNOWN"}


def load_font(size=14):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except Exception:
        return ImageFont.load_default()


def parse_args():
    ap = argparse.ArgumentParser(description="Exportar recortes oculares (solo lectura de originales)")
    ap.add_argument("--session", default="20261008_204047")
    ap.add_argument("--id", default=None, help="ID de exportacion; por defecto exp_YYYYMMDD_HHMMSS")
    return ap.parse_args()


def main():
    args = parse_args()
    session = args.session
    exp_id = args.id or ("exp_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    out_dir = os.path.join(DERIVED_BASE, exp_id)
    crops_dir = os.path.join(out_dir, "crops")
    sheets_dir = os.path.join(out_dir, "contact_sheets")
    if os.path.exists(out_dir):
        print(f"[ERROR] Ya existe {out_dir}; elige otro --id para no sobrescribir.")
        sys.exit(1)
    os.makedirs(crops_dir, exist_ok=False)
    os.makedirs(sheets_dir, exist_ok=False)

    ann_path = os.path.join(ANN_DIR, f"annotations_{session}.jsonl")
    recs = [json.loads(l) for l in open(ann_path, encoding="utf-8") if l.strip()]
    # Procedencia: session_meta.json (condicion experimental por archivo)
    meta_cond = {}
    meta_res = {}
    meta_path = os.path.join(RAW_DIR, session, "session_meta.json")
    if os.path.isfile(meta_path):
        meta = json.load(open(meta_path, encoding="utf-8"))
        for im in meta.get("images", []):
            meta_cond[im.get("file")] = im.get("condition_registered")
            meta_res[im.get("file")] = im.get("resolution")

    manifest = []
    anomalies = []
    skipped_rejected = 0
    seen_hashes = {}
    dupes = []
    for r in recs:
        if r.get("status") == "rejected":
            skipped_rejected += 1
            continue
        img_rel = r.get("image_path_rel")
        fname = os.path.basename(img_rel)
        # Lectura real del JPG original (dimensiones efectivas)
        pil = Image.open(img_rel).convert("RGB")
        W, H = pil.size
        arr = cv2.imread(img_rel)
        if arr is None:
            anomalies.append({"image": r.get("image_id"), "tipo": "IMAGEN_NO_LEIDA"})
            continue
        # Discrepancia con metadatos del registro (solo informar)
        rr = r.get("resolution", {}) or {}
        if rr and (rr.get("width") != W or rr.get("height") != H):
            anomalies.append({"image": r.get("image_id"), "tipo": "RES_DISCREPANCIA_REGISTRO",
                              "registro": [rr.get("width"), rr.get("height")], "real": [W, H]})
        mr = meta_res.get(fname)
        if mr and (mr.get("width") != W or mr.get("height") != H):
            anomalies.append({"image": r.get("image_id"), "tipo": "RES_DISCREPANCIA_SESSION_META",
                              "session_meta": [mr.get("width"), mr.get("height")], "real": [W, H]})
        for eye, bkey, lkey in (("left", "left_eye_box", "left_label"),
                                ("right", "right_eye_box", "right_label")):
            box = r.get(bkey)
            label = r.get(lkey)
            if not box:
                anomalies.append({"image": r.get("image_id"), "ojo": eye, "tipo": "SIN_CAJA"})
                continue
            if not label:
                anomalies.append({"image": r.get("image_id"), "ojo": eye, "tipo": "ETIQUETA_AUSENTE"})
                continue
            if label not in VALID_LABELS:
                anomalies.append({"image": r.get("image_id"), "ojo": eye, "tipo": "ETIQUETA_INVALIDA", "valor": label})
                continue
            x, y, w, h = box
            if not all(isinstance(v, int) for v in box) or w <= 0 or h <= 0:
                anomalies.append({"image": r.get("image_id"), "ojo": eye, "tipo": "CAJA_VACIA", "box": box})
                continue
            if x < 0 or y < 0 or x + w > W or y + h > H:
                anomalies.append({"image": r.get("image_id"), "ojo": eye, "tipo": "CAJA_FUERA_LIMITES",
                                  "box": box, "real": [W, H]})
                continue
            crop = pil.crop((x, y, x + w, y + h))
            cw, ch = crop.size
            cid = "%s_%s_%s" % (os.path.splitext(fname)[0], eye, label.lower())
            cpath = os.path.join(crops_dir, cid + ".png")
            crop.save(cpath)
            # Duplicado exacto (hash del recorte exportado)
            hh = hashlib.md5(open(cpath, "rb").read()).hexdigest()
            if hh in seen_hashes:
                dupes.append({"crop": cid, "duplicado_de": seen_hashes[hh], "md5": hh[:12]})
            else:
                seen_hashes[hh] = cid
            fl = r.get("visibility_flags", {}) or {}
            manifest.append({
                "id": cid,
                "crop_path": os.path.relpath(cpath).replace("\\", "/"),
                "source_image": img_rel.replace("\\", "/"),
                "session": session,
                "eye": eye,
                "label_manual": label,
                "bbox_orig": [x, y, w, h],
                "crop_size": [cw, ch],
                "source_resolution_real": [W, H],
                "occluded": bool(fl.get("left_occluded" if eye == "left" else "right_occluded")),
                "blurry": bool(fl.get("left_blurry" if eye == "left" else "right_blurry")),
                "review_status": r.get("status"),
                "reviewed": bool(r.get("reviewed")),
                "participante": r.get("participante", "desconocido"),
                "secuencia": r.get("secuencia", "desconocida"),
                "gaze": {"left": r.get("gaze_left", "frente"), "right": r.get("gaze_right", "frente")},
                "motivo_inutil": r.get("motivo_inutil", ""),
                "desacuerdo": r.get("desacuerdo"),
                "origen_cajas": r.get("origen_cajas"),
                "n_revisiones": len(r.get("revisiones") or []),
                "condition_provenance": r.get("condition_registered") or meta_cond.get(fname),
                "condition_note": "Procedencia experimental; la etiqueta verdadera es label_manual.",
            })

    man_path = os.path.join(out_dir, "manifest.jsonl")
    with open(man_path, "w", encoding="utf-8") as f:
        for m in manifest:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")

    # Estadisticas
    from collections import Counter
    by_class_eye = Counter((m["label_manual"], m["eye"]) for m in manifest)
    by_class = Counter(m["label_manual"] for m in manifest)
    sizes = [(m["crop_size"][0], m["crop_size"][1]) for m in manifest]
    ws = sorted(s[0] for s in sizes)
    hs = sorted(s[1] for s in sizes)
    low_q = [m["id"] for m in manifest if m["blurry"] or m["occluded"]]
    stats = {
        "export_id": exp_id,
        "session": session,
        "total_crops": len(manifest),
        "por_clase": dict(by_class),
        "por_clase_y_ojo": {"%s/%s" % k: v for k, v in by_class_eye.items()},
        "ancho": {"min": min(ws), "mediana": statistics.median(ws), "max": max(ws)} if ws else {},
        "alto": {"min": min(hs), "mediana": statistics.median(hs), "max": max(hs)} if hs else {},
        "omitidas_rejected": skipped_rejected,
        "anomalias": anomalies,
        "duplicados_exactos": dupes,
        "baja_calidad_revision": low_q,
        "nota": "Los dos ojos de una imagen comparten sujeto/sesion: no son muestras independientes para evaluar generalizacion.",
    }
    with open(os.path.join(out_dir, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)

    # Hojas de contacto por clase
    font = load_font(13)
    font_s = load_font(11)
    for cls in sorted(by_class):
        items = [m for m in manifest if m["label_manual"] == cls]
        cols = 6
        cw_cell, ch_cell = 150, 130
        rows = (len(items) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cw_cell, rows * ch_cell), (25, 25, 25))
        d = ImageDraw.Draw(sheet)
        for i, m in enumerate(items):
            im = Image.open(m["crop_path"]).convert("RGB")
            im.thumbnail((cw_cell, ch_cell - 34), Image.LANCZOS)
            x0 = (i % cols) * cw_cell + (cw_cell - im.size[0]) // 2
            y0 = (i // cols) * ch_cell
            sheet.paste(im, (x0, y0))
            d.text((x0 + 2, y0 + ch_cell - 32), "%s %s" % (m["eye"], m["label_manual"]), fill=(255, 255, 0), font=font_s)
            d.text((x0 + 2, y0 + ch_cell - 17), "%dx%d %s" % (m["crop_size"][0], m["crop_size"][1], os.path.splitext(os.path.basename(m["source_image"]))[0][:18]), fill=(200, 200, 200), font=font_s)
        sheet.save(os.path.join(sheets_dir, "contact_%s.jpg" % cls.lower()))

    # Hoja de revision: original con cajas + ambos recortes
    for r in recs:
        if r.get("status") == "rejected":
            continue
        if not (r.get("left_eye_box") and r.get("right_eye_box")):
            continue
        img_rel = r.get("image_path_rel")
        base = Image.open(img_rel).convert("RGB")
        dr = ImageDraw.Draw(base)
        for bkey, col in (("face_box", (0, 255, 0)), ("left_eye_box", (0, 120, 255)), ("right_eye_box", (255, 0, 0))):
            b = r.get(bkey)
            if b:
                x, y, w, h = b
                dr.rectangle([x, y, x + w, y + h], outline=col, width=2)
        base_t = base.copy()
        base_t.thumbnail((640, 480), Image.LANCZOS)
        lc = [m for m in manifest if m["source_image"] == img_rel.replace("\\", "/") and m["eye"] == "left"]
        rc = [m for m in manifest if m["source_image"] == img_rel.replace("\\", "/") and m["eye"] == "right"]
        if not (lc and rc):
            continue
        li = Image.open(lc[0]["crop_path"]).convert("RGB")
        ri = Image.open(rc[0]["crop_path"]).convert("RGB")
        li_big = li.resize((li.size[0] * 3, li.size[1] * 3), Image.NEAREST)
        ri_big = ri.resize((ri.size[0] * 3, ri.size[1] * 3), Image.NEAREST)
        H = max(base_t.size[1], li_big.size[1])
        canvas = Image.new("RGB", (base_t.size[0] + li_big.size[0] + ri_big.size[0] + 20, H + 30), (25, 25, 25))
        canvas.paste(base_t, (0, 30))
        canvas.paste(li_big, (base_t.size[0] + 5, 30))
        canvas.paste(ri_big, (base_t.size[0] + li_big.size[0] + 10, 30))
        dd = ImageDraw.Draw(canvas)
        dd.text((5, 8), "%s L:%s R:%s" % (r.get("image_id"), r.get("left_label"), r.get("right_label")), fill=(255, 255, 0), font=font)
        canvas.save(os.path.join(sheets_dir, "review_%s.jpg" % os.path.splitext(os.path.basename(img_rel))[0]))

    print("[OK] Exportacion %s" % exp_id)
    print("  recortes: %d | clases: %s" % (len(manifest), dict(by_class)))
    print("  omitidas rejected: %d | anomalias: %d | duplicados: %d" % (skipped_rejected, len(anomalies), len(dupes)))
    print("  salida: %s" % out_dir)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Recortes oculares via P98 sobre las 48 fotos anotadas ( Fase RGB ).
Detector seg2/best -> recorte calibrado -> P98 wing -> envolvente ojos +15%.
Hereda etiqueta manual SOLO si IoU(caja P98, caja manual del mismo ojo) >= 0.3.
Salida: data/ocular_v2_derived/recortes_p98/ + manifest.jsonl + hojas por clase.
No entrena. No toca test de otros experimentos (conjunto propio, 1 sujeto).
"""
import os, sys, json, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch
import cv2

D = os.path.dirname(os.path.abspath(__file__))
_APP = os.path.dirname(D)
_DIRS = [D] + [os.path.join(_APP, s) for s in ("entrenamiento", "demo", "datos", "evaluar")]
for _d in _DIRS:
    if _d not in sys.path:
        sys.path.insert(0, _d)
import importlib.util as _u
def _mod(n):
    for _d in _DIRS:
        _p = os.path.join(_d, n + ".py")
        if os.path.isfile(_p):
            s = _u.spec_from_file_location(n, _p)
            m = _u.module_from_spec(s); s.loader.exec_module(m); return m
    raise ImportError("modulo no encontrado: " + n)
det = _mod("entrenar_detector_facial_wider")
pts = _mod("entrenar_puntos_faciales_wflw")

UMBRAL_IOU = 0.30
CAL_LADO, CAL_DY, MARGEN = 0.788, 0.126, 0.15
OUT = "data/ocular_v2_derived/recortes_p98"
os.makedirs(OUT + "/crops", exist_ok=True)
os.makedirs(OUT + "/hojas", exist_ok=True)

dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
df = det.Detector().to(dev)
df.load_state_dict(torch.load("models/detector_facial.pth", map_location=dev)["model_state_dict"])
df.eval()
mp = pts.PtsCNN().to(dev)
mp.load_state_dict(torch.load("models/ocular_v2/puntos_wing_seg1/best.pth", map_location=dev)["model_state_dict"])
mp.eval()
print("p98: puntos_wing_seg1/best.pth (ep35, fijo como referencia)", flush=True)

man = [json.loads(l) for l in open("data/ocular_v2_annotations/annotations_20261008_204047.jsonl", encoding="utf-8") if l.strip()]
man = [r for r in man if r.get("status") == "annotated"]
print("fotos anotadas: %d" % len(man), flush=True)

def iou(a, b):
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(ix1 - ix0, 0) * max(iy1 - iy0, 0)
    ua = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
    return inter / max(ua, 1e-9)

recs, stats = [], {"ok": 0, "sin deteccion": 0, "mismatch": 0}
# grupos temporales: bloques de 6 fotos consecutivas (captura c/2s -> casi duplicados)
orden = sorted(man, key=lambda r: r["image_id"])
for i, r in enumerate(orden):
    r["_gi"] = i // 6

for r in orden:
    img = Image.open(r["image_path_rel"]).convert("RGB")
    W0, H0 = img.size
    rgb = np.asarray(img)
    im640 = cv2.resize(rgb, (640, 480), interpolation=cv2.INTER_LINEAR)
    tt = (torch.from_numpy(im640.astype(np.float32) / 255.0).permute(2, 0, 1) - det.MEAN) / det.STD
    with torch.no_grad():
        B, S = det.infer(df, tt.to(dev), thr=0.5)
    if len(B) == 0:
        stats["sin deteccion"] += 2
        for eye in ("left", "right"):
            recs.append({"image_id": r["image_id"], "eye": eye, "utilizable": False, "motivo": "sin deteccion",
                         "label_manual": r[eye + "_label"] if eye == "left" else r["right_label"], "grupo": r["_gi"]})
        continue
    b = B[int(np.argmax(S.tolist()))].tolist()
    bx = [b[0] / 640 * W0, b[1] / 480 * H0, b[2] / 640 * W0, b[3] / 480 * H0]
    s0 = max(bx[2] - bx[0], bx[3] - bx[1])
    cxm, cym = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2 + CAL_DY * s0
    s0 = CAL_LADO * s0 * 1.4
    qx0, qy0 = max(cxm - s0 / 2, 0), max(cym - s0 / 2, 0)
    qw, qh = min(s0, W0 - qx0), min(s0, H0 - qy0)
    cr = img.crop((int(qx0), int(qy0), int(qx0 + qw), int(qy0 + qh))).resize((128, 128), Image.BILINEAR)
    t = (torch.from_numpy(np.asarray(cr, dtype=np.float32) / 255.0).permute(2, 0, 1) - pts.MEAN) / pts.STD
    with torch.no_grad():
        pr = mp(t.unsqueeze(0).to(dev)).cpu().numpy().flatten().reshape(98, 2)
    for idx, eye, mkey in ((range(60, 68), "left", "left_eye_box"), (range(68, 76), "right", "right_eye_box")):
        xs = [qx0 + pr[j][0] * qw for j in idx]; ys = [qy0 + pr[j][1] * qh for j in idx]
        ex0, ey0, ex1, ey1 = min(xs), min(ys), max(xs), max(ys)
        mg = MARGEN * max(max(ex1 - ex0, 1), max(ey1 - ey0, 1))
        pb = [ex0 - mg, ey0 - mg, ex1 + mg, ey1 + mg]
        gb = r[mkey]
        gb = [gb[0], gb[1], gb[0] + gb[2], gb[1] + gb[3]]
        v = iou(pb, gb)
        label = r["left_label"] if eye == "left" else r["right_label"]
        if v >= UMBRAL_IOU and label in ("OPEN", "PARTIAL", "CLOSED"):
            crop = img.crop((max(int(pb[0]), 0), max(int(pb[1]), 0), min(int(pb[2]), W0), min(int(pb[3]), H0)))
            cid = "%s_%s_%s" % (os.path.splitext(os.path.basename(r["image_path_rel"]))[0], eye, label.lower())
            crop.save(OUT + "/crops/%s.png" % cid)
            recs.append({"id": cid, "image_id": r["image_id"], "eye": eye, "utilizable": True,
                         "label": label, "iou_match": round(float(v), 3), "p98_box": [round(float(x), 1) for x in pb],
                         "manual_box": gb, "grupo": r["_gi"],
                         "nota": "Etiqueta humana heredada; geometria P98."})
            stats["ok"] += 1
        else:
            recs.append({"image_id": r["image_id"], "eye": eye, "utilizable": False,
                         "motivo": "mismatch_iou=%.2f" % v if v < UMBRAL_IOU else "etiqueta=%s" % label,
                         "label_manual": label, "grupo": r["_gi"]})
            stats["mismatch"] += 1

with open(OUT + "/manifest.jsonl", "w", encoding="utf-8") as f:
    for r in recs:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("utilizables=%d sin_deteccion=%d mismatch=%d" % (stats["ok"], stats["sin deteccion"], stats["mismatch"]), flush=True)
print("OK", OUT)

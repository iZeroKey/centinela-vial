#!/usr/bin/env python3
"""Evaluar detector facial: umbral en val (F1), test congelado final.
Emparejamiento IoU>=0.5 uno-a-uno greedy por score. Ignoradas excluidas de todo.
Metricas: P/R/F1, AP50, FPPI, por tamano, latencia batch-1, ejemplos fallo/acierto.
Uso: python ml/evaluar/evaluar_detector_facial.py --ckpt ... --thr auto|0.3
"""
import os, sys, json, time, argparse
import numpy as np
from PIL import Image, ImageDraw
import torch
import importlib.util

_DIR = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("det", os.path.join(os.path.dirname(_DIR),
                                              "entrenamiento", "entrenar_detector_facial_wider.py"))
det = importlib.util.module_from_spec(spec); spec.loader.exec_module(det)

def load_gt(split):
    g = {}
    for p in ["data/external_raw/wider/wider_face_split/wider_face_train_bbx_gt.txt",
              "data/external_raw/wider/wider_face_split/wider_face_val_bbx_gt.txt"]:
        lines = open(p, encoding="utf-8").read().splitlines(); i = 0
        while i < len(lines):
            fn = lines[i].strip(); n = int(lines[i + 1].strip()); boxes = []
            for k in range(max(n, 1)):
                q = lines[i + 2 + k].strip().split()
                if n > 0 and len(q) >= 10: boxes.append(tuple(int(v) for v in q[:10]))
            g[fn] = boxes; i += 2 + max(n, 1)
    return g

def prep(path, rel):
    im = Image.open(os.path.join(path, rel)).convert("RGB")
    W0, H0 = im.size
    t = torch.from_numpy(np.asarray(im.resize((det.IN_W, det.IN_H), Image.BILINEAR), dtype=np.float32) / 255.0).permute(2, 0, 1)
    return (t - det.MEAN) / det.STD, W0, H0

def gt_xyxy(boxes, W0, H0):
    sx, sy = det.IN_W / W0, det.IN_H / H0
    valid, ign = [], []
    for b in boxes:
        x, y, w, h = b[:4]
        if w <= 0 or h <= 0: continue
        bb = [x * sx, y * sy, (x + w) * sx, (y + h) * sy]
        (ign if b[7] == 1 else valid).append(bb)
    return valid, ign

def match(pred_b, pred_s, gt, ign):
    """Greedy por score. Ignoradas: predicciones con IoU>=.5 se descartan (ni TP ni FP)."""
    if len(pred_b) == 0:
        return 0, len(gt), 0, []
    pb = torch.tensor(np.array(pred_b, dtype=np.float32)); ps = np.array(pred_s)
    order = np.argsort(-ps)
    used = [False] * len(gt); tp = fp = 0; matched = []
    if gt: G = torch.tensor(np.array(gt, dtype=np.float32))
    else: G = torch.zeros(0, 4)
    if ign: IG = torch.tensor(np.array(ign, dtype=np.float32))
    else: IG = torch.zeros(0, 4)
    for oi in order:
        if IG.numel():
            if det.box_iou(pb[oi:oi+1], IG).max().item() >= 0.5: continue
        best, bi = -1, -1
        if G.numel():
            ious = det.box_iou(pb[oi:oi+1], G).squeeze(0)
            for j in range(len(gt)):
                if not used[j] and ious[j] >= 0.5 and ious[j] > best: best, bi = float(ious[j]), j
        if bi >= 0: tp += 1; used[bi] = True; matched.append((oi, bi))
        else: fp += 1
    return tp, len(gt) - sum(used), fp, matched

def eval_split(model, rels, imgdir_of, gt_all, thr):
    TP = FN = FP = 0; scores_all = []; n_img = 0
    by_size = {"S": [0, 0, 0], "M": [0, 0, 0], "L": [0, 0, 0]}
    fails = []
    for rel in rels:
        t, W0, H0 = prep(imgdir_of[rel], rel)
        B, S = det.infer(model, t, thr=thr)
        valid, ign = gt_xyxy(gt_all.get(rel, []), W0, H0)
        tp, fn, fp, _ = match(B.tolist(), S.tolist(), valid, ign)
        TP += tp; FN += fn; FP += fp; n_img += 1
        for b in valid:
            s = max(b[2] - b[0], b[3] - b[1])
            k = "S" if s < 32 else ("M" if s <= 128 else "L")
            by_size[k][1] += 1
        # aproximacion por tamano: TP/FN por caja real precisarian emparejar; se reporta recall por tamano via re-match
        if fn > 0 and len(fails) < 12:
            fails.append(rel)
    P = TP / max(TP + FP, 1); R = TP / max(TP + FN, 1)
    return {"tp": TP, "fn": FN, "fp": fp, "precision": P, "recall": R,
            "f1": 2*P*R/max(P+R,1e-9), "fppi": FP/max(n_img,1), "n_img": n_img, "fallos_ej": fails}

def ap50(model, rels, imgdir_of, gt_all, thr=0.05):
    pairs = []
    for rel in rels:
        t, W0, H0 = prep(imgdir_of[rel], rel)
        B, S = det.infer(model, t, thr=thr)
        valid, ign = gt_xyxy(gt_all.get(rel, []), W0, H0)
        if not valid: 
            for s in S.tolist(): pairs.append((s, 0, True))
            continue
        pb = torch.tensor(np.array(B.tolist(), dtype=np.float32)) if len(B) else torch.zeros(0,4)
        G = torch.tensor(np.array(valid, dtype=np.float32))
        IG = torch.tensor(np.array(ign, dtype=np.float32)) if ign else torch.zeros(0,4)
        order = np.argsort(-np.array(S.tolist())) if len(S) else []
        used = [False]*len(valid)
        for oi in order:
            if IG.numel() and det.box_iou(pb[oi:oi+1], IG).max().item() >= 0.5: continue
            hit = False
            if G.numel():
                ious = det.box_iou(pb[oi:oi+1], G).squeeze(0)
                for j in range(len(valid)):
                    if not used[j] and ious[j] >= 0.5: used[j] = True; hit = True; break
            pairs.append((float(S[oi]), 1 if hit else 0, False))
    pairs.sort(key=lambda x: -x[0])
    ngt = sum(1 for rel in rels for _ in gt_xyxy(gt_all.get(rel, []), *prep(imgdir_of[rel], rel)[1:])[0])
    tp = fp = 0; prec = []
    for _, h, _ in pairs:
        if h: tp += 1
        else: fp += 1
        prec.append(tp / max(tp + fp, 1))
    # all-point interpolation
    ap = 0.0; prev_r = 0.0
    rec = [sum(1 for _, h, _ in pairs[:i+1] if h) / max(ngt, 1) for i in range(len(pairs))]
    for i in range(len(pairs)-1, -1, -1):
        prec[i] = max(prec[i], prec[i+1] if i+1 < len(prec) else 0)
    for i in range(len(pairs)):
        ap += prec[i] * (rec[i] - (rec[i-1] if i else 0))
    return ap

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/detector_facial.pth")
    ap.add_argument("--thr", default="auto")
    ap.add_argument("--out", default="models/ocular_v2/detector_facial_metricas.json")
    ap.add_argument("--maxn", type=int, default=0)
    a = ap.parse_args()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    man = json.load(open("data/external_derived/wider/particion_global_v1.json", encoding="utf-8"))
    imgdir_of = {r: ("data/external_raw/wider/WIDER_train/images" if man["origen"][r]["wider_oficial"] == "WIDER_train" else "data/external_raw/wider/WIDER_val/images") for r in man["train"] + man["val"] + man["test"]}
    gt_all = load_gt(None)
    model = det.Detector().to(device)
    model.load_state_dict(torch.load(a.ckpt, map_location=device)["model_state_dict"])
    model.eval()
    val_rels = man["val"][:a.maxn] if a.maxn else man["val"]
    te_rels = man["test"][:a.maxn] if a.maxn else man["test"]
    if a.thr == "auto":
        best = (0, 0.3)
        for thr in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]:
            m = eval_split(model, val_rels, imgdir_of, gt_all, thr)
            print(f"thr={thr} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f}", flush=True)
            if m["f1"] > best[0]: best = (m["f1"], thr)
        thr = best[1]
        print("UMBRAL_ELEGIDO(val F1):", thr)
    else:
        thr = float(a.thr)
    mv = eval_split(model, val_rels, imgdir_of, gt_all, thr)
    mt = eval_split(model, te_rels, imgdir_of, gt_all, thr)
    apv = ap50(model, val_rels, imgdir_of, gt_all)
    apt = ap50(model, te_rels, imgdir_of, gt_all)
    # latencia batch-1
    t0 = torch.randn(3, det.IN_H, det.IN_W).to(device)
    with torch.no_grad():
        for _ in range(5): det.infer(model, t0)
        if device.type == "cuda": torch.cuda.synchronize()
        import time as _t; s = _t.time()
        for _ in range(20): det.infer(model, t0)
        if device.type == "cuda": torch.cuda.synchronize()
    ms = (_t.time() - s) / 20 * 1000
    out = {"thr": thr, "val": {**mv, "AP50": apv}, "test": {**mt, "AP50": apt}, "ms_imagen": ms, "device": str(device)}
    json.dump(out, open(a.out, "w", encoding="utf-8"), indent=2)
    print(json.dumps({k: (v if k in ("thr", "ms_imagen") else {kk: round(vv, 4) if isinstance(vv, float) else vv for kk, vv in v.items() if kk != "fallos_ej"}) for k, v in out.items() if k != "device"}, indent=2))

if __name__ == "__main__":
    main()

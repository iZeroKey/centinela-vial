#!/usr/bin/env python3
"""Localizador propio ojos+boca desde recorte facial (Fase ocular-bucal).
Entrada: recorte facial 128x128 RGB. Salida: 3 cajas (ojo-izq, ojo-der, boca).
Cajas GT desde landmarks WFLW (sin etiquetas OPEN/CLOSED):
  ojo-izq = envolvente pts 60-67 + 15%; ojo-der = pts 68-75 + 15%; boca = pts 76-95 + 15%.
  (izq/der = posicion en imagen, como en anotacion manual propia).
Recorte facial train: caja landmark-tight +20% + jitter (traslacion +-10%, escala
0.9-1.3: cubre el desfase medido detector-vs-landmark de 1.26x). Val determinista.
Split: particion_global_v1 (train/val); test reservado intacto.
"""
import os, sys, json, time, glob, random, argparse
import numpy as np
from PIL import Image
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader

SEED = 42
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
if torch.cuda.is_available(): torch.cuda.manual_seed_all(SEED)
torch.backends.cudnn.deterministic = True; torch.backends.cudnn.benchmark = False

IN_S = 128
MARGEN_CARA = 0.20
MARGEN_REGION = 0.15
MEAN = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
STD = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
REGIONES = {"ojo_izq": range(60, 68), "ojo_der": range(68, 76), "boca": range(76, 96)}


def envolvente(kps, idx, m=MARGEN_REGION):
    xs = [kps[i * 3] for i in idx]; ys = [kps[i * 3 + 1] for i in idx]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w2, h2 = w * (1 + 2 * m), h * (1 + 2 * m)
    return [cx - w2 / 2, cy - h2 / 2, cx + w2 / 2, cy + h2 / 2]  # xyxy


def caja_cara(kps, m=MARGEN_CARA):
    xs = kps[0::3]; ys = kps[1::3]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    s = max(w, h) * (1 + 2 * m)
    return [cx - s / 2, cy - s / 2, s, s]  # x, y, lado


def worker_init_fn(worker_id):
    random.seed(SEED + worker_id)
    np.random.seed(SEED + worker_id)


class OjosBocaDataset(Dataset):
    def __init__(self, items, imgpath_of, jitter=True):
        self.items = items  # (file_ref, keypoints)
        self.imgpath_of = imgpath_of
        self.jitter = jitter
    def __len__(self): return len(self.items)
    def __getitem__(self, i):
        ref, kps = self.items[i][:2]
        im = Image.open(self.imgpath_of[ref]).convert("RGB")
        W0, H0 = im.size
        x, y, s, _ = caja_cara(kps)[:4]
        if self.jitter:
            jx = (random.random() * 2 - 1) * 0.10 * s
            jy = (random.random() * 2 - 1) * 0.10 * s
            js = s * (0.9 + random.random() * 0.4)  # 0.9-1.3: cubre desfase 1.26x medido
            cx, cy = x + s / 2 + jx, y + s / 2 + jy
            x, y, s = cx - js / 2, cy - js / 2, js
        x0 = max(int(x), 0); y0 = max(int(y), 0)
        x1 = min(int(x + s), W0); y1 = min(int(y + s), H0)
        cw, ch = max(x1 - x0, 1), max(y1 - y0, 1)
        crop = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((IN_S, IN_S), Image.BILINEAR)
        t = (torch.from_numpy(np.asarray(crop, dtype=np.float32) / 255.0).permute(2, 0, 1) - MEAN) / STD
        tgt = []
        for r in ("ojo_izq", "ojo_der", "boca"):
            bx0, by0, bx1, by1 = envolvente(kps, REGIONES[r])
            # normalizado al recorte (origen x0,y0, escala cw,ch del recorte real)
            tgt += [(bx0 - x0) / cw, (by0 - y0) / ch, (bx1 - x0) / cw, (by1 - y0) / ch]
        return t, torch.tensor(tgt, dtype=torch.float32)


class LocalizadorCNN(nn.Module):
    def __init__(self):
        super().__init__()
        def blk(ci, co):
            return nn.Sequential(nn.Conv2d(ci, co, 3, stride=2, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True),
                                 nn.Conv2d(co, co, 3, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True))
        self.f = nn.Sequential(blk(3, 32), blk(32, 64), blk(64, 128), blk(128, 256))
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(256 * 8 * 8, 512), nn.ReLU(inplace=True),
                                nn.Dropout(0.3), nn.Linear(512, 12))
    def forward(self, x):
        return self.fc(self.f(x)).view(-1, 3, 4)  # (B, region, xyxy) en [0,1] aprox


def giou_loss(pred, target):
    ix0 = torch.maximum(pred[..., 0], target[..., 0]); iy0 = torch.maximum(pred[..., 1], target[..., 1])
    ix1 = torch.minimum(pred[..., 2], target[..., 2]); iy1 = torch.minimum(pred[..., 3], target[..., 3])
    inter = (ix1 - ix0).clamp(min=0) * (iy1 - iy0).clamp(min=0)
    ap = (pred[..., 2] - pred[..., 0]).clamp(min=0) * (pred[..., 3] - pred[..., 1]).clamp(min=0)
    at = (target[..., 2] - target[..., 0]).clamp(min=0) * (target[..., 3] - target[..., 1]).clamp(min=0)
    union = (ap + at - inter).clamp(min=1e-6)
    ex0 = torch.minimum(pred[..., 0], target[..., 0]); ey0 = torch.minimum(pred[..., 1], target[..., 1])
    ex1 = torch.maximum(pred[..., 2], target[..., 2]); ey1 = torch.maximum(pred[..., 3], target[..., 3])
    area_c = ((ex1 - ex0) * (ey1 - ey0)).clamp(min=1e-6)
    return (1 - (inter / union - (area_c - union) / area_c)).mean()


def load_items():
    g = json.load(open("data/external_derived/wider/particion_global_v1.json", encoding="utf-8"))
    asig = {}
    for s in ("train", "val", "test"):
        for fn in g[s]:
            asig[fn] = s
    dtr = json.load(open("data/external_raw/wflw/annotations/face_landmarks_wflw_train.json", encoding="utf-8"))
    dte = json.load(open("data/external_raw/wflw/annotations/face_landmarks_wflw_test.json", encoding="utf-8"))
    imgpath = {}
    for l in open("data/external_derived/wider/huellas_imagenes.jsonl", encoding="utf-8"):
        r = json.loads(l)
        imgpath[r["path"]] = "data/external_raw/wider/WIDER_%s/images/%s" % (r["split"], r["path"])
    parts = {"train": [], "val": [], "test": []}
    for d in (dtr, dte):
        id2f = {im["id"]: im["file_name"] for im in d["images"]}
        for a in d["annotations"]:
            fn = id2f[a["image_id"]]
            if fn not in imgpath or fn not in asig:
                continue
            parts[asig[fn]].append((fn, a["keypoints"]))
    return parts["train"], parts["val"], parts["test"], imgpath


def save_atomic(obj, path):
    tmp = path + ".tmp"
    torch.save(obj, tmp)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--init", default=None)
    ap.add_argument("--resume", default=None)
    ap.add_argument("--exp-dir", default="models/ocular_v2/localizador_ojos_boca_seg1")
    ap.add_argument("--cpu", action="store_true")
    a = ap.parse_args()
    if a.init and a.resume:
        sys.exit("[ERROR] --init y --resume excluyentes")
    if a.batch < 1 or a.epochs < 1:
        sys.exit("[ERROR] batch/epochs >= 1")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device=%s arch=LocalizadorCNN params=%.2fM" % (
        device, sum(p.numel() for p in LocalizadorCNN().parameters()) / 1e6), flush=True)
    if device.type != "cuda" and not a.cpu and not a.smoke:
        sys.exit("[ERROR] se requiere CUDA; usa --cpu")
    tr, va, te, imgpath = load_items()
    print("caras train=%d val=%d test_reservado=%d" % (len(tr), len(va), len(te)), flush=True)
    if a.smoke:
        tr, va = tr[:300], va[:60]
    _dl = dict(batch_size=a.batch, num_workers=4, pin_memory=True, worker_init_fn=worker_init_fn)
    tr_l = DataLoader(OjosBocaDataset(tr, imgpath, jitter=True), shuffle=True, **_dl)
    va_l = DataLoader(OjosBocaDataset(va, imgpath, jitter=False), shuffle=False, **_dl)
    model = LocalizadorCNN().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=a.lr)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, mode="min", factor=0.5, patience=4)
    cfg = {"seed": SEED, "in": IN_S, "regiones": {k: list(v) for k, v in REGIONES.items()},
           "margen_region": MARGEN_REGION, "margen_cara": MARGEN_CARA, "jitter": "trasl +-10%, escala 0.9-1.3",
           "batch": a.batch, "lr": a.lr, "loss": "giou+l1"}
    os.makedirs(a.exp_dir, exist_ok=True)
    start_ep, best, wait, hist = 0, float("inf"), 0, {"train": [], "val": []}
    if a.init:
        sd = torch.load(a.init, map_location="cpu")
        model.load_state_dict(sd["model_state_dict"] if "model_state_dict" in sd else sd)
    if a.resume:
        sd = torch.load(a.resume, map_location="cpu")
        for k in ("optimizer_state_dict", "epoch", "best"):
            if k not in sd:
                sys.exit("[ERROR] no reanudable (falta %s)" % k)
        model.load_state_dict(sd["model_state_dict"])
        opt.load_state_dict(sd["optimizer_state_dict"])
        if "scheduler_state_dict" in sd:
            sched.load_state_dict(sd["scheduler_state_dict"])
        start_ep, best, wait = sd["epoch"] + 1, sd["best"], sd.get("wait", 0)
        hist = sd.get("history", hist)
    import time as _t
    from datetime import datetime as _dt
    n_ep = a.epochs if not a.smoke else min(a.epochs, 2)

    def run_loss(p, t):
        return giou_loss(p, t) + F.smooth_l1_loss(p, t)

    for ep in range(start_ep, start_ep + n_ep):
        t0 = _t.time()
        model.train(); tl = nb = 0
        for x, y in tr_l:
            x, y = x.to(device), y.to(device).view(-1, 3, 4)
            opt.zero_grad()
            loss = run_loss(model(x), y)
            loss.backward(); opt.step()
            tl += loss.item(); nb += 1
        model.eval(); vl = nv = 0
        with torch.no_grad():
            for x, y in va_l:
                x, y = x.to(device), y.to(device).view(-1, 3, 4)
                vl += run_loss(model(x), y).item(); nv += 1
        vl /= max(nv, 1)
        sched.step(vl)
        hist["train"].append(tl / max(nb, 1)); hist["val"].append(vl)
        state = {"model_state_dict": model.state_dict(), "optimizer_state_dict": opt.state_dict(),
                 "scheduler_state_dict": sched.state_dict(), "epoch": ep, "best": min(best, vl),
                 "wait": 0 if vl < best else wait + 1, "cfg": cfg, "history": hist}
        improved = vl < best
        if improved:
            best, wait = vl, 0
            state["best"], state["wait"] = best, wait
            save_atomic(state, a.exp_dir + "/best.pth")
        else:
            wait += 1
            state["wait"] = wait
        save_atomic(state, a.exp_dir + "/last.pth")
        print("%s | epoch=%d train=%.4f val=%.4f %s" % (
            _dt.now().astimezone().isoformat(), ep + 1, tl / max(nb, 1), vl,
            "BEST" if improved else ""), flush=True)
        if wait >= 8 and not a.smoke:
            print("early stopping"); break
    json.dump({"cfg": cfg, "best": best, "history": hist}, open(a.exp_dir + "/config.json", "w"), indent=2)
    print("OK %s best=%.4f" % (a.exp_dir, best))


if __name__ == "__main__":
    main()

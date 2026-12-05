#!/usr/bin/env python3
"""Estimador propio de 98 puntos faciales (Fase 9). CNN compacta desde cero sobre
recortes faciales 128x128 RGB. Cajas derivadas de landmarks (min/max + margen),
no de bbox oficiales. Supervision WFLW, split por archivo (test intacto).
Modos: --init RUTA (warm-start) | --resume RUTA | segmento-1 por defecto.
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
N_PTS = 98
MARGEN = 0.20
MEAN = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
STD = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)


def wing_loss(pred, target, w=10.0, eps=2.0):
    """Wing Loss por coordenada (Feng et al. 2018).
    Entrada normalizada [0,1] -> error a pixeles del recorte 128: e = (p-t)*128.
    wing(e) = w*ln(1+|e|/eps) si |e|<w, si no |e|-C, C = w-w*ln(1+w/eps).
    Continua en |e|=w (valor y gradiente). Media sobre coordenadas. Protegida: log1p.
    """
    e = (pred - target) * float(IN_S)
    ae = e.abs()
    C = w - w * torch.log1p(torch.tensor(w / eps))
    return torch.where(ae < w, w * torch.log1p(ae / eps), ae - C).mean()


LOSS_FN = {"mse": lambda p, t, **k: F.mse_loss(p, t),
           "wing": lambda p, t, **k: wing_loss(p, t, w=k.get("w", 10.0), eps=k.get("eps", 2.0))}


def face_box_from_kps(kps, m=MARGEN):
    xs = kps[0::3]; ys = kps[1::3]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    side = max(w, h) * (1 + 2 * m)
    return [cx - side / 2, cy - side / 2, side, side]


class FacePtsDataset(Dataset):
    def __init__(self, items, imgpath_of, jitter=True, rot_deg=0.0):
        self.items = items  # (file_ref, keypoints[, src])
        self.imgpath_of = imgpath_of
        self.jitter = jitter
        self.rot_deg = rot_deg  # rotacion aleatoria +-rot_deg (0 = desactivada)
    def __len__(self): return len(self.items)
    def __getitem__(self, i):
        ref, kps = self.items[i][:2]
        im = Image.open(self.imgpath_of[ref]).convert("RGB")
        W0, H0 = im.size
        x, y, s, _ = face_box_from_kps(kps)[:4]
        if self.jitter:
            # Simula error de localizacion del detector (medido: cajas WIDER ~1.26x;
            # se perturba +-10% centro y 0.9-1.1 escala, misma matematica de normalizacion)
            jx = (random.random() * 2 - 1) * 0.10 * s
            jy = (random.random() * 2 - 1) * 0.10 * s
            js = s * (0.9 + random.random() * 0.2)
            cx, cy = x + s / 2 + jx, y + s / 2 + jy
            x, y, s = cx - js / 2, cy - js / 2, js
        x0 = max(int(x), 0); y0 = max(int(y), 0)
        x1 = min(int(x + s), W0); y1 = min(int(y + s), H0)
        crop = im.crop((x0, y0, max(x1, x0 + 1), max(y1, y0 + 1))).resize((IN_S, IN_S), Image.BILINEAR)
        pts = []
        for j in range(N_PTS):
            px = (kps[j * 3] - x0) / max(x1 - x0, 1) if False else (kps[j * 3] - x) / s
            py = (kps[j * 3 + 1] - y) / s
            pts += [px, py]
        if self.rot_deg > 0:
            import math as _m
            ang = (random.random() * 2 - 1) * self.rot_deg  # grados, antihorario PIL
            crop = crop.rotate(ang, resample=Image.BILINEAR)
            th = _m.radians(ang)
            # PIL rota antihorario en coords imagen (y hacia abajo): p' = R(-th) sobre (p-0.5) + 0.5
            # con R(a) = [[cos a, -sin a], [sin a, cos a]]; se verifica con prueba sintetica
            c, s_ = _m.cos(th), _m.sin(th)
            rp = []
            for k in range(N_PTS):
                dx, dy = pts[2 * k] - 0.5, pts[2 * k + 1] - 0.5
                rp += [0.5 + c * dx + s_ * dy, 0.5 - s_ * dx + c * dy]
            pts = rp
        t = (torch.from_numpy(np.asarray(crop, dtype=np.float32) / 255.0).permute(2, 0, 1) - MEAN) / STD
        return t, torch.tensor(pts, dtype=torch.float32)


class PtsCNN(nn.Module):
    def __init__(self):
        super().__init__()
        def blk(ci, co):
            return nn.Sequential(nn.Conv2d(ci, co, 3, stride=2, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True),
                                 nn.Conv2d(co, co, 3, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True))
        self.f = nn.Sequential(blk(3, 32), blk(32, 64), blk(64, 128), blk(128, 256), blk(256, 256))  # 4x4
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(256 * 4 * 4, 512), nn.ReLU(inplace=True),
                                nn.Dropout(0.3), nn.Linear(512, N_PTS * 2))
    def forward(self, x):
        return self.fc(self.f(x))


class PtsCNNBig(nn.Module):
    """Variante de mayor capacidad (~6M params): mismos 128x128 -> 98 puntos."""
    def __init__(self):
        super().__init__()
        def blk(ci, co):
            return nn.Sequential(nn.Conv2d(ci, co, 3, stride=2, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True),
                                 nn.Conv2d(co, co, 3, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True))
        self.f = nn.Sequential(blk(3, 64), blk(64, 128), blk(128, 256), blk(256, 512), blk(512, 512))  # 4x4
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(512 * 4 * 4, 512), nn.ReLU(inplace=True),
                                nn.Dropout(0.3), nn.Linear(512, N_PTS * 2))
    def forward(self, x):
        return self.fc(self.f(x))


def load_items():
    """Split por asignacion GLOBAL (particion_global_v1.json, la misma del detector).
    train/val/test heredan el split del archivo fuente; se usan caras de train.json
    y test.json (sin doble conteo verificado: 0 caras identicas). Subsets no se suman.
    """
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
    for d, src in ((dtr, "train.json"), (dte, "test.json")):
        id2f = {im["id"]: im["file_name"] for im in d["images"]}
        for a in d["annotations"]:
            fn = id2f[a["image_id"]]
            if fn not in imgpath or fn not in asig:
                continue
            parts[asig[fn]].append((fn, a["keypoints"], src))
    return parts["train"], parts["val"], parts["test"], imgpath


def save_atomic(obj, path):
    tmp = path + ".tmp"
    torch.save(obj, tmp)
    os.replace(tmp, path)


def worker_init_fn(worker_id):
    random.seed(SEED + worker_id)
    np.random.seed(SEED + worker_id)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--init", default=None)
    ap.add_argument("--resume", default=None)
    ap.add_argument("--exp-dir", default="models/ocular_v2/puntos_seg1")
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--loss", choices=["mse", "wing"], default="mse")
    ap.add_argument("--rot", type=float, default=0.0, help="rotacion aleatoria +-grados en train (0=off)")
    ap.add_argument("--arch", choices=["base", "big"], default="base")
    ap.add_argument("--wing-w", type=float, default=10.0)
    ap.add_argument("--wing-eps", type=float, default=2.0)
    a = ap.parse_args()
    if a.init and a.resume:
        sys.exit("[ERROR] --init y --resume excluyentes")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device=%s torch=%s" % (device, torch.__version__), flush=True)
    if device.type != "cuda" and not a.cpu and not a.smoke:
        sys.exit("[ERROR] se requiere CUDA; usa --cpu para forzar")
    tr, va, te, imgpath = load_items()
    print("caras train=%d val=%d test_reservado=%d" % (len(tr), len(va), len(te)), flush=True)
    if a.smoke:
        tr, va = tr[:300], va[:60]
    tr_l = DataLoader(FacePtsDataset(tr, imgpath, jitter=True, rot_deg=a.rot), batch_size=a.batch, shuffle=True,
                      num_workers=4, pin_memory=True, worker_init_fn=worker_init_fn)
    va_l = DataLoader(FacePtsDataset(va, imgpath, jitter=False), batch_size=a.batch, shuffle=False,
                      num_workers=4, pin_memory=True, worker_init_fn=worker_init_fn)
    model = (PtsCNNBig() if a.arch == "big" else PtsCNN()).to(device)
    print("arch=%s params=%.2fM" % (a.arch, sum(p.numel() for p in model.parameters()) / 1e6), flush=True)
    opt = torch.optim.Adam(model.parameters(), lr=a.lr)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, mode="min", factor=0.5, patience=4)
    cfg = {"seed": SEED, "in": IN_S, "puntos": N_PTS, "margen": MARGEN, "batch": a.batch, "lr": a.lr,
           "loss": a.loss, "wing_w": a.wing_w, "wing_eps": a.wing_eps, "coord_scale": "error_px = (pred-target)*128",
           "arch": a.arch, "rot_deg": a.rot}
    os.makedirs(a.exp_dir, exist_ok=True)
    start_ep, best, wait, hist = 0, float("inf"), 0, {"train": [], "val": []}
    if a.init:
        sd = torch.load(a.init, map_location="cpu")
        model.load_state_dict(sd["model_state_dict"] if "model_state_dict" in sd else sd)
        print("[warm-start] desde %s" % a.init, flush=True)
    if a.resume:
        sd = torch.load(a.resume, map_location="cpu")
        for k in ("optimizer_state_dict", "epoch", "best"):
            if k not in sd:
                sys.exit("[ERROR] %s no reanudable (falta %s)" % (a.resume, k))
        if sd.get("cfg", {}).get("loss", "mse") != a.loss:
            sys.exit("[ERROR] perdida incompatible: ckpt=%s vs --loss %s" % (
                sd.get("cfg", {}).get("loss", "mse"), a.loss))
        if sd.get("cfg", {}).get("arch", "base") != a.arch:
            sys.exit("[ERROR] arquitectura incompatible: ckpt=%s vs --arch %s" % (
                sd.get("cfg", {}).get("arch", "base"), a.arch))
        if abs(sd.get("cfg", {}).get("rot_deg", 0.0) - a.rot) > 1e-9:
            sys.exit("[ERROR] rotacion incompatible: ckpt=%s vs --rot %s" % (
                sd.get("cfg", {}).get("rot_deg", 0.0), a.rot))
        model.load_state_dict(sd["model_state_dict"])
        opt.load_state_dict(sd["optimizer_state_dict"])
        if "scheduler_state_dict" in sd:
            sched.load_state_dict(sd["scheduler_state_dict"])
        start_ep, best, wait = sd["epoch"] + 1, sd["best"], sd.get("wait", 0)
        hist = sd.get("history", hist)
        print("[resume] epoca-seg %d best=%.4f" % (start_ep, best), flush=True)
    def run_loss(p, t):
        return LOSS_FN[a.loss](p, t, w=a.wing_w, eps=a.wing_eps)
    import time as _t
    from datetime import datetime as _dt
    n_ep = a.epochs if not a.smoke else min(a.epochs, 2)
    for ep in range(start_ep, start_ep + n_ep):
        t0 = _t.time()
        model.train(); tl = nb = 0
        for x, y in tr_l:
            x, y = x.to(device), y.to(device)
            opt.zero_grad()
            loss = run_loss(model(x), y)
            loss.backward(); opt.step()
            tl += loss.item(); nb += 1
        model.eval(); vl = nv = 0
        with torch.no_grad():
            for x, y in va_l:
                x, y = x.to(device), y.to(device)
                vl += run_loss(model(x), y).item(); nv += 1
        vl /= max(nv, 1)
        sched.step(vl)
        hist["train"].append(tl / max(nb, 1)); hist["val"].append(vl)
        dur = _t.time() - t0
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
        print("%s | epoch=%d train=%.5f val=%.5f lr=%.6f %s" % (
            _dt.now().astimezone().isoformat(), ep + 1, tl / max(nb, 1), vl,
            opt.param_groups[0]["lr"], "BEST" if improved else ""), flush=True)
        if wait >= 8 and not a.smoke:
            print("early stopping"); break
    json.dump({"cfg": cfg, "best": best, "history": hist},
              open(a.exp_dir + "/config.json", "w"), indent=2)
    print("OK %s best=%.5f" % (a.exp_dir, best))


if __name__ == "__main__":
    main()

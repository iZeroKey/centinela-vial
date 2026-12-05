#!/usr/bin/env python3
"""Localizador ojos+boca v2: parametrizacion centro+tamano (cajas siempre validas).
Importa datos/split del script v1 (sin modificarlo). Salida por region: (cx,cy,lw,lh),
decode w=exp(lw), h=exp(lh) > 0 garantizado. Perdida: GIoU(xyxy decodificada) +
SmoothL1 sobre el vector (cx,cy,lw,lh). Init de sesgos = medias train medidas:
izq (0.358,0.297,-1.848,-2.854), der (0.643,0.292,-1.843,-2.857),
boca (0.505,0.624,-1.081,-1.918). Misma particion global, mismo jitter, mismo split.
"""
import os, sys, json, math
import numpy as np
from PIL import Image
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader

D = os.path.dirname(os.path.abspath(__file__))
if D not in sys.path:
    sys.path.insert(0, D)
import entrenar_localizador_ojos_boca as v1

INIT_BIAS = torch.tensor([[0.358, 0.297, -1.848, -2.854],
                          [0.643, 0.292, -1.843, -2.857],
                          [0.505, 0.624, -1.081, -1.918]])


def encode_xyxy(b):
    x0, y0, x1, y1 = b.unbind(-1)
    w = (x1 - x0).clamp(min=1e-6); h = (y1 - y0).clamp(min=1e-6)
    return torch.stack([(x0 + x1) / 2, (y0 + y1) / 2, w.log(), h.log()], -1)


def decode_cxcywh(p):
    cx, cy, lw, lh = p.unbind(-1)
    w, h = lw.exp().clamp(min=1e-4, max=2.0), lh.exp().clamp(min=1e-4, max=2.0)
    return torch.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], -1)


class LocalizadorCXY(nn.Module):
    def __init__(self):
        super().__init__()
        def blk(ci, co):
            return nn.Sequential(nn.Conv2d(ci, co, 3, stride=2, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True),
                                 nn.Conv2d(co, co, 3, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True))
        self.f = nn.Sequential(blk(3, 32), blk(32, 64), blk(64, 128), blk(128, 256))
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(256 * 8 * 8, 512), nn.ReLU(inplace=True),
                                nn.Dropout(0.3), nn.Linear(512, 12))
        with torch.no_grad():
            self.fc[-1].bias.copy_(INIT_BIAS.flatten())
            nn.init.normal_(self.fc[-1].weight, std=0.01)
    def forward(self, x):
        return self.fc(self.f(x)).view(-1, 3, 4)


def _rng_states():
    import random as _r
    import numpy as _np
    st = {"py": _r.getstate(), "np": _np.random.get_state(), "torch": torch.get_rng_state()}
    if torch.cuda.is_available():
        st["cuda"] = torch.cuda.get_rng_state_all()
    return st


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--resume", default=None)
    ap.add_argument("--exp-dir", default="models/ocular_v2/localizador_ojos_boca_seg2")
    ap.add_argument("--cpu", action="store_true")
    a = ap.parse_args()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device=%s params=%.2fM" % (device, sum(p.numel() for p in LocalizadorCXY().parameters()) / 1e6), flush=True)
    if device.type != "cuda" and not a.cpu and not a.smoke:
        sys.exit("[ERROR] se requiere CUDA")
    tr, va, te, imgpath = v1.load_items()
    print("caras train=%d val=%d test_reservado=%d" % (len(tr), len(va), len(te)), flush=True)
    if a.smoke:
        tr, va = tr[:300], va[:60]
    _dl = dict(batch_size=a.batch, num_workers=4, pin_memory=True, worker_init_fn=v1.worker_init_fn)
    tr_l = DataLoader(v1.OjosBocaDataset(tr, imgpath, jitter=True), shuffle=True, **_dl)
    va_l = DataLoader(v1.OjosBocaDataset(va, imgpath, jitter=False), shuffle=False, **_dl)
    model = LocalizadorCXY().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=a.lr)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, mode="min", factor=0.5, patience=4)
    cfg = {"seed": v1.SEED, "in": v1.IN_S, "param": "cxcywh receptor w=exp(lw) h=exp(lh)",
           "regiones": v1.REGIONES and {k: list(v) for k, v in v1.REGIONES.items()},
           "init_bias": "medias train medidas", "batch": a.batch, "lr": a.lr, "loss": "giou+l1-cxcywh"}
    os.makedirs(a.exp_dir, exist_ok=True)
    start_ep, best, wait, hist = 0, float("inf"), 0, {"train": [], "val": []}
    if a.resume:
        sd = torch.load(a.resume, map_location="cpu")
        for k in ("optimizer_state_dict", "epoch", "best"):
            if k not in sd:
                sys.exit("[ERROR] no reanudable (falta %s)" % k)
        if sd.get("cfg", {}).get("param", "") != cfg["param"]:
            sys.exit("[ERROR] parametrizacion incompatible con %s" % a.resume)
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
        tgt = encode_xyxy(t)
        return v1.giou_loss(decode_cxcywh(p), t) + F.smooth_l1_loss(p, tgt)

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
                 "wait": 0 if vl < best else wait + 1, "rng": _rng_states(), "cfg": cfg,
                 "history": hist}
        improved = vl < best
        if improved:
            best, wait = vl, 0
            state["best"], state["wait"] = best, wait
            v1.save_atomic(state, a.exp_dir + "/best.pth")
        else:
            wait += 1
            state["wait"] = wait
        v1.save_atomic(state, a.exp_dir + "/last.pth")
        print("%s | epoch=%d train=%.4f val=%.4f %s" % (
            _dt.now().astimezone().isoformat(), ep + 1, tl / max(nb, 1), vl,
            "BEST" if improved else ""), flush=True)
        if wait >= 8 and not a.smoke:
            print("early stopping"); break
    import json as _j
    _j.dump({"cfg": cfg, "best": best, "history": hist}, open(a.exp_dir + "/config.json", "w"), indent=2)
    print("OK %s best=%.4f" % (a.exp_dir, best))


if __name__ == "__main__":
    main()

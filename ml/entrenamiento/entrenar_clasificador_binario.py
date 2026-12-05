#!/usr/bin/env python3
"""Binario OPEN/CLOSED 1 persona (prototipo rapido, sin PARTIAL).
Datos: manifest de exportacion S01. Split 80/20 por foto (semilla 42).
CNN compacta 64x64 RGB desde cero, sin preentrenados.
Uso: .venv\\Scripts\\python.exe ml/entrenamiento/entrenar_clasificador_binario.py
"""
import os, json, random
import numpy as np
from PIL import Image
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader

SEED = 42
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
if torch.cuda.is_available(): torch.cuda.manual_seed_all(SEED)

MAN = "data/ocular_v2_derived/exp_20261011_210445/manifest.jsonl"
OUT = "models/ocular_v2/clasif_binario_s01"
CLS = ["OPEN", "CLOSED"]


class EyeDS(Dataset):
    def __init__(self, items, augment=False):
        self.items = items; self.augment = augment
    def __len__(self): return len(self.items)
    def __getitem__(self, i):
        r = self.items[i]
        im = Image.open(r["crop_path"]).convert("RGB")
        if self.augment:
            if random.random() < 0.5:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            import PIL.ImageEnhance as E
            im = E.Brightness(im).enhance(0.9 + random.random() * 0.2)
            im = E.Contrast(im).enhance(0.9 + random.random() * 0.2)
        im = im.resize((64, 64), Image.BILINEAR)
        t = torch.from_numpy(np.asarray(im, dtype=np.float32) / 255.0).permute(2, 0, 1)
        return (t - 0.5) / 0.5, CLS.index(r["label_manual"])


class OjoBin(nn.Module):
    def __init__(self):
        super().__init__()
        def blk(ci, co):
            return nn.Sequential(nn.Conv2d(ci, co, 3, padding=1), nn.BatchNorm2d(co),
                                 nn.ReLU(inplace=True), nn.MaxPool2d(2))
        self.f = nn.Sequential(blk(3, 32), blk(32, 64), blk(64, 128))
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(128 * 8 * 8, 256),
                                nn.ReLU(inplace=True), nn.Dropout(0.4), nn.Linear(256, 2))
    def forward(self, x):
        return self.fc(self.f(x))


def main():
    recs = [json.loads(l) for l in open(MAN, encoding="utf-8") if l.strip()]
    items = [r for r in recs if r.get("label_manual") in CLS and not r.get("blurry")]
    fotos = sorted(set(r["source_image"] for r in items))
    rng = random.Random(SEED); rng.shuffle(fotos)
    nva = max(1, int(len(fotos) * 0.2))
    va_f = set(fotos[:nva])
    va = [r for r in items if r["source_image"] in va_f]
    tr = [r for r in items if r["source_image"] not in va_f]
    print("train=%d val=%d (fotos %d/%d)" % (len(tr), len(va), len(fotos) - nva, nva), flush=True)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device:", dev, flush=True)
    tr_l = DataLoader(EyeDS(tr, True), batch_size=32, shuffle=True, num_workers=0)
    va_l = DataLoader(EyeDS(va, False), batch_size=64, shuffle=False, num_workers=0)
    model = OjoBin().to(dev)
    crit = nn.CrossEntropyLoss()
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    os.makedirs(OUT, exist_ok=True)
    best, wait, hist = 1e9, 0, {"train": [], "val": [], "acc": []}
    for ep in range(30):
        model.train(); tl = nb = 0
        for x, y in tr_l:
            x, y = x.to(dev), y.to(dev)
            opt.zero_grad(); loss = crit(model(x), y)
            loss.backward(); opt.step(); tl += loss.item(); nb += 1
        model.eval(); vl = nv = ok = tot = 0
        with torch.no_grad():
            for x, y in va_l:
                x, y = x.to(dev), y.to(dev)
                o = model(x); vl += crit(o, y).item(); nv += 1
                ok += (o.argmax(1) == y).sum().item(); tot += y.numel()
        vl /= max(nv, 1); acc = ok / max(tot, 1)
        hist["train"].append(tl / max(nb, 1)); hist["val"].append(vl); hist["acc"].append(acc)
        print("ep %d loss=%.4f val=%.4f acc=%.3f" % (ep, tl / max(nb, 1), vl, acc), flush=True)
        if vl < best:
            best, wait = vl, 0
            torch.save({"model_state_dict": model.state_dict(), "epoch": ep, "best": best,
                        "cfg": {"clases": CLS}}, OUT + "/best.pth")
        else:
            wait += 1
            if wait >= 7:
                break
    json.dump({"best_val": best, "acc_val": max(hist["acc"]), "history": hist,
               "train_n": len(tr), "val_n": len(va)}, open(OUT + "/metrics.json", "w"), indent=2)
    print("OK %s best_val=%.4f acc=%.3f" % (OUT, best, max(hist["acc"])))


if __name__ == "__main__":
    main()

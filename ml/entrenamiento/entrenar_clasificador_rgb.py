#!/usr/bin/env python3
"""Clasificador RGB OPEN/PARTIAL/CLOSED desde cero (Fase RGB).
Datos: data/ocular_v2_derived/recortes_p98/manifest.jsonl (solo utilizables).
4 folds agrupados por foto temporal (semilla 42). CNN compacta 64x64 RGB,
CrossEntropy + pesos por clase del train de cada fold. Sin preentrenados.
"""
import os, sys, json, time, random, argparse
from collections import Counter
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

CLASES = ["OPEN", "PARTIAL", "CLOSED"]
SRC = "data/ocular_v2_derived/recortes_p98"


class EyeDS(Dataset):
    def __init__(self, items, augment=False):
        self.items = items
        self.augment = augment
    def __len__(self): return len(self.items)
    def __getitem__(self, i):
        r = self.items[i]
        im = Image.open(SRC + "/crops/" + r["id"] + ".png").convert("RGB")
        if self.augment:
            if random.random() < 0.5:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)  # estado conservado; lado irrelevante
            import PIL.ImageEnhance as E
            im = E.Brightness(im).enhance(0.9 + random.random() * 0.2)
            im = E.Contrast(im).enhance(0.9 + random.random() * 0.2)
        im = im.resize((64, 64), Image.BILINEAR)
        t = torch.from_numpy(np.asarray(im, dtype=np.float32) / 255.0).permute(2, 0, 1)
        t = (t - 0.5) / 0.5
        return t, CLASES.index(r["label"])


class OjoCNN(nn.Module):
    def __init__(self):
        super().__init__()
        def blk(ci, co):
            return nn.Sequential(nn.Conv2d(ci, co, 3, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True),
                                 nn.MaxPool2d(2))
        self.f = nn.Sequential(blk(3, 32), blk(32, 64), blk(64, 128))  # 8x8
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(128 * 8 * 8, 256), nn.ReLU(inplace=True),
                                nn.Dropout(0.4), nn.Linear(256, 3))
    def forward(self, x):
        return self.fc(self.f(x))


def folds(items, k=4, seed=SEED):
    groups = sorted(set(r["grupo"] for r in items))
    by_g = {g: Counter(r["label"] for r in items if r["grupo"] == g) for g in groups}
    best, best_key = None, None
    for t in range(2000):
        rng = random.Random(seed + t)
        order = groups[:]
        rng.shuffle(order)
        F = [[] for _ in range(k)]
        for i, g in enumerate(order):
            F[i % k].append(g)
        # puntuacion: suma sobre folds del minimo por clase en val (equilibrio)
        sc = []
        for i in range(k):
            c = Counter()
            for g in F[i]:
                c.update(by_g[g])
            sc.append(min(c.get(cl, 0) for cl in CLASES))
        key = (min(sc), sum(sc))
        if best_key is None or key > best_key:
            best_key, best = key, F
    if min(best_key) < 2:
        print("[AVISO] mejor reparto deja clases con <%d muestras en algun val: %s" % (2, best_key))
    out = []
    for i in range(k):
        va_g = set(best[i])
        va = [r for r in items if r["grupo"] in va_g]
        tr = [r for r in items if r["grupo"] not in va_g]
        out.append((tr, va))
    return out


def save_atomic(obj, path):
    tmp = path + ".tmp"
    torch.save(obj, tmp)
    os.replace(tmp, path)


def train_fold(tr, va, exp_dir, epochs, batch, lr, device):
    os.makedirs(exp_dir, exist_ok=True)
    tr_l = DataLoader(EyeDS(tr, True), batch_size=batch, shuffle=True, num_workers=0)
    va_l = DataLoader(EyeDS(va, False), batch_size=batch, shuffle=False, num_workers=0)
    cnt = Counter(r["label"] for r in tr)
    w = torch.tensor([len(tr) / max(cnt.get(c, 1), 1) for c in CLASES], dtype=torch.float32).to(device)
    crit = nn.CrossEntropyLoss(weight=w)
    model = OjoCNN().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    best, wait, hist = float("inf"), 0, {"train": [], "val": []}
    for ep in range(epochs):
        model.train(); tl = nb = 0
        for x, y in tr_l:
            x, y = x.to(device), y.to(device)
            opt.zero_grad()
            loss = crit(model(x), y)
            loss.backward(); opt.step()
            tl += loss.item(); nb += 1
        model.eval(); vl = nv = 0
        with torch.no_grad():
            for x, y in va_l:
                x, y = x.to(device), y.to(device)
                vl += crit(model(x), y).item(); nv += 1
        vl /= max(nv, 1)
        hist["train"].append(tl / max(nb, 1)); hist["val"].append(vl)
        state = {"model_state_dict": model.state_dict(), "epoch": ep, "best": min(best, vl),
                 "cfg": {"clases": CLASES, "pesos_train": {c: cnt.get(c, 0) for c in CLASES}},
                 "history": hist}
        if vl < best:
            best = vl
            save_atomic(state, exp_dir + "/best.pth")
        else:
            wait += 1
        save_atomic(state, exp_dir + "/last.pth")
        if wait >= 8:
            break
    return best, hist


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--exp-dir", default="models/ocular_v2/clasif_rgb_seg1")
    a = ap.parse_args()
    recs = [json.loads(l) for l in open(SRC + "/manifest.jsonl", encoding="utf-8") if l.strip()]
    items = [r for r in recs if r.get("utilizable")]
    assert all(r["label"] in CLASES for r in items), "etiqueta invalida"
    # Verificar particion: fotos y grupos sin solape
    F = folds(items)
    for i, (tr, va) in enumerate(F):
        ftr = set(r["image_id"] for r in tr); fva = set(r["image_id"] for r in va)
        assert not (ftr & fva), "fuga de fotos en fold %d" % i
        gtr = set(r["grupo"] for r in tr); gva = set(r["grupo"] for r in va)
        assert not (gtr & gva), "fuga de grupos en fold %d" % i
        # ambos ojos juntos: por grupo ya garantizado; verificar por foto
        for r in va:
            assert sum(1 for x in va if x["image_id"] == r["image_id"]) == sum(
                1 for x in items if x["image_id"] == r["image_id"]), "ojos separados en fold %d" % i
        print("fold %d: train=%d %s | val=%d %s" % (
            i, len(tr), dict(Counter(r["label"] for r in tr)),
            len(va), dict(Counter(r["label"] for r in va))), flush=True)
    if a.smoke:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        tr, va = F[0]
        EyeDS(tr[:8], True)[0]
        best, hist = train_fold(tr[:32], va[:16], "/tmp/rgb_smoke", 2, 8, a.lr, device)
        print("SMOKE OK best=%.4f" % best)
        return
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type != "cuda":
        sys.exit("[ERROR] se requiere CUDA")
    for i, (tr, va) in enumerate(F):
        d = "%s/fold%d" % (a.exp_dir, i)
        best, hist = train_fold(tr, va, d, a.epochs, a.batch, a.lr, device)
        json.dump({"fold": i, "best_val": best, "history": hist,
                   "train_n": len(tr), "val_n": len(va)},
                  open(d + "/config.json", "w"), indent=2)
        print("fold %d OK best_val=%.4f" % (i, best), flush=True)
    print("OK", a.exp_dir)


if __name__ == "__main__":
    main()

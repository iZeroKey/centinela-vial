#!/usr/bin/env python3
"""
Baseline v1: CNN propia desde cero para clasificar recortes oculares MRL.
Entrada: 1 canal (grayscale IR), 64x64. Salida: 1 logit + BCEWithLogitsLoss.
Codificacion: closed=0, open=1 (documentada; coincide con v3 por convencion, sin reutilizarla).
Sin pesos preentrenados, sin arquitecturas de terceros, sin v3.
Split congelado por sujeto: data/external_derived/mrl/split_por_sujeto.json (semilla 42).
Salida: models/ocular_v2/mrl_baseline_v1.pth (+ curvas, metricas, split usado).
Modos:
  python ml/entrenamiento/entrenar_clasificador_mrl.py            # entrena + evalua test + prueba RGB
  python ml/entrenamiento/entrenar_clasificador_mrl.py --solo-rgb # solo prueba RGB con checkpoint congelado
"""
import os
import sys
import json
import time
import glob
import random
import argparse
import statistics
from collections import Counter, defaultdict

import numpy as np
from PIL import Image

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader

# --- Reproducibilidad ---
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
if torch.cuda.is_available():
    torch.cuda.manual_seed_all(SEED)
torch.backends.cudnn.deterministic = True
torch.backends.cudnn.benchmark = False

# --- Rutas y constantes ---
MRL_ROOT = "data/external_raw/mrl/mrlEyes_2018_01"
SPLIT_PATH = "data/external_derived/mrl/split_por_sujeto.json"
OUT_DIR = "models/ocular_v2"
CKPT_PATH = os.path.join(OUT_DIR, "mrl_baseline_v1.pth")
IMG_SIZE = 64  # justificacion: recortes MRL 55-278px, mediana ~87; 64 conserva el grueso sin inventar detalle
BATCH = 128
MAX_EPOCHS = 30
PATIENCE = 8
LR = 1e-3
# closed=0, open=1
LABEL_OF = {"0": 0.0, "1": 1.0}


class EyeDataset(Dataset):
    """Recortes MRL en escala de grises, redimensionados a 64x64, normalizados [0,1]."""

    def __init__(self, files):
        self.items = []  # (tensor_chw_float32, label_float, meta)
        for f in files:
            base = os.path.basename(f).split(".")[0].split("_")
            if len(base) < 8:
                continue
            subj, img_id, gender, glasses, state, refl, light, sensor = base[:8]
            if state not in LABEL_OF:
                continue
            im = Image.open(f).convert("L").resize((IMG_SIZE, IMG_SIZE), Image.BILINEAR)
            arr = np.asarray(im, dtype=np.float32) / 255.0
            t = torch.from_numpy(arr).unsqueeze(0)  # (1,64,64)
            self.items.append((t, LABEL_OF[state], {
                "subject": subj, "glasses": glasses, "refl": refl,
                "light": light, "sensor": sensor, "path": f}))

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        t, y, m = self.items[i]
        return t, torch.tensor(y, dtype=torch.float32), m


class EyeCNN(nn.Module):
    """CNN compacta propia: 3 bloques conv-BN-ReLU-MaxPool + FC. Entrada (1,64,64) -> 1 logit."""

    def __init__(self):
        super().__init__()
        self.b1 = nn.Sequential(nn.Conv2d(1, 16, 3, padding=1), nn.BatchNorm2d(16),
                                nn.ReLU(inplace=True), nn.MaxPool2d(2))   # 32x32
        self.b2 = nn.Sequential(nn.Conv2d(16, 32, 3, padding=1), nn.BatchNorm2d(32),
                                nn.ReLU(inplace=True), nn.MaxPool2d(2))  # 16x16
        self.b3 = nn.Sequential(nn.Conv2d(32, 64, 3, padding=1), nn.BatchNorm2d(64),
                                nn.ReLU(inplace=True), nn.MaxPool2d(2))  # 8x8
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(64 * 8 * 8, 128),
                                nn.ReLU(inplace=True), nn.Dropout(0.3), nn.Linear(128, 1))

    def forward(self, x):
        return self.fc(self.b3(self.b2(self.b1(x))))


def files_of_subjects(subjects):
    out = []
    for s in subjects:
        out.extend(sorted(glob.glob(os.path.join(MRL_ROOT, s, "*.png"))))
    return out


def evaluate(model, loader, device, criterion):
    model.eval()
    tot_loss, probs, labels, metas = 0.0, [], [], []
    with torch.no_grad():
        for x, y, m in loader:
            x, y = x.to(device), y.to(device).unsqueeze(1)
            logit = model(x)
            tot_loss += criterion(logit, y).item()
            p = torch.sigmoid(logit).cpu().numpy().flatten()
            probs.extend(p.tolist())
            labels.extend(y.cpu().numpy().flatten().tolist())
            for i in range(len(p)):
                metas.append({k: (v[i] if isinstance(v, list) else v) for k, v in m.items()})
    return tot_loss / max(len(loader), 1), probs, labels, metas


def metrics_from(probs, labels, thr=0.5):
    pred = [1 if p > thr else 0 for p in probs]
    tp = sum(1 for p, l in zip(pred, labels) if p == 1 and l == 1)
    tn = sum(1 for p, l in zip(pred, labels) if p == 0 and l == 0)
    fp = sum(1 for p, l in zip(pred, labels) if p == 1 and l == 0)
    fn = sum(1 for p, l in zip(pred, labels) if p == 0 and l == 1)
    def prf(tp_, fp_, fn_):
        pr = tp_ / (tp_ + fp_) if (tp_ + fp_) else 0.0
        rc = tp_ / (tp_ + fn_) if (tp_ + fn_) else 0.0
        f1 = 2 * pr * rc / (pr + rc) if (pr + rc) else 0.0
        return pr, rc, f1
    pr_o, rc_o, f1_o = prf(tp, fp, fn)
    pr_c, rc_c, f1_c = prf(tn, fn, fp)
    bal_acc = ((tp / (tp + fn) if (tp + fn) else 0.0) + (tn / (tn + fp) if (tn + fp) else 0.0)) / 2
    fpr_closed = fp / (fp + tn) if (fp + tn) else 0.0  # falsos OPEN entre CLOSED reales
    return {"tp": tp, "tn": tn, "fp": fp, "fn": fn,
            "open": {"precision": pr_o, "recall": rc_o, "f1": f1_o},
            "closed": {"precision": pr_c, "recall": rc_c, "f1": f1_c},
            "balanced_accuracy": bal_acc, "falsos_open_entre_closed": fpr_closed,
            "n": len(labels)}


def train():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[INFO] device={device} seed={SEED} img={IMG_SIZE}x{IMG_SIZE}x1 loss=BCEWithLogitsLoss closed=0/open=1")
    split = json.load(open(SPLIT_PATH, encoding="utf-8"))
    assert split["seed"] == SEED, "split con semilla distinta"
    print("[INFO] Cargando datasets a RAM (uint8->float una vez)...")
    t0 = time.time()
    tr = EyeDataset(files_of_subjects(split["train"]))
    va = EyeDataset(files_of_subjects(split["val"]))
    te = EyeDataset(files_of_subjects(split["test"]))
    print(f"[INFO] train={len(tr)} val={len(va)} test={len(te)} ({time.time()-t0:.0f}s)")
    tr_l = DataLoader(tr, batch_size=BATCH, shuffle=True, num_workers=0)
    va_l = DataLoader(va, batch_size=BATCH, shuffle=False, num_workers=0)
    te_l = DataLoader(te, batch_size=BATCH, shuffle=False, num_workers=0)

    model = EyeCNN().to(device)
    n_pos = sum(1 for _, y, _ in tr.items if y == 1.0)
    n_neg = len(tr) - n_pos
    criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([n_neg / max(n_pos, 1)]).to(device))
    opt = optim.Adam(model.parameters(), lr=LR)
    sched = optim.lr_scheduler.ReduceLROnPlateau(opt, mode="min", factor=0.5, patience=3)

    best_val, wait, hist = float("inf"), 0, {"train_loss": [], "val_loss": [], "val_acc": []}
    os.makedirs(OUT_DIR, exist_ok=True)
    for ep in range(MAX_EPOCHS):
        model.train()
        tl = 0.0
        for x, y, _ in tr_l:
            x, y = x.to(device), y.to(device).unsqueeze(1)
            opt.zero_grad()
            loss = criterion(model(x), y)
            loss.backward()
            opt.step()
            tl += loss.item()
        vl, probs, labels, _ = evaluate(model, va_l, device, nn.BCEWithLogitsLoss())
        acc = sum(1 for p, l in zip(probs, labels) if (p > 0.5) == (l == 1.0)) / max(len(labels), 1)
        hist["train_loss"].append(tl / len(tr_l))
        hist["val_loss"].append(vl)
        hist["val_acc"].append(acc)
        print(f"epoch {ep+1:02d} train={tl/len(tr_l):.4f} val={vl:.4f} val_acc={acc:.4f}", flush=True)
        sched.step(vl)
        if vl < best_val:
            best_val, wait = vl, 0
            torch.save({"model_state_dict": model.state_dict(), "epoch": ep,
                        "val_loss": vl, "seed": SEED, "img_size": IMG_SIZE,
                        "classes": {"closed": 0, "open": 1}, "split": split}, CKPT_PATH)
        else:
            wait += 1
            if wait >= PATIENCE:
                print(f"[INFO] early stopping en epoca {ep+1}")
                break
    json.dump({"params": {"seed": SEED, "img": IMG_SIZE, "batch": BATCH, "lr": LR,
                          "max_epochs": MAX_EPOCHS, "patience": PATIENCE},
               "history": hist, "best_val_loss": best_val},
              open(os.path.join(OUT_DIR, "mrl_baseline_v1_curvas.json"), "w", encoding="utf-8"), indent=2)
    return CKPT_PATH


def full_eval(ckpt):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    split = json.load(open(SPLIT_PATH, encoding="utf-8"))
    te = EyeDataset(files_of_subjects(split["test"]))
    te_l = DataLoader(te, batch_size=512, shuffle=False, num_workers=0)
    model = EyeCNN().to(device)
    model.load_state_dict(torch.load(ckpt, map_location=device)["model_state_dict"])
    crit = nn.BCEWithLogitsLoss()
    # Tiempo de inferencia (1000 imgs, GPU warmup)
    x0 = torch.randn(32, 1, IMG_SIZE, IMG_SIZE).to(device)
    with torch.no_grad():
        for _ in range(10):
            model(x0)
        if device.type == "cuda":
            torch.cuda.synchronize()
        t0 = time.time()
        N = 0
        for _ in range(32):
            model(x0)
            N += 32
        if device.type == "cuda":
            torch.cuda.synchronize()
    ms_img = (time.time() - t0) / N * 1000
    loss, probs, labels, metas = evaluate(model, te_l, device, crit)
    m = metrics_from(probs, labels)
    m.update({"test_loss": loss, "ms_por_imagen": ms_img, "device": str(device)})
    # Desgloses por sujeto y condiciones
    by = defaultdict(lambda: [[], []])
    for p, l, mt in zip(probs, labels, metas):
        by[("subject", mt["subject"])][0].append(p)
        by[("subject", mt["subject"])][1].append(l)
        for k in ("glasses", "refl", "light", "sensor"):
            by[(k, str(mt[k]))][0].append(p)
            by[(k, str(mt[k]))][1].append(l)
    m["desglose"] = {f"{k}={v}": {"n": len(pp), **metrics_from(pp, ll)}
                     for (k, v), (pp, ll) in sorted(by.items(), key=lambda kv: str(kv[0]))}
    json.dump(m, open(os.path.join(OUT_DIR, "mrl_baseline_v1_metricas_test.json"), "w", encoding="utf-8"), indent=2)
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items() if k != "desglose"}, indent=2, ensure_ascii=False))
    print(f"[INFO] inferencia: {ms_img:.2f} ms/imagen ({device})")
    return model, device


def rgb_probe(model, device):
    """Diagnostico IR->RGB con recortes propios OPEN/CLOSED (excluye PARTIAL/UNKNOWN). No ajusta nada."""
    man = [json.loads(l) for l in open(sorted(__import__("glob").glob("data/ocular_v2_derived/exp_*/manifest.jsonl"))[-1], encoding="utf-8")]
    sel = [r for r in man if r["label_manual"] in ("OPEN", "CLOSED")]
    model.eval()
    probs, labels = [], []
    with torch.no_grad():
        for r in sel:
            im = Image.open(r["crop_path"]).convert("L").resize((IMG_SIZE, IMG_SIZE), Image.BILINEAR)
            t = torch.from_numpy(np.asarray(im, dtype=np.float32) / 255.0).unsqueeze(0).unsqueeze(0).to(device)
            probs.append(float(torch.sigmoid(model(t)).item()))
            labels.append(1.0 if r["label_manual"] == "OPEN" else 0.0)
    m = metrics_from(probs, labels)
    m.update({"n": len(sel), "nota": "Diagnostico de dominio IR->RGB, 1 persona/sesion. No es generalizacion."})
    json.dump(m, open(os.path.join(OUT_DIR, "mrl_baseline_v1_rgb_probe.json"), "w", encoding="utf-8"), indent=2)
    print("[RGB-PROBE] " + json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items() if k != "nota"}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo-rgb", action="store_true")
    a = ap.parse_args()
    if a.solo_rgb:
        dv = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        mo = EyeCNN().to(dv)
        mo.load_state_dict(torch.load(CKPT_PATH, map_location=dv)["model_state_dict"])
        rgb_probe(mo, dv)
    else:
        ck = train()
        mo, dv = full_eval(ck)
        rgb_probe(mo, dv)

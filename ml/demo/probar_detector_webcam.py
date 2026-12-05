#!/usr/bin/env python3
"""Prueba visual del detector facial propio con webcam (sin reentrenar, sin test).
Reutiliza infer/nms/decode de entrenar_detector_facial_wider.py. Umbral fijo 0.5.
Teclas: 1/2/3/4/5/0 condicion, s = guardar foto anotada (a peticion), q = salir.
Uso real:  .venv\\Scripts\\python.exe ml/demo/probar_detector_webcam.py [--cam 0]
Autotest sin camara: ... --self-test 20
"""
import os, sys, json, time, argparse
from datetime import datetime
from collections import Counter
import numpy as np

import torch

_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _DIR)
sys.path.insert(0, os.path.join(os.path.dirname(_DIR), "entrenamiento"))
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("detw", os.path.join(os.path.dirname(_DIR),
                                     "entrenamiento", "entrenar_detector_facial_wider.py"))
detw = _ilu.module_from_spec(_spec); _spec.loader.exec_module(detw)

THR = 0.5  # fijo para la prueba; no ajustar para mejorar visualmente
CONDS = {"0": "normal", "1": "frente_habitual", "2": "cabeza_girada", "3": "cerca_lejos",
          "4": "gafas", "5": "iluminacion_diferente"}
HELP = "q=salir s=foto d=diagnostico 0-5=condicion"


def diagnose(model, img_t, device):
    """Candidatos pre-NMS y aceptados, sin cambiar el modelo. Solo lectura."""
    import statistics as st
    model.eval()
    with torch.no_grad():
        outs = model(img_t.unsqueeze(0).to(device))
    cand = []
    for s in detw.STRIDES:
        o = outs[s][0][0]
        A = len(detw.ANCHORS[s])
        sc = torch.sigmoid(o).permute(1, 2, 0).reshape(-1).tolist()
        cand.extend(sc)
    pre = [c for c in cand if c > 0.05]
    B, S = detw.infer(model, img_t, thr=THR)
    acc = sorted((float(x) for x in S.tolist()), reverse=True)
    import statistics as _st
    return {"n_pre": len(pre),
            "min": min(pre) if pre else 0.0, "med": _st.median(pre) if pre else 0.0,
            "max": max(pre) if pre else 0.0, "n_post": len(acc), "aceptadas": acc,
            "cajas": B.tolist()}


def preprocess(frame_bgr):
    import cv2
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    h0, w0 = rgb.shape[:2]
    im = cv2.resize(rgb, (detw.IN_W, detw.IN_H), interpolation=cv2.INTER_LINEAR)
    t = torch.from_numpy(im.astype(np.float32) / 255.0).permute(2, 0, 1)
    return (t - detw.MEAN) / detw.STD, w0, h0


def to_orig(boxes, w0, h0):
    sx, sy = w0 / detw.IN_W, h0 / detw.IN_H
    return [[b[0] * sx, b[1] * sy, b[2] * sx, b[3] * sy] for b in boxes]


class Session:
    def __init__(self, outdir, meta):
        self.outdir = outdir
        os.makedirs(outdir + "/snapshots", exist_ok=True)
        self.meta = meta
        self.n = 0
        self.n_det = 0
        self.hist_nfaces = Counter()
        self.infer_ms = []
        self.fps_t = []
        self.gaps = []
        self.cur_gap = 0
        self.by_cond = {}
        self.t0 = time.time()

    def frame(self, nfaces, ms, cond):
        self.n += 1
        self.infer_ms.append(ms)
        self.hist_nfaces[nfaces] += 1
        c = self.by_cond.setdefault(cond, {"frames": 0, "con_deteccion": 0})
        c["frames"] += 1
        if nfaces > 0:
            self.n_det += 1
            c["con_deteccion"] += 1
            if self.cur_gap:
                self.gaps.append(self.cur_gap); self.cur_gap = 0
        else:
            self.cur_gap += 1

    def close(self):
        import statistics as st
        if self.cur_gap:
            self.gaps.append(self.cur_gap)
        ms = sorted(self.infer_ms)
        rep = {"meta": self.meta, "inicio": self.meta["inicio"],
               "fin": datetime.now().astimezone().isoformat(),
               "frames": self.n, "frames_con_deteccion": self.n_det,
               "prop_con_deteccion": self.n_det / max(self.n, 1),
               "dist_ncaras": dict(self.hist_nfaces),
               "infer_ms": {"media": st.mean(ms), "mediana": st.median(ms),
                            "p95": ms[int(0.95 * (len(ms) - 1))]} if ms else {},
               "fps_medio": self.n / max(time.time() - self.t0, 1e-6),
               "intervalos_sin_deteccion": {"n": len(self.gaps), "frames": self.gaps},
               "por_condicion": self.by_cond,
               "nota": "Sin anotaciones de referencia: proporcion con deteccion NO es precision/recall."}
        json.dump(rep, open(self.outdir + "/session.jsonl", "w", encoding="utf-8"), indent=2)
        with open(self.outdir + "/INFORME.md", "w", encoding="utf-8") as f:
            f.write("# Sesion webcam detector seg2\n\n```json\n" + json.dumps(rep, indent=2, ensure_ascii=False) + "\n```\n")
        return rep


def run_camera(args):
    import cv2
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = detw.Detector().to(device)
    try:
        model.load_state_dict(torch.load(args.ckpt, map_location=device)["model_state_dict"])
    except Exception as e:
        print("[ERROR] checkpoint incompatible o ilegible: %s" % e)
        return 2
    model.eval()
    cap = cv2.VideoCapture(args.cam)
    if not cap.isOpened():
        print("[ERROR] no abre la camara %d" % args.cam)
        return 3
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    outdir = "experiments/webcam_detector_seg2/%s" % ts
    meta = {"inicio": datetime.now().astimezone().isoformat(), "ckpt": args.ckpt, "thr": THR,
            "cam": args.cam, "resolucion": [W, H], "device": str(device)}
    ses = Session(outdir, meta)
    print("INICIO sesion %s | cam=%d %dx%d | thr=%.2f" % (outdir, args.cam, W, H, THR))
    cond = "normal"
    diag = False
    prev_boxes = None
    t_fps = time.time(); n_fps = 0; fps = 0.0
    while True:
        ok, frame = cap.read()
        if not ok:
            print("[ERROR] fallo de captura")
            break
        t, w0, h0 = preprocess(frame)
        s = time.time()
        with torch.no_grad():
            B, S = detw.infer(model, t.to(device), thr=THR)
        ms = (time.time() - s) * 1000
        boxes = to_orig(B.tolist(), w0, h0)
        ses.frame(len(boxes), ms, cond)
        n_fps += 1
        if time.time() - t_fps >= 1.0:
            fps = n_fps / (time.time() - t_fps); n_fps = 0; t_fps = time.time()
        if boxes:
            for (x0, y0, x1, y1), sc in zip(boxes, S.tolist()):
                cv2.rectangle(frame, (int(x0), int(y0)), (int(x1), int(y1)), (0, 255, 0), 2)
                cv2.putText(frame, "%.4f %dx%d" % (sc, int(x1 - x0), int(y1 - y0)),
                            (int(x0), max(int(y0) - 6, 12)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
        else:
            cv2.putText(frame, "SIN DETECCION (thr=%.2f)" % THR, (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.putText(frame, "cond=%s caras=%d fps=%.1f infer=%.1fms thr=%.2f" % (cond, len(boxes), fps, ms, THR),
                    (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
        if diag:
            dg = diagnose(model, t, device)
            jit = ""
            cur = sorted([(round(b[0] + b[2]), round(b[1] + b[3])) for b in dg["cajas"]])
            if prev_boxes is not None and cur and prev_boxes:
                d = [abs(c[0] - p[0]) + abs(c[1] - p[1]) for c, p in zip(cur, prev_boxes)]
                jit = " jitter_px~%d" % int(sum(d) / len(d))
            prev_boxes = cur
            acc = " ".join("%.3f" % v for v in dg["aceptadas"][:6])
            lines = ["DIAG preNMS=%d postNMS=%d" % (dg["n_pre"], dg["n_post"]),
                     "cand min=%.3f med=%.3f max=%.4f" % (dg["min"], dg["med"], dg["max"]),
                     "acept: %s%s" % (acc if acc else "--", jit)]
            y = 88
            for ln in lines:
                cv2.putText(frame, ln, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 0), 2)
                y += 24
        cv2.imshow("Detector propio seg2 (q=salir, s=foto, d=diag, 0-5=condicion)", frame)
        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            break
        elif k == ord("d"):
            diag = not diag
            prev_boxes = None
            print("diagnostico %s" % ("ON" if diag else "OFF"))
        elif chr(k) in CONDS:
            cond = CONDS[chr(k)]
            print("condicion -> %s" % cond)
        elif k == ord("s"):
            p = "%s/snapshots/%s_%s.jpg" % (outdir, cond, datetime.now().strftime("%H%M%S"))
            cv2.imwrite(p, frame)
            print("foto guardada (a peticion): %s" % p)
    cap.release(); cv2.destroyAllWindows()
    rep = ses.close()
    print("FIN frames=%d con_deteccion=%d (%.2f) fps=%.1f" % (
        rep["frames"], rep["frames_con_deteccion"], rep["prop_con_deteccion"], rep["fps_medio"]))
    print("informe: %s/INFORME.md" % outdir)
    return 0


def self_test(n):
    """Sin camara ni GUI: frames sinteticos + logica de sesion y registro."""
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = detw.Detector().to(device)
    model.load_state_dict(torch.load("models/detector_facial.pth",
                                     map_location=device)["model_state_dict"])
    model.eval()
    rng = np.random.RandomState(0)
    outdir = "experiments/webcam_detector_seg2/selftest"
    ses = Session(outdir, {"inicio": datetime.now().astimezone().isoformat(), "ckpt": "best.pth",
                           "thr": THR, "cam": -1, "resolucion": [640, 480], "device": str(device),
                           "modo": "self-test sintetico"})
    for i in range(n):
        frame = (rng.rand(480, 640, 3) * 255).astype(np.uint8)
        t, w0, h0 = preprocess(frame)
        s = time.time()
        with torch.no_grad():
            B, S = detw.infer(model, t.to(device), thr=THR)
        ms = (time.time() - s) * 1000
        boxes = to_orig(B.tolist(), w0, h0)
        assert all(0 <= b[0] <= b[2] <= w0 and 0 <= b[1] <= b[3] <= h0 for b in boxes), "caja fuera de original"
        ses.frame(len(boxes), ms, "normal" if i % 2 == 0 else "frente_habitual")
    rep = ses.close()
    assert rep["frames"] == n and os.path.isfile(outdir + "/INFORME.md")
    print("SELF-TEST OK frames=%d con_det=%d p95=%.1fms" % (
        rep["frames"], rep["frames_con_deteccion"], rep["infer_ms"]["p95"]))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/detector_facial.pth")
    ap.add_argument("--cam", type=int, default=0)
    ap.add_argument("--self-test", type=int, default=0)
    a = ap.parse_args()
    sys.exit(self_test(a.self_test) if a.self_test else run_camera(a))

#!/usr/bin/env python3
"""Webcam: detector facial propio -> recorte -> 98 puntos propios. Solo visualizacion.
Teclas: 0-5 condicion, s=foto a peticion, q=salir. Sin auto-guardado de imagenes.
Uso: .venv\\Scripts\\python.exe ml/demo/probar_puntos_webcam.py [--cam 0]
Self-test: ... --self-test 5
"""
import os, sys, json, time, argparse
from datetime import datetime
from collections import Counter
import numpy as np
import torch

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
eye = _mod("entrenar_clasificador_mrl")
EYE_CKPT = "models/ocular_v2/mrl_baseline_v1.pth"


def clasificar_ojo(frame_gray, box, model, dev, lado_cara_px=0):
    import cv2
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(x0, 0), max(y0, 0)
    x1, y1 = min(x1, frame_gray.shape[1]), min(y1, frame_gray.shape[0])
    if x1 - x0 < 5 or y1 - y0 < 5:
        return "UNKNOWN", 0.0
    # Compuerta de calidad: caja degenerada (puntos colapsados, tipico con ojos
    # cerrados) -> UNKNOWN, nunca OPEN inventado. Umbral: alto < 6% del ancho facial.
    if lado_cara_px > 0 and (y1 - y0) < 0.06 * lado_cara_px:
        return "UNKNOWN", 0.0
    cr = cv2.resize(frame_gray[y0:y1, x0:x1], (64, 64), interpolation=cv2.INTER_LINEAR)
    t = torch.from_numpy(cr.astype(np.float32) / 255.0).unsqueeze(0).unsqueeze(0).to(dev)
    with torch.no_grad():
        p = float(torch.sigmoid(model(t)).item())
    return ("OPEN" if p > 0.5 else "CLOSED"), p

CONDS = {"0": "normal", "1": "frente", "2": "girada", "3": "cerca_lejos", "4": "gafas", "5": "luz"}


def load_puntos(ckpt_path, dev):
    sd = torch.load(ckpt_path, map_location=dev)
    arch = sd.get("cfg", {}).get("arch", "base")
    mp = (pts.PtsCNNBig() if arch == "big" else pts.PtsCNN()).to(dev)
    mp.load_state_dict(sd["model_state_dict"])
    mp.eval()
    return mp, arch


def crop_from_detbox(frame_rgb, box, margen=0.20):
    # Calibracion medida en 201 caras val de una sola cara:
    # lado_landmark = 0.788*lado_wider; centro_landmark = centro_wider + (0, +0.126*lado).
    # Convierte cajas estilo-detector (WIDER) a estilo-landmark antes del margen.
    H0, W0 = frame_rgb.shape[:2]
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    s0 = max(w, h)
    cx, cy, s0 = cx, cy + 0.126 * s0, 0.788 * s0
    s = s0 * (1 + 2 * margen)
    return max(cx - s / 2, 0), max(cy - s / 2, 0), min(s, W0), min(s, H0), s


def run(args):
    import cv2
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    df = det.Detector().to(dev)
    df.load_state_dict(torch.load("models/detector_facial.pth", map_location=dev)["model_state_dict"])
    df.eval()
    mp, arch = load_puntos(a.ckpt_pts, dev)
    print("puntos: %s (%s)" % (a.ckpt_pts, arch))
    me = eye.EyeCNN().to(dev)
    try:
        me.load_state_dict(torch.load(EYE_CKPT, map_location=dev)["model_state_dict"])
    except Exception as e:
        print("[ERROR] clasificador ocular incompatible: %s" % e); return 2
    me.eval()
    print("ojos: %s (p>0.5=OPEN)" % EYE_CKPT)
    cap = cv2.VideoCapture(args.cam)
    if not cap.isOpened():
        print("[ERROR] no abre camara %d" % args.cam); return 3
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    outdir = "experiments/webcam_puntos/%s" % ts
    os.makedirs(outdir + "/snapshots", exist_ok=True)
    cond, n, n_pts, ms_l, t0 = "normal", 0, 0, [], time.time()
    last_estados = ""
    print("INICIO %s thr=0.5" % outdir)
    t_fps, n_fps, fps = time.time(), 0, 0.0
    while True:
        ok, frame = cap.read()
        if not ok:
            print("[ERROR] captura"); break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        t, w0, h0 = rgb, frame.shape[1], frame.shape[0]
        im = cv2.resize(rgb, (640, 480), interpolation=cv2.INTER_LINEAR)
        tt = (torch.from_numpy(im.astype(np.float32) / 255.0).permute(2, 0, 1) - det.MEAN) / det.STD
        s = time.time()
        with torch.no_grad():
            B, S = det.infer(df, tt.to(dev), thr=0.5)
        n += 1
        drew = 0
        pares = [(b, s) for b, s in zip(B.tolist(), S.tolist())
                 if max((b[2] - b[0]) / 640 * w0, (b[3] - b[1]) / 480 * h0) >= a.min_lado]
        if not a.todas and len(pares) > 1:
            pares = [max(pares, key=lambda bs: bs[1])]  # conductor unico: mayor puntuacion
        for (x0, y0, x1, y1), sc in pares:
            bx, by = x0 / 640 * w0, y0 / 480 * h0
            bw, bh = (x1 - x0) / 640 * w0, (y1 - y0) / 480 * h0
            cx, cy, cw, ch, ss = crop_from_detbox(rgb, (bx, by, bw, bh))
            cr = cv2.resize(rgb[int(cy):int(cy + ch), int(cx):int(cx + cw)], (128, 128), interpolation=cv2.INTER_LINEAR)
            pt = (torch.from_numpy(cr.astype(np.float32) / 255.0).permute(2, 0, 1) - pts.MEAN) / pts.STD
            with torch.no_grad():
                pr = mp(pt.unsqueeze(0).to(dev)).cpu().numpy().flatten().reshape(98, 2)
            for j in range(98):
                px, py = (cx + pr[j][0] * ss), (cy + pr[j][1] * ss)
                cv2.circle(frame, (int(px), int(py)), 2, (0, 255, 0) if j >= 60 else (255, 0, 0), -1)
            ex = [cx + pr[j][0] * ss for j in list(range(60, 68)) + list(range(68, 76))]
            ey = [cy + pr[j][1] * ss for j in list(range(60, 68)) + list(range(68, 76))]
            cv2.rectangle(frame, (int(min(ex)), int(min(ey))), (int(max(ex)), int(max(ey))), (0, 255, 255), 2)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            estados = []
            for idx in (range(60, 68), range(68, 76)):
                ox = [cx + pr[j][0] * ss for j in idx]
                oy = [cy + pr[j][1] * ss for j in idx]
                mx0, my0, mx1, my1 = min(ox), min(oy), max(ox), max(oy)
                mw, mh = max(mx1 - mx0, 1), max(my1 - my0, 1)
                m = 0.20 * max(mw, mh)
                lab, p = clasificar_ojo(gray, (mx0 - m, my0 - m, mx1 + m, my1 + m), me, dev)
                estados.append("%s %.2f" % (lab, p))
                col = (0, 255, 0) if lab == "OPEN" else ((0, 0, 255) if lab == "CLOSED" else (200, 200, 200))
                cv2.rectangle(frame, (int(mx0 - m), int(my0 - m)), (int(mx1 + m), int(my1 + m)), col, 2)
                cv2.putText(frame, "%s %.2f" % (lab, p), (int(mx0 - m), max(int(my0 - m) - 6, 12)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2)
            drew += 1
            last_estados = "L:%s R:%s" % (estados[0], estados[1]) if len(estados) == 2 else ""
        ms = (time.time() - s) * 1000
        ms_l.append(ms); n_pts += drew
        n_fps += 1
        if time.time() - t_fps >= 1.0:
            fps = n_fps / (time.time() - t_fps); n_fps = 0; t_fps = time.time()
        cv2.putText(frame, "cond=%s caras=%d pts=%d fps=%.1f ms=%.0f %s" % (cond, len(B), drew, fps, ms, last_estados if drew else ""),
                    (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        if not len(B):
            cv2.putText(frame, "SIN DETECCION", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.imshow("Puntos propios (q/s/0-5)", frame)
        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            break
        elif chr(k) in CONDS:
            cond = CONDS[chr(k)]; print("cond -> %s" % cond)
        elif k == ord("s"):
            p = "%s/snapshots/%s_%s.jpg" % (outdir, cond, datetime.now().strftime("%H%M%S"))
            cv2.imwrite(p, frame); print("foto: %s" % p)
    cap.release(); cv2.destroyAllWindows()
    rep = {"frames": n, "frames_con_puntos": n_pts, "ms_mediana": sorted(ms_l)[len(ms_l)//2] if ms_l else 0,
           "fin": datetime.now().astimezone().isoformat()}
    json.dump(rep, open(outdir + "/session.jsonl", "w"), indent=2)
    print("FIN frames=%d con_puntos=%d informe=%s" % (n, n_pts, outdir))
    return 0


def self_test(n):
    import cv2
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    df = det.Detector().to(dev)
    df.load_state_dict(torch.load("models/detector_facial.pth", map_location=dev)["model_state_dict"])
    df.eval()
    mp, arch = load_puntos(a.ckpt_pts, dev)
    print("puntos: %s (%s)" % (a.ckpt_pts, arch))
    rng = np.random.RandomState(1)
    for i in range(n):
        rgb = (rng.rand(240, 320, 3) * 255).astype(np.uint8)
        im = cv2.resize(rgb, (640, 480), interpolation=cv2.INTER_LINEAR)
        tt = (torch.from_numpy(im.astype(np.float32) / 255.0).permute(2, 0, 1) - det.MEAN) / det.STD
        with torch.no_grad():
            B, S = det.infer(df, tt.to(dev), thr=0.5)
            if len(B):
                x0, y0, x1, y1 = B[0].tolist()
                cr = cv2.resize(rgb, (128, 128), interpolation=cv2.INTER_LINEAR)
                pt = (torch.from_numpy(cr.astype(np.float32) / 255.0).permute(2, 0, 1) - pts.MEAN) / pts.STD
                pr = mp(pt.unsqueeze(0).to(dev)).cpu().numpy()
                assert pr.shape == (1, 196) and np.isfinite(pr).all()
    print("SELF-TEST OK (%d frames, pipeline detector->puntos)" % n)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cam", type=int, default=0)
    ap.add_argument("--self-test", type=int, default=0)
    ap.add_argument("--ckpt-pts", default="models/ocular_v2/puntos_wing_seg1/best.pth")
    ap.add_argument("--min-lado", type=float, default=60.0,
                    help="Ignora caras detectadas con lado menor (px en imagen original). Filtra fantasmas sin tocar el modelo.")
    ap.add_argument("--todas", action="store_true",
                    help="Muestra todas las caras (por defecto solo la de mayor puntuacion: escenario conductor unico)")
    a = ap.parse_args()
    sys.exit(self_test(a.self_test) if a.self_test else run(a))

#!/usr/bin/env python3
"""Prototipo somnolencia 1 persona: detector propio + puntos propios + binario RGB propio.
Mide score de apertura por ojo + reporte temporal (parpadeos/min, % cerrado 60 s, alerta).
Teclas: q=salir (+reporte), r=reporte parcial, s=snapshot, p=puntos (mostrar/ocultar 98).
Uso: .venv\\Scripts\\python.exe ml/demo/probar_somnolencia_webcam.py [--cam 1]
"""
import os, sys, json, time, argparse
from datetime import datetime
from collections import deque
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

BIN_CKPT = "models/ocular_v2/clasif_binario_s01/best.pth"
VENTANA_S = 60.0
UMBRAL_CIERRE = 0.5
UMBRAL_PERCLOS = 0.2  # >=80 % cerrado: metrica estandar de somnolencia
ALERTA_CIERRE_SEGUIDO_S = 2.0
SUAVE_N = 5
WIN = "Somnolencia demo (q/r/s/m)"
_BEEP_CADA_S = 3.0

try:
    import winsound

    def beep():
        try:
            winsound.Beep(880, 350)
        except Exception:
            pass
except Exception:
    import time as _t

    def beep():
        print("\a", end="", flush=True)


def _win_size(fb_w, fb_h):
    try:
        import cv2
        _x, _y, ww, wh = cv2.getWindowImageRect(WIN)
        if ww > 50 and wh > 50:
            return int(ww), int(wh)
    except Exception:
        pass
    return fb_w, fb_h


def build_canvas(frame_bgr, info):
    """Una sola escala (aspecto preservado) + letterbox + panel lateral."""
    import cv2
    h0, w0 = frame_bgr.shape[:2]
    win_w, win_h = _win_size(1120, 620)
    win_w, win_h = max(int(win_w), 700), max(int(win_h), 400)
    panel_w = max(320, min(520, int(win_w * 0.37)))
    area_w = max(win_w - panel_w, 200)
    scale = min(area_w / w0, win_h / h0)
    scale = max(0.05, min(scale, 5.0))
    dw, dh = int(w0 * scale), int(h0 * scale)
    img = cv2.resize(frame_bgr, (dw, dh),
                     interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR)
    canvas = np.full((win_h, win_w, 3), 18, dtype=np.uint8)
    oy, ox = (win_h - dh) // 2, (area_w - dw) // 2
    canvas[oy:oy + dh, ox:ox + dw] = img
    panel = np.full((win_h, panel_w, 3), 28, dtype=np.uint8)
    y, lh = 26, 24

    def text(line, color=(255, 255, 255), sc=0.55, th=1):
        nonlocal y
        if y < win_h - 8:
            cv2.putText(panel, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, sc, color, th, cv2.LINE_AA)
        y += lh

    def sep():
        nonlocal y
        if y < win_h - 8:
            cv2.line(panel, (10, y - 14), (panel_w - 10, y - 14), (70, 70, 70), 1)
        y += 4

    def plot_60s():
        """Serie conjunta 60 s: IZQ cian, DER amarillo, umbral en rojo."""
        nonlocal y
        datos = info.get("hist_ojos") or []
        t_now = info.get("t_now", 0.0)
        h = win_h - y - 66
        if h < 50 or panel_w < 200:
            return
        w = panel_w - 24
        x0, y0 = 12, y
        cv2.rectangle(panel, (x0, y0), (x0 + w, y0 + h), (40, 40, 40), -1)
        cv2.rectangle(panel, (x0, y0), (x0 + w, y0 + h), (70, 70, 70), 1)
        yt = int(y0 + h * (1 - UMBRAL_CIERRE))
        cv2.line(panel, (x0, yt), (x0 + w, yt), (0, 0, 200), 1)
        cv2.putText(panel, "60s: IZQ(cian) DER(amarillo)", (x0 + 4, y0 + 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (180, 180, 180), 1, cv2.LINE_AA)
        for serie, col in ((0, (255, 255, 0)), (1, (0, 255, 255))):
            prev = None
            for (t, pl, pr) in datos:
                v = pl if serie == 0 else pr
                if v is None or t_now - t > VENTANA_S:
                    prev = None
                    continue
                x = int(x0 + w * (1 - (t_now - t) / VENTANA_S))
                yy = int(y0 + h * (1 - max(0.0, min(1.0, v))))
                if prev is not None:
                    cv2.line(panel, prev, (x, yy), col, 2)
                prev = (x, yy)
        y = y0 + h + 12

    def barra(p, w=180):
        nonlocal y
        if y > win_h - 8 or p is None:
            y += lh
            return
        x0 = 12
        cv2.rectangle(panel, (x0, y - 12), (x0 + w, y + 2), (70, 70, 70), 1)
        bw = int(w * max(0.0, min(1.0, p)))
        col = (0, 200, 0) if p >= UMBRAL_CIERRE else (0, 0, 230)
        cv2.rectangle(panel, (x0, y - 12), (x0 + bw, y + 2), col, -1)
        y += lh

    alerta = info.get("alerta", False)
    text("CENTINELA VIAL - DEMO", (0, 255, 255), 0.62, 2)
    text("APERTURA" if not alerta else "*** ALERTA SOMNOLENCIA ***",
         (0, 255, 0) if not alerta else (0, 0, 255), 0.6, 2)
    sep()
    pl, pr = info.get("p_l"), info.get("p_r")
    text("Ojo IZQ: %s" % ("%.2f" % pl if pl is not None else "SIN-DATO"))
    barra(pl)
    text("Ojo DER: %s" % ("%.2f" % pr if pr is not None else "SIN-DATO"))
    barra(pr)
    sep()
    text("Apertura media: %.2f" % info.get("psu", 0.0))
    text("Cerrado 60s: %.0f%%" % info.get("pct", 0.0))
    text("Parpadeos: %d  Micro: %d" % (info.get("parpadeos", 0), info.get("microsuenos", 0)))
    text("PERCLOS80: %.0f%%" % info.get("perclos", 0.0))
    text("Cierre seguido: %.1f s" % info.get("t_cierre", 0.0))
    text("FPS: %.1f  ms: %.0f" % (info.get("fps", 0.0), info.get("ms", 0.0)))
    sep()
    plot_60s()
    text("q=salir r=reporte s=foto p=puntos", (200, 200, 200), 0.5, 1)
    text("m=silenciar [%s]" % ("OFF" if info.get("mute") else "ON"), (200, 200, 200), 0.5, 1)
    canvas[:, area_w:area_w + panel_w] = panel[:, :min(panel_w, win_w - area_w)]
    return canvas


class OjoBin(torch.nn.Module):
    def __init__(self):
        super().__init__()
        def blk(ci, co):
            return torch.nn.Sequential(torch.nn.Conv2d(ci, co, 3, padding=1),
                                       torch.nn.BatchNorm2d(co), torch.nn.ReLU(inplace=True),
                                       torch.nn.MaxPool2d(2))
        self.f = torch.nn.Sequential(blk(3, 32), blk(32, 64), blk(64, 128))
        self.fc = torch.nn.Sequential(torch.nn.Flatten(), torch.nn.Linear(128 * 8 * 8, 256),
                                      torch.nn.ReLU(inplace=True), torch.nn.Dropout(0.4),
                                      torch.nn.Linear(256, 2))
    def forward(self, x):
        return self.fc(self.f(x))


def crop_from_detbox(frame_rgb, box, margen=0.20):
    H0, W0 = frame_rgb.shape[:2]
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    s0 = max(w, h)
    cx, cy, s0 = cx, cy + 0.126 * s0, 0.788 * s0
    s = s0 * (1 + 2 * margen)
    return max(cx - s / 2, 0), max(cy - s / 2, 0), min(s, W0), min(s, H0), s


def score_ojo(frame_rgb, box, model, dev, lado_cara_px=0):
    import cv2
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(x0, 0), max(y0, 0)
    x1, y1 = min(x1, frame_rgb.shape[1]), min(y1, frame_rgb.shape[0])
    if x1 - x0 < 5 or y1 - y0 < 5:
        return None
    if lado_cara_px > 0 and (y1 - y0) < 0.06 * lado_cara_px:
        return None  # caja degenerada -> sin dato, nunca inventar
    cr = cv2.resize(frame_rgb[y0:y1, x0:x1], (64, 64), interpolation=cv2.INTER_LINEAR)
    t = torch.from_numpy(cr.astype(np.float32) / 255.0).permute(2, 0, 1)
    t = ((t - 0.5) / 0.5).unsqueeze(0).to(dev)
    with torch.no_grad():
        p = float(torch.softmax(model(t), 1)[0][0].item())  # p(OPEN)
    return p


def reporte(hist, t_now, parpadeos):
    rec = [(t, p) for (t, p) in hist if t_now - t <= VENTANA_S]
    if not rec:
        return {"ventana_s": VENTANA_S, "n": 0}
    cerr = sum(1 for (_, p) in rec if p < UMBRAL_CIERRE)
    pc80 = sum(1 for (_, p) in rec if p < UMBRAL_PERCLOS)
    return {"ventana_s": VENTANA_S, "n": len(rec),
            "p_apertura_media": sum(p for (_, p) in rec) / len(rec),
            "pct_cerrado": 100.0 * cerr / len(rec),
            "perclos80": 100.0 * pc80 / len(rec),
            "parpadeos": parpadeos}


def serie_minuto(minutos, t_parpadeos, t0):
    """Agregados por minuto de sesion: apertura, % cerrado, PERCLOS80, parpadeos."""
    rows = []
    for m in sorted(minutos):
        ps = minutos[m]
        if not ps:
            continue
        rows.append({"minuto": m,
                     "apertura_media": round(sum(ps) / len(ps), 3),
                     "pct_cerrado": round(100.0 * sum(1 for p in ps if p < UMBRAL_CIERRE) / len(ps), 1),
                     "perclos80": round(100.0 * sum(1 for p in ps if p < UMBRAL_PERCLOS) / len(ps), 1),
                     "parpadeos": sum(1 for t in t_parpadeos if int((t - t0) // 60) == m)})
    return rows


def run(args):
    import cv2
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    df = det.Detector().to(dev)
    df.load_state_dict(torch.load("models/detector_facial.pth",
                                  map_location=dev)["model_state_dict"])
    df.eval()
    sd = torch.load(BIN_CKPT, map_location=dev)
    me = OjoBin().to(dev); me.load_state_dict(sd["model_state_dict"]); me.eval()
    print("binario: %s (ep %s)" % (BIN_CKPT, sd.get("epoch")))
    sdp = torch.load("models/ocular_v2/puntos_wing_seg1/best.pth", map_location=dev)
    arch = sdp.get("cfg", {}).get("arch", "base")
    mp = (pts.PtsCNNBig() if arch == "big" else pts.PtsCNN()).to(dev)
    mp.load_state_dict(sdp["model_state_dict"]); mp.eval()
    fuente = args.cam
    try:
        fuente = int(args.cam)
    except (TypeError, ValueError):
        pass  # URL de stream (http://<ip>:81/stream del ESP32)
    cap = cv2.VideoCapture(fuente)
    if not cap.isOpened():
        print("[ERROR] no abre fuente %s" % args.cam); return 3
    print("fuente: %s" % ("stream %s" % fuente if isinstance(fuente, str) else "camara %d" % fuente))
    suav = deque(maxlen=SUAVE_N)
    hist = deque()  # (t, p_media_ojos)
    hist_ojos = deque()  # (t, p_izq, p_der) para el grafico 60 s
    alertas = 0
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    outdir = "experiments/demo_somnolencia/%s/%s" % (args.estudiante, ts)
    os.makedirs(outdir + "/snapshots", exist_ok=True)
    parpadeos, estaba_abierto = 0, True
    microsuenos, prolongados = 0, 0
    cierre_max, n_dato = 0.0, 0
    eventos, t_parpadeos, minutos = [], [], {}
    episodio = None
    t_cierre_ini, frames, t0 = None, 0, time.time()
    fps, n_fps, t_fps, ms, mute, last_beep = 0.0, 0, time.time(), 0.0, False, 0.0
    ver_puntos = True
    esp, alerta_prev = None, False
    if args.puerto:
        try:
            espmod = _mod("alerta_esp32")
            esp = espmod.AlertaESP32(args.puerto)
            print("ESP32: %s" % args.puerto)
        except Exception as e:
            print("[AVISO] sin ESP32 (%s); demo sigue sin LED" % e)
    print("INICIO %s | q=salir r=reporte s=foto m=silenciar p=puntos" % outdir)
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)  # ventana redimensionable: el canvas se reajusta sin estirar
    cv2.resizeWindow(WIN, 1120, 620)
    while True:
        ok, frame = cap.read()
        if not ok:
            print("[ERROR] captura"); break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        w0, h0 = frame.shape[1], frame.shape[0]
        im = cv2.resize(rgb, (640, 480), interpolation=cv2.INTER_LINEAR)
        tt = (torch.from_numpy(im.astype(np.float32) / 255.0).permute(2, 0, 1) - det.MEAN) / det.STD
        with torch.no_grad():
            B, S = det.infer(df, tt.to(dev), thr=0.5)
        pares = [(b, s) for b, s in zip(B.tolist(), S.tolist())
                 if max((b[2] - b[0]) / 640 * w0, (b[3] - b[1]) / 480 * h0) >= 60.0]
        if len(pares) > 1:
            pares = [max(pares, key=lambda bs: bs[1])]
        txt_estado, alerta = "SIN ROSTRO", False
        info = {"alerta": False, "p_l": None, "p_r": None, "psu": 0.0, "pct": 0.0,
                "parpadeos": parpadeos, "t_cierre": 0.0, "fps": fps, "ms": ms,
                "mute": mute}
        t_loop = time.time()
        if pares:
            (x0, y0, x1, y1), sc = pares[0]
            bx, by = x0 / 640 * w0, y0 / 480 * h0
            bw, bh = (x1 - x0) / 640 * w0, (y1 - y0) / 480 * h0
            lado = max(bw, bh)
            cv2.rectangle(frame, (int(bx), int(by)), (int(bx + bw), int(by + bh)), (255, 0, 0), 2)
            cv2.putText(frame, "ROSTRO %.2f" % sc, (int(bx), max(int(by) - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 0, 0), 2)
            cx, cy, cw, ch, ss = crop_from_detbox(rgb, (bx, by, bw, bh))
            cr = cv2.resize(rgb[int(cy):int(cy + ch), int(cx):int(cx + cw)], (128, 128),
                            interpolation=cv2.INTER_LINEAR)
            pt = (torch.from_numpy(cr.astype(np.float32) / 255.0).permute(2, 0, 1) - pts.MEAN) / pts.STD
            with torch.no_grad():
                pr = mp(pt.unsqueeze(0).to(dev)).cpu().numpy().flatten().reshape(98, 2)
            if ver_puntos:
                for j in range(98):
                    px, py = int(cx + pr[j][0] * ss), int(cy + pr[j][1] * ss)
                    cv2.circle(frame, (px, py), 2, (0, 255, 0) if j >= 60 else (255, 0, 0), -1)
            ps = []
            for idx, tag in ((range(60, 68), "L"), (range(68, 76), "R")):
                ox = [cx + pr[j][0] * ss for j in idx]
                oy = [cy + pr[j][1] * ss for j in idx]
                mx0, my0, mx1, my1 = min(ox), min(oy), max(ox), max(oy)
                m = 0.20 * max(max(mx1 - mx0, 1), max(my1 - my0, 1))
                p = score_ojo(rgb, (mx0 - m, my0 - m, mx1 + m, my1 + m), me, dev, lado)
                col = (200, 200, 200)
                if p is not None:
                    ps.append(p)
                    lab = "OPEN" if p >= UMBRAL_CIERRE else "CLOSED"
                    col = (0, 255, 0) if lab == "OPEN" else (0, 0, 255)
                else:
                    lab = "SIN-DATO"
                if tag == "L":
                    info["p_l"] = p
                else:
                    info["p_r"] = p
                cv2.rectangle(frame, (int(mx0 - m), int(my0 - m)), (int(mx1 + m), int(my1 + m)), col, 2)
                cv2.putText(frame, "%s %s%s" % (tag, lab, (" %.2f" % p) if p is not None else ""),
                            (int(mx0 - m), max(int(my0 - m) - 6, 12)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2)
            if ps:
                n_dato += 1
                pm = sum(ps) / len(ps)
                suav.append(pm)
                psu = sum(suav) / len(suav)
                t_now = time.time()
                hist.append((t_now, psu))
                minutos.setdefault(int((t_now - t0) // 60), []).append(psu)
                hist_ojos.append((t_now, info["p_l"], info["p_r"]))
                while hist_ojos and t_now - hist_ojos[0][0] > VENTANA_S:
                    hist_ojos.popleft()
                while hist and t_now - hist[0][0] > VENTANA_S:
                    hist.popleft()
                abierto = psu >= UMBRAL_CIERRE
                if estaba_abierto and not abierto:
                    t_cierre_ini = t_now
                if not estaba_abierto and abierto:
                    if t_cierre_ini:
                        dur = t_now - t_cierre_ini
                        cierre_max = max(cierre_max, dur)
                        if 0.08 <= dur < 0.4:
                            parpadeos += 1  # parpadeo normal
                            t_parpadeos.append(t_now)
                        elif 0.4 <= dur <= 2.0:
                            microsuenos += 1  # posible microsueno
                        elif dur > 2.0:
                            prolongados += 1  # cierre prolongado
                    t_cierre_ini = None
                estaba_abierto = abierto
                rep = reporte(hist, t_now, parpadeos)
                info.update({"psu": psu, "pct": rep.get("pct_cerrado", 0),
                             "parpadeos": parpadeos, "microsuenos": microsuenos,
                             "perclos": rep.get("perclos80", 0),
                             "t_cierre": (t_now - t_cierre_ini) if t_cierre_ini and not abierto else 0.0})
                causa = None
                if t_cierre_ini and t_now - t_cierre_ini >= ALERTA_CIERRE_SEGUIDO_S:
                    causa = "cierre_prolongado"
                elif rep.get("pct_cerrado", 0) > 40:
                    causa = "pct_alto"
                if (t_cierre_ini and t_now - t_cierre_ini >= ALERTA_CIERRE_SEGUIDO_S) or \
                   rep.get("pct_cerrado", 0) > 40:
                    alerta = True
                info["alerta"] = alerta
                if alerta and episodio is None:
                    episodio = {"inicio": round(t_now - t0, 1), "causa": causa or "pct_alto"}
                if not alerta and episodio is not None:
                    episodio["fin"] = round(t_now - t0, 1)
                    episodio["duracion_s"] = round(t_now - t0 - episodio["inicio"], 1)
                    eventos.append(episodio); episodio = None
                if alerta and not alerta_prev:
                    alertas += 1
                if esp is not None and alerta != alerta_prev:
                    esp.avisar("ALERT" if alerta else "CLEAR")
                    alerta_prev = alerta
                if alerta and not mute and t_now - last_beep >= _BEEP_CADA_S:
                    beep(); last_beep = t_now
        info["fps"] = fps; info["ms"] = ms
        info["hist_ojos"] = list(hist_ojos); info["t_now"] = time.time()
        cv2.imshow(WIN, build_canvas(frame, info))
        n_fps += 1
        if time.time() - t_fps >= 1.0:
            fps = n_fps / (time.time() - t_fps); n_fps = 0; t_fps = time.time()
        ms = (time.time() - t_loop) * 1000
        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            break
        elif k == ord("r"):
            _r = reporte(hist, time.time(), parpadeos)
            _r.update({"microsuenos": microsuenos, "prolongados": prolongados,
                       "episodios": len(eventos)})
            print(json.dumps(_r, indent=2))
        elif k == ord("s"):
            p = "%s/snapshots/%s.jpg" % (outdir, datetime.now().strftime("%H%M%S"))
            cv2.imwrite(p, frame); print("foto: %s" % p)
        elif k == ord("m"):
            mute = not mute; print("sonido: %s" % ("OFF" if mute else "ON"))
        elif k == ord("p"):
            ver_puntos = not ver_puntos; print("puntos: %s" % ("ON" if ver_puntos else "OFF"))
        frames += 1
    cap.release(); cv2.destroyAllWindows()
    if esp is not None:
        esp.cerrar()
    t_fin = time.time()
    if episodio is not None:
        episodio["fin"] = round(t_fin - t0, 1)
        episodio["duracion_s"] = round(t_fin - t0 - episodio["inicio"], 1)
        eventos.append(episodio)
    rep = reporte(hist, t_fin, parpadeos)
    dur_s = round(t_fin - t0, 1)
    rep.update({"estudiante": args.estudiante, "frames": frames,
                "frames_con_dato": n_dato,
                "pct_sin_rostro": round(100.0 * (frames - n_dato) / max(frames, 1), 1),
                "duracion_s": dur_s, "alertas": alertas,
                "microsuenos": microsuenos, "prolongados": prolongados,
                "cierre_max_s": round(cierre_max, 2),
                "n_eventos": len(eventos),
                "fin": datetime.now().astimezone().isoformat()})
    json.dump(rep, open(outdir + "/reporte.json", "w"), indent=2)
    import csv
    with open(outdir + "/eventos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["inicio_s", "fin_s", "duracion_s", "causa"])
        w.writeheader()
        for e in eventos:
            w.writerow({"inicio_s": e["inicio"], "fin_s": e["fin"],
                        "duracion_s": e["duracion_s"], "causa": e["causa"]})
    with open(outdir + "/serie_minuto.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["minuto", "apertura_media", "pct_cerrado",
                                          "perclos80", "parpadeos"])
        w.writeheader()
        w.writerows(serie_minuto(minutos, t_parpadeos, t0))
    with open(outdir + "/reporte.md", "w", encoding="utf-8") as f:
        f.write("# Reporte de sesion - %s\n\n" % args.estudiante)
        f.write("Fecha: %s | Duracion: %.0f s | Frames: %d (sin rostro: %.1f %%)\n\n" % (
            rep["fin"], dur_s, frames, rep["pct_sin_rostro"]))
        f.write("## Metricas (ventana 60 s)\n\n")
        f.write("- Apertura media: %.2f | %% cerrado: %.0f | PERCLOS80: %.0f\n" % (
            rep.get("p_apertura_media", 0.0), rep.get("pct_cerrado", 0.0),
            rep.get("perclos80", 0.0)))
        f.write("- Parpadeos: %d | Microsuenos (0.4-2 s): %d | Prolongados (>2 s): %d\n" % (
            parpadeos, microsuenos, prolongados))
        f.write("- Cierre maximo: %.1f s | Alertas: %d en %d episodios\n\n" % (
            cierre_max, alertas, len(eventos)))
        f.write("## Episodios de alerta\n\n")
        if eventos:
            f.write("| Inicio (s) | Fin (s) | Duracion (s) | Causa |\n|---|---|---|---|\n")
            for e in eventos:
                f.write("| %.1f | %.1f | %.1f | %s |\n" % (
                    e["inicio"], e["fin"], e["duracion_s"], e["causa"]))
        else:
            f.write("Sin episodios.\n"
                    if dur_s >= VENTANA_S else
                    "Sin episodios (sesion corta: menos de 60 s).\n")
        f.write("\nPERCLOS80 = %% de tiempo con ojos >=80 %% cerrados "
                "(metrica estandar de somnolencia).\n")
    # Historial comparable por estudiante (migra columnas nuevas si falta)
    hcsv = "experiments/demo_somnolencia/%s/historial.csv" % args.estudiante
    cols = ["sesion", "fin", "duracion_s", "n", "p_apertura_media",
            "pct_cerrado", "parpadeos", "alertas", "microsuenos",
            "prolongados", "perclos80", "pct_sin_rostro"]
    filas_previas = []
    compatible = False
    if os.path.isfile(hcsv):
        with open(hcsv, encoding="utf-8") as f:
            rd = csv.DictReader(f)
            if set(cols) <= set(rd.fieldnames or []):
                compatible = True  # anexar directo
            else:
                filas_previas = [{c: r.get(c, "") for c in cols} for r in rd]
    with open(hcsv, "w" if not compatible else "a", newline="",
              encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        if not compatible:
            w.writeheader()
            w.writerows(filas_previas)
        w.writerow({"sesion": ts, "fin": rep["fin"], "duracion_s": rep["duracion_s"],
                    "n": rep.get("n", 0),
                    "p_apertura_media": round(rep.get("p_apertura_media", 0.0), 3),
                    "pct_cerrado": round(rep.get("pct_cerrado", 0.0), 1),
                    "parpadeos": parpadeos, "alertas": alertas,
                    "microsuenos": microsuenos, "prolongados": prolongados,
                    "perclos80": round(rep.get("perclos80", 0.0), 1),
                    "pct_sin_rostro": rep["pct_sin_rostro"]})
    print("FIN estudiante=%s frames=%d alertas=%d reporte=%s/reporte.json" % (
        args.estudiante, frames, alertas, outdir))
    try:
        rows = list(csv.DictReader(open(hcsv, encoding="utf-8")))
        print("Historial %s (%d sesiones):" % (args.estudiante, len(rows)))
        for r in rows[-5:]:
            print("  %(sesion)s | %(duracion_s)ss | ap=%(p_apertura_media)s | "
                  "cerr=%(pct_cerrado)s%% | parp=%(parpadeos)s | alertas=%(alertas)s" % r)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cam", default="0",
                    help="Indice de camara (0) o URL de stream ESP32 (http://<ip>:81/stream)")
    ap.add_argument("--puerto", default=None,
                    help="Puerto serie del ESP32-S3 (p. ej. COM5). Sin el, demo sin LED.")
    ap.add_argument("--estudiante", default="demo",
                    help="ID del estudiante para el reporte y el historial.")
    a = ap.parse_args()
    sys.exit(run(a))

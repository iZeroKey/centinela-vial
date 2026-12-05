#!/usr/bin/env python3
"""
Anotacion manual ocular v2 — guia lateral siempre visible + dibujo interactivo.
Convencion: left/right segun posicion visual en la imagen.
Solo se modifica este archivo. No toca fotos originales ni otras sesiones.
"""
import os
import json
import time
import sys

import cv2
import numpy as np

ANN_DIR = "data/ocular_v2_annotations"
SCHEMA_DOC = os.path.join(ANN_DIR, "ANOTACIONES_SCHEMA.md")
RAW_DIR = "data/ocular_v2_raw"
os.makedirs(ANN_DIR, exist_ok=True)

CONVENTION = (
    "Convencion de ojos: 'left' = ojo que aparece a la izquierda en la imagen; "
    "'right' = ojo que aparece a la derecha en la imagen (perspectiva del espectador).\n"
    "Etiquetas por ojo: OPEN, PARTIAL, CLOSED, UNKNOWN.\n"
    "UNKNOWN no equivale a CLOSED. Si un ojo esta ocluido, borroso o fuera de imagen, "
    "se marca UNKNOWN con indicador de visibilidad, no se inventa CLOSED.\n"
    "Coordenadas: (x, y, w, h) en pixeles de la imagen original, origen arriba-izquierda."
)

SCHEMA_NOTE = ("SCHEMA JSONL (una linea por registro): image_path_rel como clave unica; "
               "image_id; session_id; participante; secuencia; timestamp_annotated; resolution; condition_registered; "
               "face_box; left_eye_box; right_eye_box; left_label; right_label; gaze_left; gaze_right; "
               "visibility_flags (left_occluded, right_occluded, left_blurry, right_blurry); "
               "quality_notes; motivo_inutil; desacuerdo; revisiones; reviewed; status (pending/annotated/rejected/review_needed).")

# Colores BGR consistentes para cajas provisionales y definitivas
COLOR_FACE = (0, 255, 0)      # verde
COLOR_LEFT = (255, 0, 0)      # azul
COLOR_RIGHT = (0, 0, 255)     # rojo
COLOR_MAP = {"face": COLOR_FACE, "left": COLOR_LEFT, "right": COLOR_RIGHT}

# Layout visual
IMG_MAX_W = 800
IMG_MAX_H = 700
PANEL_W = 470

window_name = "Anotador ocular v2 — imagen + guia lateral"


class Annotator:
    def __init__(self, session_dir=None):
        self.session_dir = session_dir
        self.images = []
        self.idx = 0
        self.annotations = {}
        self.current = {}
        self.annotation_file = None
        self.current_path_key = None
        self.candidatos = {}  # pre-anotado temporal: fname -> {face_box, left_eye_box, right_eye_box}

    def load_session_images(self, session_id_or_path):
        if os.path.isdir(session_id_or_path):
            self.session_dir = session_id_or_path
        else:
            self.session_dir = os.path.join(RAW_DIR, session_id_or_path)
        if not os.path.isdir(self.session_dir):
            print(f"[ERROR] No existe sesion: {self.session_dir}")
            return False
        self.images = sorted([f for f in os.listdir(self.session_dir)
                              if f.lower().endswith((".jpg", ".jpeg", ".png"))])
        self.idx = 0
        ann_file = os.path.join(ANN_DIR, f"annotations_{os.path.basename(self.session_dir)}.jsonl")
        self.annotation_file = ann_file
        # R2: participante/secuencia desde session_meta.json (compatible: ausente -> "desconocido")
        self.sesion_info = {"participante": "desconocido", "secuencia": "desconocida"}
        meta_path = os.path.join(self.session_dir, "session_meta.json")
        if os.path.isfile(meta_path):
            try:
                _m = json.load(open(meta_path, encoding="utf-8-sig"))
                self.sesion_info["participante"] = _m.get("participante", "desconocido")
                self.sesion_info["secuencia"] = _m.get("secuencia", "desconocida")
            except Exception:
                pass
        # R2-pre: candidatos temporales (verificacion humana obligatoria)
        cand_path = os.path.join(ANN_DIR, f"candidatos_{os.path.basename(self.session_dir)}.json")
        if os.path.isfile(cand_path):
            try:
                _c = json.load(open(cand_path, encoding="utf-8"))
                self.candidatos = _c.get("cajas", {}) or {}
                print(f"[INFO] Candidatas cargadas: {len(self.candidatos)} (requieren A/verificacion)")
            except Exception:
                pass
        if os.path.isfile(ann_file):
            with open(ann_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        rec = json.loads(line)
                        key = rec.get("image_path_rel")
                        if key:
                            rec.pop("_drawing_box_type", None)
                            self.annotations[key] = rec
        print(f"[INFO] Cargadas {len(self.images)} imagenes de {self.session_dir}")
        return True

    def current_path(self):
        if self.idx >= len(self.images):
            return None
        return os.path.join(self.session_dir, self.images[self.idx])

    def load_current_annotation(self):
        fname = self.images[self.idx]
        session_name = os.path.basename(self.session_dir)
        path_rel = f"data/ocular_v2_raw/{session_name}/{fname}"
        self.current_path_key = path_rel
        existing = self.annotations.get(path_rel)
        if existing:
            self.current = existing.copy()
            self.current.pop("_drawing_box_type", None)
        else:
            self.current = {
                "image_path_rel": path_rel,
                "image_id": f"{session_name}/{fname}",
                "session_id": session_name,
                "participante": self.sesion_info.get("participante", "desconocido"),
                "secuencia": self.sesion_info.get("secuencia", "desconocida"),
                "timestamp_annotated": None,
                "resolution": {},
                "condition_registered": None,
                "face_box": None,
                "left_eye_box": None,
                "right_eye_box": None,
                "left_label": None,
                "right_label": None,
                "gaze_left": "frente",
                "gaze_right": "frente",
                "visibility_flags": {
                    "left_occluded": False,
                    "right_occluded": False,
                    "left_blurry": False,
                    "right_blurry": False,
                },
                "quality_notes": "",
                "motivo_inutil": "",
                "desacuerdo": None,
                "origen_cajas": None,  # manual | auto_verificada | mixto (propuesta siempre verificada)
                "revisiones": [],
                "reviewed": False,
                "status": "pending",
            }
        self.current["_candidatas"] = self.candidatos.get(fname, {}) or {}
        self.current.setdefault("_aceptadas", [])
        return self.current

    def save_annotation(self):
        if not self.current or not self.current_path_key:
            return ""
        self.current["timestamp_annotated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.current["resolution"] = self.current.get("resolution") or {}
        to_store = {k: v for k, v in self.current.items() if not k.startswith("_")}
        self.annotations[self.current_path_key] = to_store.copy()
        # Mantener copia en memoria sin claves transitorias salvo modo activo y candidatas
        mode = self.current.get("_drawing_box_type")
        cand = self.current.get("_candidatas")
        ocult = self.current.get("_candidatas_ocultas")
        acept = self.current.get("_aceptadas")
        self.current = to_store.copy()
        if mode:
            self.current["_drawing_box_type"] = mode
        if cand:
            self.current["_candidatas"] = cand
        if ocult:
            self.current["_candidatas_ocultas"] = ocult
        if acept:
            self.current["_aceptadas"] = acept
        if self.annotation_file:
            with open(self.annotation_file, "w", encoding="utf-8") as f:
                for rec in self.annotations.values():
                    clean = {k: v for k, v in rec.items() if not k.startswith("_")}
                    f.write(json.dumps(clean, ensure_ascii=False) + "\n")
        msg = (f"Guardado {self.current.get('image_id')} | "
               f"L={self.current.get('left_label') or '-'} "
               f"R={self.current.get('right_label') or '-'} | "
               f"{self.current.get('status', 'pending')}")
        print(f"[GUARDADO] {msg}")
        return msg


def registrar_revision(cur, accion, detalle=""):
    """Añade entrada al historial de revisión R2 (revisiones ciegas separadas también)."""
    revs = cur.get("revisiones") or []
    revs.append({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "accion": accion, "detalle": detalle})
    cur["revisiones"] = revs


# Estado global de dibujo (necesario para el callback de OpenCV)
annotator = None
start_pt = None          # (x_orig, y_orig)
active_tool = None       # face | left | right | None
drag_rect = None         # (x, y, w, h, tool) en coords originales
disp_scale = 1.0
disp_w = 0
disp_h = 0
disp_oy = 0
canvas_w = 0
canvas_h = 0
last_action_msg = ""
last_save_msg = ""


def mouse_cb(event, x, y, flags, param):
    """Convierte coords de ventana->original con letterbox. Ignora panel y bandas."""
    global start_pt, active_tool, drag_rect, last_action_msg, last_save_msg
    global disp_scale, disp_w, disp_h, disp_oy, annotator
    if annotator is None or not annotator.current:
        return
    if disp_scale <= 0:
        return
    # Solo zona de imagen (excluye bandas letterbox y panel lateral)
    if x < 0 or x >= disp_w or y < disp_oy or y >= disp_oy + disp_h:
        if event == cv2.EVENT_LBUTTONUP:
            drag_rect = None
            start_pt = None
        return
    x_orig = int(x / disp_scale)
    y_orig = int((y - disp_oy) / disp_scale)
    if event == cv2.EVENT_LBUTTONDOWN:
        tool = annotator.current.get("_drawing_box_type")
        if tool not in ("face", "left", "right"):
            return  # sin herramienta activa no se dibuja
        active_tool = tool
        start_pt = (x_orig, y_orig)
        drag_rect = None
    elif event == cv2.EVENT_MOUSEMOVE:
        if start_pt is not None and active_tool is not None:
            x1 = min(start_pt[0], x_orig)
            y1 = min(start_pt[1], y_orig)
            w = abs(x_orig - start_pt[0])
            h = abs(y_orig - start_pt[1])
            drag_rect = (x1, y1, w, h, active_tool)
    elif event == cv2.EVENT_LBUTTONUP:
        if start_pt is not None and active_tool is not None:
            x1 = min(start_pt[0], x_orig)
            y1 = min(start_pt[1], y_orig)
            w = abs(x_orig - start_pt[0])
            h = abs(y_orig - start_pt[1])
            if w >= 3 and h >= 3:
                if active_tool == "face":
                    annotator.current["face_box"] = [x1, y1, w, h]
                elif active_tool == "left":
                    annotator.current["left_eye_box"] = [x1, y1, w, h]
                elif active_tool == "right":
                    annotator.current["right_eye_box"] = [x1, y1, w, h]
                # Dibujo manual: sale del conjunto aceptado y marca origen
                _acc = annotator.current.get("_aceptadas") or []
                _bk = {"face": "face_box", "left": "left_eye_box", "right": "right_eye_box"}[active_tool]
                if _bk in _acc:
                    _acc.remove(_bk)
                annotator.current["_aceptadas"] = _acc
                _pres = [k for k in ("face_box", "left_eye_box", "right_eye_box")
                         if annotator.current.get(k)]
                annotator.current["origen_cajas"] = ("auto_verificada" if _pres and set(_pres) <= set(_acc)
                                                     else ("mixto" if set(_acc) & set(_pres) else "manual"))
                last_save_msg = annotator.save_annotation()
                last_action_msg = f"Caja {active_tool} guardada ({x1},{y1},{w},{h})"
                print(f"[CAJA GUARDADA] {active_tool} -> ({x1},{y1},{w},{h}) original")
            else:
                last_action_msg = "Caja demasiado pequena, ignorada"
            drag_rect = None
            start_pt = None


def _scale_box(box, scale):
    x, y, w, h = box
    return (int(x * scale), int(y * scale), int(w * scale), int(h * scale))


def _window_size(fallback_w, fallback_h):
    """Tamano real del contenido de la ventana. Fallback si no disponible."""
    try:
        _x, _y, ww, wh = cv2.getWindowImageRect(window_name)
        if ww > 50 and wh > 50:
            return int(ww), int(wh)
    except Exception:
        pass
    return fallback_w, fallback_h


def build_canvas(img_orig, current, win_w=None, win_h=None):
    """Canvas del tamano exacto de la ventana: la imagen usa UNA sola escala
    (aspecto garantizado) con letterbox; el panel ocupa el resto."""
    global drag_rect, active_tool, disp_scale, disp_w, disp_h, disp_oy
    global canvas_w, canvas_h
    global last_action_msg, last_save_msg
    h0, w0 = img_orig.shape[:2]
    # Tamano de ventana: medido o base
    if win_w is None or win_h is None:
        win_w, win_h = _window_size(IMG_MAX_W + PANEL_W, IMG_MAX_H)
    win_w = max(int(win_w), 700)
    win_h = max(int(win_h), 400)
    canvas_w, canvas_h = win_w, win_h
    # Panel lateral (ancho adaptativo, legible)
    panel_w = max(320, min(520, int(win_w * 0.37)))
    img_area_w = max(win_w - panel_w, 200)
    img_area_h = win_h
    # UNA sola escala -> relacion de aspecto siempre preservada (permite ampliar)
    scale = min(img_area_w / w0, img_area_h / h0) if w0 > 0 and h0 > 0 else 1.0
    scale = max(0.05, min(scale, 5.0))
    disp_scale = scale
    dw, dh = int(w0 * scale), int(h0 * scale)
    disp_w, disp_h = dw, dh
    disp_oy = (win_h - dh) // 2
    mouse_cb.scale = scale  # compatibilidad
    img_disp = cv2.resize(img_orig, (dw, dh), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR)

    # Cajas definitivas (escaladas para ver, originales para guardar)
    for bkey, tool in [("face_box", "face"), ("left_eye_box", "left"), ("right_eye_box", "right")]:
        b = current.get(bkey)
        if b and isinstance(b, (list, tuple)) and len(b) == 4:
            sx, sy, sw, sh = _scale_box(b, scale)
            if sw > 0 and sh > 0:
                cv2.rectangle(img_disp, (sx, sy), (sx + sw, sy + sh), COLOR_MAP[tool], 2)
                cv2.putText(img_disp, tool.upper(), (sx, max(sy - 6, 12)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, COLOR_MAP[tool], 2)
    # Caja provisional mientras arrastro
    if drag_rect is not None:
        x, y, w, h, tool = drag_rect
        sx, sy, sw, sh = _scale_box((x, y, w, h), scale)
        if sw > 0 and sh > 0:
            cv2.rectangle(img_disp, (sx, sy), (sx + sw, sy + sh), COLOR_MAP.get(tool, (255, 255, 255)), 2)
            cv2.putText(img_disp, f"{tool.upper()}...", (sx, max(sy - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, COLOR_MAP.get(tool, (255, 255, 255)), 2)
    # Candidatas pre-anotadas (amarillo + ?): solo si falta la caja manual y no se ocultaron
    cand = current.get("_candidatas") or {}
    if not current.get("_candidatas_ocultas"):
        for bkey, tag in (("face_box", "?ROSTRO"), ("left_eye_box", "?OJO-IZQ"), ("right_eye_box", "?OJO-DER")):
            if not current.get(bkey) and isinstance(cand.get(bkey), list) and len(cand[bkey]) == 4:
                x, y, w, h = cand[bkey]
                sx, sy, sw, sh = _scale_box((x, y, w, h), scale)
                if sw > 0 and sh > 0:
                    cv2.rectangle(img_disp, (sx, sy), (sx + sw, sy + sh), (0, 255, 255), 2)
                    cv2.putText(img_disp, tag, (sx, max(sy - 6, 12)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)

    # Panel lateral (alto = ventana, ancho adaptativo)
    panel = np.full((win_h, panel_w, 3), 28, dtype=np.uint8)
    y = 26
    lh = 24  # interlineado

    def text(line, color=(255, 255, 255), scale_f=0.55, thick=1):
        nonlocal y
        if y < win_h - 8:
            cv2.putText(panel, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, scale_f, color, thick, cv2.LINE_AA)
        y += lh

    def sep():
        nonlocal y
        if y < win_h - 8:
            cv2.line(panel, (10, y - 14), (panel_w - 10, y - 14), (70, 70, 70), 1)
        y += 4

    idx_info = f"{current.get('image_id', '')}"
    text("ANOTADOR OCULAR v2", (0, 255, 255), 0.62, 2)
    text(idx_info[:52], (200, 200, 200), 0.45, 1)
    sep()

    # Modo activo
    tool = current.get("_drawing_box_type")
    mode_label = {"face": "ROSTRO", "left": "OJO IZQUIERDO", "right": "OJO DERECHO"}.get(tool, "NINGUNO (pulsa F/G/H)")
    mode_color = COLOR_MAP.get(tool, (160, 160, 160)) if tool else (160, 160, 160)
    # Convertir BGR-> el panel es BGR igual, se usa directo
    text(f"MODO: {mode_label}", (mode_color[0], mode_color[1], mode_color[2]) if False else (255, 255, 0), 0.58, 2)
    # Cuadro de color del modo
    if tool in COLOR_MAP:
        cv2.rectangle(panel, (12, y - 2), (40, y + 12), COLOR_MAP[tool], -1)
        cv2.putText(panel, tool.upper(), (46, y + 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        y += lh
    sep()

    # Estado actual
    text(f"IZQ: {current.get('left_label') or '-'}", (255, 255, 255), 0.58, 1)
    text(f"DER: {current.get('right_label') or '-'}", (255, 255, 255), 0.58, 1)
    fl = current.get("visibility_flags", {})
    vis = []
    if fl.get("left_occluded"):
        vis.append("L_OCLUIDO")
    if fl.get("right_occluded"):
        vis.append("R_OCLUIDO")
    if fl.get("left_blurry"):
        vis.append("L_BORROSO")
    if fl.get("right_blurry"):
        vis.append("R_BORROSO")
    text(f"CALIDAD: {', '.join(vis) if vis else 'OK'}", (180, 255, 255), 0.5, 1)
    st = current.get("status", "pending")
    rev = "SI" if current.get("reviewed") else "NO"
    text(f"ESTADO: {st}  REV: {rev}", (0, 255, 255) if st == "annotated" else (255, 255, 255), 0.55, 1)
    if current.get("quality_notes"):
        text(f"NOTA: {str(current.get('quality_notes'))[:38]}", (200, 200, 200), 0.45, 1)
    if last_action_msg:
        text(f"> {last_action_msg[:44]}", (0, 255, 0), 0.47, 1)
    if last_save_msg:
        text(f"OK {last_save_msg[-38:]}", (150, 255, 150), 0.42, 1)
    sep()

    # Guia por categorias (todas implementadas)
    text("DIBUJAR (luego arrastrar raton)", (0, 255, 255), 0.52, 1)
    text("F: caja rostro (verde)", (255, 255, 255), 0.5, 1)
    text("G: caja ojo IZQ imagen (azul)", (255, 255, 255), 0.5, 1)
    text("H: caja ojo DER imagen (rojo)", (255, 255, 255), 0.5, 1)
    sep()
    text("ETIQUETA OJO IZQUIERDO", (0, 255, 255), 0.52, 1)
    text("1:OPEN  2:PARTIAL  3:CLOSED  4:UNKNOWN", (255, 255, 255), 0.5, 1)
    sep()
    text("ETIQUETA OJO DERECHO", (0, 255, 255), 0.52, 1)
    text("5:OPEN  6:PARTIAL  7:CLOSED  8:UNKNOWN", (255, 255, 255), 0.5, 1)
    sep()
    text("CALIDAD / VISIBILIDAD", (0, 255, 255), 0.52, 1)
    text("O: oclusion IZQ   P: oclusion DER", (255, 255, 255), 0.5, 1)
    text("B: borroso IZQ    N: borroso DER", (255, 255, 255), 0.5, 1)
    text("C: notas calidad  Y: mirada", (255, 255, 255), 0.5, 1)
    sep()
    text("NAVEGACION / REVISION", (0, 255, 255), 0.52, 1)
    text("R: revisada (valida datos)", (255, 255, 255), 0.5, 1)
    text("U: 2a revision/desacuerdo", (255, 255, 255), 0.5, 1)
    text("A: aceptar candidatas  X: ocultar", (255, 255, 255), 0.5, 1)
    text("T: rechazar y avanzar", (255, 255, 255), 0.5, 1)
    text("V: guardar y siguiente", (255, 255, 255), 0.5, 1)
    text("Z: imagen anterior", (255, 255, 255), 0.5, 1)
    text("Q: guardar y salir", (255, 255, 255), 0.5, 1)

    canvas = np.zeros((win_h, win_w, 3), dtype=np.uint8)
    canvas[disp_oy:disp_oy + dh, 0:dw] = img_disp
    pw = min(panel_w, win_w - dw)
    if pw > 0:
        px = win_w - pw
        canvas[0:win_h, px:px + pw] = panel[0:win_h, 0:pw]
    return canvas


def main_loop(session_path):
    global annotator, start_pt, active_tool, drag_rect
    global last_action_msg, last_save_msg
    annotator = Annotator()
    if not annotator.load_session_images(session_path):
        return
    if not annotator.images:
        return
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    try:
        cv2.resizeWindow(window_name, IMG_MAX_W + PANEL_W, IMG_MAX_H)
    except Exception:
        pass
    cv2.setMouseCallback(window_name, mouse_cb)

    with open(SCHEMA_DOC, "w", encoding="utf-8") as f:
        f.write("SCHEMA DE ANOTACIONES OCULARES v2 (guia lateral)\n")
        f.write("================================================\n\n")
        f.write(CONVENTION + "\n\n")
        f.write(SCHEMA_NOTE + "\n")

    print("Guia visible en el panel lateral de la ventana (no solo PowerShell).")
    print("Pulsa F/G/H y arrastra con el raton SOLO sobre la imagen (no sobre el panel).")

    while 0 <= annotator.idx < len(annotator.images):
        annotator.load_current_annotation()
        path = annotator.current_path()
        if path is None:
            break
        img_orig = cv2.imread(path)
        if img_orig is None:
            print(f"[ERROR] No se puede leer: {path}")
            annotator.current["status"] = "rejected"
            last_save_msg = annotator.save_annotation()
            annotator.idx += 1
            continue
        annotator.current["resolution"] = {"width": img_orig.shape[1], "height": img_orig.shape[0]}
        # Resetear arrastre al cambiar de imagen, conservar herramienta elegida
        start_pt = None
        drag_rect = None

        print(f"\n[{annotator.current.get('image_id', '')} | {annotator.idx + 1}/{len(annotator.images)}]")

        quit_all = False
        advance = False
        while True:
            ww, wh = _window_size(IMG_MAX_W + PANEL_W, IMG_MAX_H)
            canvas = build_canvas(img_orig, annotator.current, win_w=ww, win_h=wh)
            cv2.imshow(window_name, canvas)
            key = cv2.waitKey(30) & 0xFF
            if key == 255:
                continue
            if key == ord("q") or key == ord("Q"):
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Progreso guardado. Saliendo."
                print("[SALIDA] Guardado. Saliendo de forma segura.")
                quit_all = True
                break
            elif key == ord("v") or key == ord("V"):
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Guardado. Siguiente imagen."
                annotator.idx += 1
                advance = True
                break
            elif key == ord("z") or key == ord("Z"):
                last_save_msg = annotator.save_annotation()
                annotator.idx = max(0, annotator.idx - 1)
                last_action_msg = "Guardado. Imagen anterior."
                advance = True
                break
            elif key == ord("f"):
                annotator.current["_drawing_box_type"] = "face"
                active_tool = "face"
                last_action_msg = "Modo ROSTRO: arrastra en imagen"
                print("[DIBUJO] ROSTRO activo.")
            elif key == ord("g"):
                annotator.current["_drawing_box_type"] = "left"
                active_tool = "left"
                last_action_msg = "Modo OJO IZQ: arrastra en imagen"
                print("[DIBUJO] OJO IZQUIERDO activo.")
            elif key == ord("h"):
                annotator.current["_drawing_box_type"] = "right"
                active_tool = "right"
                last_action_msg = "Modo OJO DER: arrastra en imagen"
                print("[DIBUJO] OJO DERECHO activo.")
            elif key == ord("1"):
                annotator.current["left_label"] = "OPEN"
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Etiqueta IZQ -> OPEN"
            elif key == ord("2"):
                annotator.current["left_label"] = "PARTIAL"
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Etiqueta IZQ -> PARTIAL"
            elif key == ord("3"):
                annotator.current["left_label"] = "CLOSED"
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Etiqueta IZQ -> CLOSED"
            elif key == ord("4"):
                annotator.current["left_label"] = "UNKNOWN"
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Etiqueta IZQ -> UNKNOWN"
            elif key == ord("5"):
                annotator.current["right_label"] = "OPEN"
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Etiqueta DER -> OPEN"
            elif key == ord("6"):
                annotator.current["right_label"] = "PARTIAL"
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Etiqueta DER -> PARTIAL"
            elif key == ord("7"):
                annotator.current["right_label"] = "CLOSED"
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Etiqueta DER -> CLOSED"
            elif key == ord("8"):
                annotator.current["right_label"] = "UNKNOWN"
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Etiqueta DER -> UNKNOWN"
            elif key == ord("o"):
                annotator.current["visibility_flags"]["left_occluded"] = not annotator.current["visibility_flags"]["left_occluded"]
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Toggle oclusion IZQ"
            elif key == ord("p"):
                annotator.current["visibility_flags"]["right_occluded"] = not annotator.current["visibility_flags"]["right_occluded"]
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Toggle oclusion DER"
            elif key == ord("b"):
                annotator.current["visibility_flags"]["left_blurry"] = not annotator.current["visibility_flags"]["left_blurry"]
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Toggle borroso IZQ"
            elif key == ord("n"):
                annotator.current["visibility_flags"]["right_blurry"] = not annotator.current["visibility_flags"]["right_blurry"]
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Toggle borroso DER"
            elif key == ord("t"):
                annotator.current["status"] = "rejected"
                try:
                    mot = input("Motivo de inutilidad (ENTER si es solo rechazo temporal): ")
                except EOFError:
                    mot = ""
                if mot:
                    annotator.current["motivo_inutil"] = mot
                registrar_revision(annotator.current, "rechazo", mot)
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Muestra RECHAZADA (imagen intacta)"
                print("[RECHAZADO] Conserva imagen original. Avanza.")
                annotator.idx += 1
                advance = True
                break
            elif key == ord("r") or key == ord("R"):
                lh = annotator.current.get("left_label")
                rh = annotator.current.get("right_label")
                has_box = (annotator.current.get("left_eye_box") is not None
                           or annotator.current.get("right_eye_box") is not None
                           or annotator.current.get("face_box") is not None)
                if (lh not in (None, "")) or (rh not in (None, "")) or has_box:
                    annotator.current["reviewed"] = True
                    annotator.current["status"] = "annotated"
                    registrar_revision(annotator.current, "revision", "marcada revisada")
                    last_save_msg = annotator.save_annotation()
                    last_action_msg = "Marcada REVISADA"
                    print("[REVISADO] OK.")
                else:
                    last_action_msg = "R bloqueada: faltan cajas/etiquetas"
                    print("[ALERTA] R requiere al menos 1 etiqueta o 1 caja.")
            elif key == ord("c"):
                try:
                    note = input("Notas de calidad: ")
                except EOFError:
                    note = ""
                annotator.current["quality_notes"] = note
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Nota de calidad guardada"
            elif key == ord("y") or key == ord("Y"):
                try:
                    gl = input("Mirada izq [frente/izq/der/arriba/abajo] (ENTER=frente): ") or "frente"
                    gr = input("Mirada der [frente/izq/der/arriba/abajo] (ENTER=frente): ") or "frente"
                except EOFError:
                    gl, gr = "frente", "frente"
                annotator.current["gaze_left"] = gl
                annotator.current["gaze_right"] = gr
                last_save_msg = annotator.save_annotation()
                print("[MIRADA] Guardada.")
            elif key == ord("u") or key == ord("U"):
                try:
                    rev = input("Revisor segunda revision (ENTER=revisor2): ") or "revisor2"
                    nota = input("Nota de desacuerdo: ")
                except EOFError:
                    rev, nota = "revisor2", ""
                annotator.current["desacuerdo"] = {"revisor": rev, "nota": nota,
                                                   "t": time.strftime("%Y-%m-%dT%H:%M:%S")}
                registrar_revision(annotator.current, "segunda_revision", "%s: %s" % (rev, nota))
                last_save_msg = annotator.save_annotation()
                print("[DESACUERDO] Registrado para resolucion.")
            elif key == ord("a") or key == ord("A"):
                # Aceptar candidatas (verificacion humana explicita, una por una visibles)
                cand = annotator.current.get("_candidatas") or {}
                mapa = {"face_box": "face", "left_eye_box": "left", "right_eye_box": "right"}
                n_acc = 0
                acc = annotator.current.get("_aceptadas") or []
                for bkey in ("face_box", "left_eye_box", "right_eye_box"):
                    if not annotator.current.get(bkey) and isinstance(cand.get(bkey), list) and len(cand[bkey]) == 4:
                        annotator.current[bkey] = [int(v) for v in cand[bkey]]
                        if bkey not in acc:
                            acc.append(bkey)
                        n_acc += 1
                annotator.current["_aceptadas"] = acc
                pres = [k for k in ("face_box", "left_eye_box", "right_eye_box") if annotator.current.get(k)]
                annotator.current["origen_cajas"] = ("auto_verificada" if pres and set(pres) <= set(acc)
                                                     else ("mixto" if set(acc) & set(pres) else annotator.current.get("origen_cajas")))
                registrar_revision(annotator.current, "acepta_candidatas", "%d aceptadas" % n_acc)
                last_save_msg = annotator.save_annotation()
                last_action_msg = "Aceptadas %d candidatas (verificadas)" % n_acc
                print("[ACEPTA] %d candidatas verificadas por humano." % n_acc)
            elif key == ord("x") or key == ord("X"):
                annotator.current["_candidatas_ocultas"] = True
                last_action_msg = "Candidatas ocultas (dibujar manual)"
                print("[CANDIDATAS] Ocultas; dibuja manual con F/G/H.")
            # Nota: SPACE no implementado en anotador -> no se muestra en guia.
        if quit_all:
            break
        if not advance:
            break

    cv2.destroyAllWindows()
    print("[FIN] Anotador cerrado.")


if __name__ == "__main__":
    session_path = sys.argv[1] if len(sys.argv) > 1 else None
    if session_path:
        main_loop(session_path)
    else:
        sessions = sorted([d for d in os.listdir(RAW_DIR) if os.path.isdir(os.path.join(RAW_DIR, d))], reverse=True)
        if sessions:
            main_loop(os.path.join(RAW_DIR, sessions[0]))
        else:
            print("[ERROR] No hay sesiones en data/ocular_v2_raw.")

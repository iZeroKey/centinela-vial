#!/usr/bin/env python3
"""
Captura de imágenes originales para visión ocular v2.
No usa Haar, MediaPipe ni detectores preentrenados para guardar.
Registra resolución real (frame.shape), resolución informada por el controlador,
FPS reales medidos, timestamp, sesión, cámara y condición experimental.
Cada sesión independiente. No sobrescribe anteriores.
"""
import os, time, json, datetime, sys
import cv2

BASE = "data/ocular_v2_raw"
TIMESTAMP_FMT = "%Y%m%d_%H%M%S"
INTERVALO_SEG = 2.0

# Teclas exactas solicitadas
# O=open, P=partial, C=closed, I=inclined_open, J=inclined_closed,
# D=distance_variation, L=lighting_variation,
# SPACE=pausar/reanudar, S=guardar inmediatamente, Q=finalizar

CONDITION_MAP = {
    ord("o"): "open",
    ord("p"): "partial",
    ord("c"): "closed",
    ord("i"): "inclined_open",
    ord("j"): "inclined_closed",
    ord("d"): "distance_variation",
    ord("l"): "lighting_variation",
}

def open_camera(index):
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(index)
    return cap

def measure_fps(cap, duration=2.0):
    start = time.time()
    count = 0
    last = start
    while (time.time() - start) < duration:
        ret, _ = cap.read()
        if ret:
            count += 1
        # breve espera para no bloquear excesivamente
    elapsed = time.time() - start
    return count / max(elapsed, 0.1)

def test_resolution_modes(index, durations=1.0):
    print("[TEST] Probando modos de resolución con cámara", index)
    modes = [
        (640, 480),
        (1280, 720),
        (1920, 1080),
    ]
    results = []
    cap = open_camera(index)
    if not cap.isOpened():
        print("[ERROR] Cámara", index, "no disponible.")
        cap.release()
        return results
    for rw, rh in modes:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, rw)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, rh)
        # Pequeña espera para que el controlador aplique
        time.sleep(0.3)
        ret, frame = cap.read()
        controller_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        controller_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        effective_w = frame.shape[1] if ret and frame is not None else 0
        effective_h = frame.shape[0] if ret and frame is not None else 0
        fps = measure_fps(cap, duration=durations)
        results.append({
            "requested": (rw, rh),
            "controller_reported": (controller_w, controller_h),
            "effective_shape": (effective_w, effective_h),
            "match_requested": (controller_w == rw and controller_h == rh),
            "match_effective": (effective_w == rw and effective_h == rh),
            "fps_measured": round(fps, 2),
            "supported_estimated": ret and frame is not None,
        })
        print(f"  Modo {rw}x{rh}: control={controller_w}x{controller_h}, efectivo={effective_w}x{effective_h}, fps={fps:.1f}, soportado={ret}")
    cap.release()
    return results

def recommend_config(results):
    # Priorizar modos que coincidan solicitado=efectivo y con mayor FPS estable
    best = None
    best_score = -1
    for r in results:
        # Puntaje simple: fps * 100 si coincide solicitado=efectivo, si no, fps * 50
        score = r["fps_measured"] * (100 if r["match_effective"] else 30)
        # Penalizar modos no soportados
        if not r["supported_estimated"]:
            score = 0
        # Priorizar alta resolución con fps razonable (>10)
        if r["fps_measured"] < 5:
            score *= 0.5
        if score > best_score:
            best_score = score
            best = r
    return best

def run_capture(index=0, test_mode_first=False, participante="P00", secuencia="S01"):
    # Prueba de modos sin guardar imágenes
    results = test_resolution_modes(index, durations=1.5)
    if results:
        best = recommend_config(results)
        print(f"[RECOMENDADO] Resolución: {best['requested'][0]}x{best['requested'][1]} (FPS={best['fps_measured']}, efectivo={best['effective_shape'][0]}x{best['effective_shape'][1]})")
        # Usar la resolución recomendada o dejar al usuario elegir
        selected = best["requested"]
    else:
        selected = (1920, 1080)
        print("[INFO] No se pudo probar modos; usando 1920x1080.")

    # Abrir cámara con resolución seleccionada
    cap = open_camera(index)
    if not cap.isOpened():
        raise RuntimeError(f"No se pudo abrir cámara {index}")

    # Intentar configurar modo seleccionado
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, selected[0])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, selected[1])
    time.sleep(0.3)
    ret, init_frame = cap.read()
    controller_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    controller_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    init_shape = init_frame.shape if ret and init_frame is not None else (0, 0, 0)

    # Si la cámara no soportó la resolución, informar claramente
    print(f"[INFO] Cámara {index}: solicitado={selected[0]}x{selected[1]}, controlador={controller_w}x{controller_h}, primer_frame_efectivo={init_shape[1]}x{init_shape[0]}")

    # Configurar captura (reabrir solo si es necesario para asegurar)
    cap.release()
    cap = open_camera(index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, selected[0])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, selected[1])
    time.sleep(0.3)

    # Iniciar sesión
    session_id = datetime.datetime.now().strftime(TIMESTAMP_FMT)
    session_dir = os.path.join(BASE, session_id)
    os.makedirs(session_dir, exist_ok=True)

    meta_path = os.path.join(session_dir, "session_meta.json")
    meta = {
        "session_id": session_id,
        "participante": participante,
        "secuencia": secuencia,
        "start_time": datetime.datetime.now().isoformat(),
        "camera_index": index,
        "resolution_requested": {"width": selected[0], "height": selected[1]},
        "resolution_controller_reported_before_capture": {"width": controller_w, "height": controller_h},
        "resolution_first_frame_effective": {"width": init_shape[1], "height": init_shape[0]},
        "resolution_mode_tests": results,
        "captured_frames": 0,
        "errors": [],
        "fases_registradas": [],
        "images": [],
        "note": "Fase registrada como metadato experimental; NO es etiqueta ocular verificada.",
    }

    # Variables de captura
    condition = "open"
    paused = False
    last_capture_time = 0
    frame_idx = 0
    print(f"\n[CAPTURA] Cámara {index} - Resolución seleccionada: {selected[0]}x{selected[1]}")
    print(f"[INFO] Frame efectivo inicial: {init_shape[1]}x{init_shape[0]}")
    print("Instrucciones:")
    print("O=open  P=partial  C=closed  I=inclined_open  J=inclined_closed")
    print("D=distance_variation  L=lighting_variation")
    print("SPACE=pausar/reanudar  S=guardar imagen inmediatamente  Q=finalizar")
    print("Nota: la condición mostrada es metadato experimental, NO etiqueta ocular verificada.")

    running = True
    fps_measure_start = time.time()
    fps_count = 0
    while running:
        ret, frame = cap.read()
        if not ret:
            meta["errors"].append({"time": datetime.datetime.now().isoformat(), "msg": "frame_read_failed"})
            time.sleep(0.2)
            continue
        frame_idx += 1
        fps_count += 1

        # Actualizar FPS aproximado cada segundo
        if (time.time() - fps_measure_start) >= 1.0:
            meta["resolution_controller_reported_before_capture"] = {
                "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            }
            meta["resolution_first_frame_effective"] = {"width": frame.shape[1], "height": frame.shape[0]}
            fps_measure_start = time.time()
            fps_count = 0

        # Mostrar copia reducida para vista previa (no guarda reducida)
        preview = frame.copy()
        h, w = preview.shape[:2]
        # Redimensionar solo para pantalla
        scale_display = min(1280/w, 720/h, 1.0)
        preview_display = cv2.resize(preview, (int(w*scale_display), int(h*scale_display)), interpolation=cv2.INTER_AREA)

        # Texto en pantalla
        status_text = "PAUSADO" if paused else "CAPTURANDO"
        text_cond = f"FASE EXP: {condition.upper()} | {status_text} | CAMERA: {index}"
        cv2.putText(preview_display, text_cond, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0) if not paused else (0, 0, 255), 2)
        res_text = f"SOLICITADO: {selected[0]}x{selected[1]} | CONTROL: {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))} | EFECTIVO: {frame.shape[1]}x{frame.shape[0]}"
        cv2.putText(preview_display, res_text, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        text_inst = f"SPACE=pausar/reanudar | S=guardar | Q=fin | O/C/I/J/D/L=condicion"
        cv2.putText(preview_display, text_inst, (10, preview_display.shape[0]-10), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

        cv2.imshow(f"Captura ocular v2 - Cam {index} (original no reducido)", preview_display)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            running = False
            print("[FIN] Captura finalizada por usuario.")
        elif key == ord(" ") or key == ord("\r") or key == ord("\n"):
            paused = not paused
            print(f"[PAUSA] Captura {'pausada' if paused else 'reanudada'}.")
        elif key == ord("s"):
            # Guardar inmediatamente, sin depender del intervalo
            fname = f"img_{len(meta['images']):04d}_{condition}_{datetime.datetime.now().strftime('%H%M%S')}.jpg"
            path = os.path.join(session_dir, fname)
            try:
                ok = cv2.imwrite(path, frame)
                if ok:
                    meta["captured_frames"] += 1
                    meta["images"].append({
                        "file": fname,
                        "path_relative": os.path.join(session_id, fname),
                        "participante": participante,
                        "secuencia": secuencia,
                        "condition_registered": condition,
                        "timestamp": datetime.datetime.now().isoformat(),
                        "resolution": {"width": frame.shape[1], "height": frame.shape[0]},
                        "resolution_controller_reported": {
                            "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                            "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                        },
                        "resolution_effective_frame": {"width": frame.shape[1], "height": frame.shape[0]},
                        "note": "Fase registrada como metadato experimental; NO es etiqueta ocular verificada.",
                    })
                    print(f"[GUARDADO MANUAL] {fname} | efectivo={frame.shape[1]}x{frame.shape[0]}")
                else:
                    meta["errors"].append({"time": datetime.datetime.now().isoformat(), "msg": "imwrite_failed", "file": fname})
            except Exception as e:
                meta["errors"].append({"time": datetime.datetime.now().isoformat(), "msg": "imwrite_exception", "detail": str(e)})
        elif key in CONDITION_MAP:
            prev = condition
            condition = CONDITION_MAP[key]
            meta["fases_registradas"].append({
                "time": datetime.datetime.now().isoformat(),
                "condition": condition,
                "previous": prev,
                "note": "manual",
            })
            print(f"[FASE] Cambiado a: {condition.upper()}")

        # Captura automática por intervalo (solo si no está pausada)
        if not paused:
            now = time.time()
            if (now - last_capture_time) >= INTERVALO_SEG:
                last_capture_time = now
                fname = f"img_{meta['captured_frames']:04d}_{condition}_{datetime.datetime.now().strftime('%H%M%S')}.jpg"
                path = os.path.join(session_dir, fname)
                try:
                    ok = cv2.imwrite(path, frame)
                    if ok:
                        meta["captured_frames"] += 1
                        meta["images"].append({
                            "file": fname,
                            "path_relative": os.path.join(session_id, fname),
                            "participante": participante,
                            "secuencia": secuencia,
                            "condition_registered": condition,
                            "timestamp": datetime.datetime.now().isoformat(),
                            "resolution": {"width": frame.shape[1], "height": frame.shape[0]},
                            "resolution_controller_reported": {
                                "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                                "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                            },
                            "resolution_effective_frame": {"width": frame.shape[1], "height": frame.shape[0]},
                            "note": "Fase registrada como metadato experimental; NO es etiqueta ocular verificada.",
                        })
                        if meta["captured_frames"] % 5 == 0:
                            print(f"[AUTO] Guardada: {fname} (res={frame.shape[1]}x{frame.shape[0]})")
                        if meta["captured_frames"] % 5 == 0:
                            try:
                                with open(meta_path, "w", encoding="utf-8") as _mf:
                                    json.dump(meta, _mf, indent=2, ensure_ascii=False)
                            except Exception:
                                pass
                    else:
                        meta["errors"].append({"time": datetime.datetime.now().isoformat(), "msg": "imwrite_failed", "file": fname})
                except Exception as e:
                    meta["errors"].append({"time": datetime.datetime.now().isoformat(), "msg": "imwrite_exception", "detail": str(e)})

    cap.release()
    cv2.destroyAllWindows()
    meta["end_time"] = datetime.datetime.now().isoformat()
    meta["resolution_controller_reported_final"] = {
        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
    }
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(f"[FIN] Sesión: {session_dir}")
    print(f"  Capturadas: {meta['captured_frames']} imágenes")
    print(f"  Resolución efectiva (primer frame): {init_shape[1]}x{init_shape[0]}")
    print(f"  Resolución control final reportada: {meta['resolution_controller_reported_final']['width']}x{meta['resolution_controller_reported_final']['height']}")
    print(f"  FPS aproximado durante captura: {fps_count / max(time.time() - fps_measure_start, 1)}")
    if meta["errors"]:
        print(f"  Errores: {len(meta['errors'])}")
    # No afirmar generalización con una sola persona
    print("[NOTA] Datos válidos para desarrollar/prototipar, NO para afirmar generalización a otras personas.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="Ejecutar prueba de modos sin guardar imágenes")
    parser.add_argument("--cam", type=int, default=0, help="Índice de cámara (0 o 1)")
    parser.add_argument("--participante", default="P00", help="Identificador seudonimizado R2 (p. ej. P01)")
    parser.add_argument("--secuencia", default="S01", help="Identificador de secuencia R2 dentro de la sesión")
    args = parser.parse_args()
    if args.test:
        results = test_resolution_modes(args.cam, durations=1.5)
        best = recommend_config(results)
        print(f"[RESULTADO TEST] Mejor modo estimado: {best['requested'][0]}x{best['requested'][1]} (FPS={best['fps_measured']}, efectivo={best['effective_shape'][0]}x{best['effective_shape'][1]})")
        sys.exit(0)
    else:
        # Prueba breve de modos primero para informar
        results = test_resolution_modes(args.cam, durations=1.0)
        best = recommend_config(results)
        print(f"[RECOMENDACION] Basado en medición: {best['requested'][0]}x{best['requested'][1]} (FPS={best['fps_measured']}, efectivo={best['effective_shape'][0]}x{best['effective_shape'][1]})")
        run_capture(index=args.cam, participante=args.participante, secuencia=args.secuencia)

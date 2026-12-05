#!/usr/bin/env python3
"""Pre-anotado de cajas candidatas (ayuda temporal, NO verdad).
Usa YOLO (cara) + MediaPipe FaceMesh (ojos) con el Python del sistema.
Genera data/ocular_v2_annotations/candidatos_<sesion>.json; el humano debe
aceptar/corregir/rechazar cada caja en el anotador. Nada entra al dataset
sin verificacion explicita (origen: auto_verificada o manual).
Uso: python ml/datos/preanotar_candidatos.py data/ocular_v2_raw/<sesion>
"""
import os, sys, json

L_EYE = (33, 160, 158, 133, 153, 144)
R_EYE = (362, 385, 387, 263, 373, 380)

def main():
    import cv2
    import mediapipe as mp
    session_dir = sys.argv[1]
    ses = os.path.basename(os.path.normpath(session_dir))
    fdet = mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.3)
    mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1,
                                           refine_landmarks=False, min_detection_confidence=0.3)
    out = {}
    files = sorted(f for f in os.listdir(session_dir) if f.lower().endswith((".jpg", ".jpeg", ".png")))
    for f in files:
        img = cv2.imread(os.path.join(session_dir, f))
        if img is None:
            out[f] = {"error": "ilegible"}
            continue
        H, W = img.shape[:2]
        det = {"face_box": None, "left_eye_box": None, "right_eye_box": None}
        try:
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            fd = fdet.process(rgb)
            if fd.detections:
                bb = fd.detections[0].location_data.relative_bounding_box
                x0, y0 = int(bb.xmin * W), int(bb.ymin * H)
                w, h = int(bb.width * W), int(bb.height * H)
                det["face_box"] = [max(x0, 0), max(y0, 0), max(w, 1), max(h, 1)]
        except Exception as e:
            det["face_error"] = str(e)[:120]
        try:
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            res = mesh.process(rgb)
            if res.multi_face_landmarks:
                lm = res.multi_face_landmarks[0].landmark
                for key, idx in (("left_eye_box", L_EYE), ("right_eye_box", R_EYE)):
                    xs = [lm[i].x * W for i in idx]; ys = [lm[i].y * H for i in idx]
                    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
                    m = 0.15 * max(max(x1-x0,1), max(y1-y0,1))
                    det[key] = [max(int(x0-m),0), max(int(y0-m),0),
                                max(int(x1+m)-int(x0-m),1), max(int(y1+m)-int(y0-m),1)]
        except Exception as e:
            det["mesh_error"] = str(e)[:120]
        out[f] = det
    os.makedirs("data/ocular_v2_annotations", exist_ok=True)
    p = "data/ocular_v2_annotations/candidatos_%s.json" % ses
    json.dump({"sesion": ses, "origen": "mediapipe face_detection+face_mesh (temporal)",
               "cajas": out}, open(p, "w", encoding="utf-8"), indent=2)
    n = sum(1 for v in out.values() if v.get("face_box"))
    print("candidatos: %d/%d con cara | %s" % (n, len(out), p))

if __name__ == "__main__":
    main()

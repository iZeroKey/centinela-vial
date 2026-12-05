SCHEMA DE ANOTACIONES OCULARES v2 (guia lateral)
================================================

Convencion de ojos: 'left' = ojo que aparece a la izquierda en la imagen; 'right' = ojo que aparece a la derecha en la imagen (perspectiva del espectador).
Etiquetas por ojo: OPEN, PARTIAL, CLOSED, UNKNOWN.
UNKNOWN no equivale a CLOSED. Si un ojo esta ocluido, borroso o fuera de imagen, se marca UNKNOWN con indicador de visibilidad, no se inventa CLOSED.
Coordenadas: (x, y, w, h) en pixeles de la imagen original, origen arriba-izquierda.

SCHEMA JSONL (una linea por registro): image_path_rel como clave unica; image_id; session_id; participante; secuencia; timestamp_annotated; resolution; condition_registered; face_box; left_eye_box; right_eye_box; left_label; right_label; gaze_left; gaze_right; visibility_flags (left_occluded, right_occluded, left_blurry, right_blurry); quality_notes; motivo_inutil; desacuerdo; revisiones; reviewed; status (pending/annotated/rejected/review_needed).

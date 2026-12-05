# Procedencia — WIDER FACE

- Fuente oficial: http://shuoyang1213.me/WIDERFACE/ (MMLab, CUHK; Yang et al. CVPR 2016). Citar en cualquier uso.
- Espejo utilizado: `CUHK-CSE/wider_face` en HuggingFace (autor = laboratorio creador; enlazado desde la web oficial).
  Ficha API verificada el 2026-10-09: `license: cc-by-nc-nd-4.0`, `downloads: 3901`, `likes: 52`.
- Archivos (2026-10-09): `WIDER_train.zip` (1.36 GB), `WIDER_val.zip` (345.9 MB), `wider_face_split.zip`
  (3.42 MB, con `wider_face_train_bbx_gt.txt`, `wider_face_val_bbx_gt.txt`, `.mat` y `readme.txt`).
  No se descargó el test oficial (sin cajas públicas; no usar como evaluación supervisada).
- Formato GT: `nombre-archivo / nº caras / x1 y1 w h blur expression illumination invalid occlusion pose`.
- Licencia: **CC BY-NC-ND 4.0** (verificada en web oficial y ficha HF).
  Restricciones: uso no comercial, sin redistribución, sin obras derivadas.
  Duda pendiente (interpretación, no hecho): si los pesos entrenados cuentan como "obra derivada".
  Tratamiento: investigación local, nada se publica ni redistribuye.

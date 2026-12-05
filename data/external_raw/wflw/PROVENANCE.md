# Procedencia — WFLW (anotaciones) / CEW (no descargado)

## WFLW
- Fuente oficial: https://wywu.github.io/projects/LAB/WFLW.html (Wu et al., CVPR 2018, repo wywu/LAB).
- Contenido oficial: 10 000 rostros RGB in-the-wild (7500 train / 2500 test), 98 landmarks manuales + atributos
  (oclusión, pose, maquillaje, iluminación, blur, expresión) + bbox.
- Estado de descarga (2026-10-09):
  - Imágenes (`WFLW_images.tar.gz`, 709 MB, Google Drive oficial): **NO descargadas — cuota de Drive excedida**
    ("Too many users have viewed or downloaded this file"). Reintentar más tarde; archivo de error eliminado.
  - Anotaciones oficiales (`.../LAB/support/WFLW_annotations.tar.gz`, script `download_wflw_annotation.sh`): **404**,
    espejo oficial caído. Verificado por HEAD el 2026-10-09.
  - Anotaciones espejo MMPose (`download.openmmlab.com/mmpose/datasets/wflw_annotations.tar`, 40 MB, estilo COCO,
    conversión de terceros): **descargadas** en `data/external_raw/wflw/annotations/` (train 7500 + test y 6 subsets).
    Procedencia de terceros: verificar contra el formato oficial antes de entrenar.
- Licencia: página y repo orientados a investigación; **sin texto de licencia explícito localizado**.
  Tratamiento: investigación no comercial, sin redistribución. Las imágenes derivan de WIDER Face (términos propios).
- Sin imágenes locales, el manifiesto de localización queda generado pero marcado `images_missing=True`.

## CEW (Closed Eyes in the Wild, NUAA)
- Fuente oficial: http://parnec.nuaa.edu.cn/xtan/data/ClosedEyeDatabases.html — **inaccesible (HTTP 412)** el 2026-10-09.
- Referencia: Song et al., Pattern Recognition 2014 (MultiHPOG). 2423 sujetos (1192 ojos cerrados de internet +
  1231 ojos abiertos de LFW); recortes publicados de 24×24 (2384 closed / 2462 open) con variaciones de luz/blur/oclusión.
- Espejos (Kaggle, OpenDataLab, hyper.ai) con licencias declaradas por terceros (p. ej. CC BY-SA 4.0) **no verificadas
  contra el titular**: NO descargado hasta aclarar derechos. Duda documentada aquí.

## Auditoria Fase 7 (2026-10-09)
- 8 JSON verificados: train 7500 caras/5316 imgs, test 2500/2118; subsets son reordenamientos del test (no sumar).
- 883 archivos compartidos train/test con DISTINTAS caras (misma imagen en ambos splits): fuga si se mezclan; reasignar por archivo antes de entrenar.
- 100 bbox con h<0 (artefacto del espejo): derivar cajas de landmarks, no usar bbox tal cual.
- 0 keypoints invalidos, 0 anotaciones duplicadas identicas.
- Imagenes: 0 JPG locales. Drive oficial con cuota excedida (reintentar); espejo HF duongnguy/WFLW_augmented RECHAZADO (sin licencia, modificado, 0 likes).


## Hallazgo Fase 7.3 (2026-10-09)
- Los 6551 archivos WFLW existen localmente como subconjunto de WIDER train/val (rutas identicas, 0 ausentes).
- Distribucion: WFLW-train 4267 en WIDER-train + 1049 en WIDER-val; WFLW-test 973 + 262.
- Landmarks fuera de imagen: solo marginal (bordes, <8px en muestra 300). Recortar al entrenar.


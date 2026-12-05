# Documentación de Datasets — Centinela Vial / Centinela Control

Los datasets pesados (imágenes crudas, archivos `.zip`/`.tar` y recortes derivados) **no se versionan en Git** por tamaño y restricciones de licencia. Este documento detalla cada fuente, las particiones reproducibles conservadas en `data/` y los pasos exactos para reconstruir el entorno de entrenamiento o anotación tras un `git clone`.

---

## 1. Inventario general y qué se versiona en Git

| Dataset / Recurso | Ruta local | Tamaño aprox. en disco | Qué se guarda en Git | Notas |
|---|---|---:|---|---|
| **WIDER FACE** | `data/external_raw/wider/` | ~3.51 GB | `PROVENANCE.md`, `particion_global_v1.json`, `huellas_imagenes.jsonl` | Base para detector facial y soporte de imágenes para WFLW |
| **WFLW (anotaciones)** | `data/external_raw/wflw/` | ~39 MB | `PROVENANCE.md`, `INVENTARIO.md`, `stats.json`, `puntos_split_global_v1.json` | 98 landmarks faciales; las imágenes se resuelven desde WIDER |
| **MRL Eye Dataset** | `data/external_raw/mrl/` | ~639 MB (zip + PNGs) | `PROVENANCE.md`, `INVENTARIO.md`, `stats.json`, `split_por_sujeto.json` | 84 898 recortes IR en escala de grises (37 sujetos) |
| **CEW** | — | — | Documentado en `data/external_raw/wflw/PROVENANCE.md` | **No descargado** (web oficial inaccesible; licencias de espejos sin verificar) |
| **Ocular propio (`ocular_v2`)** | `data/ocular_v2_*` | ~68.8 MB | `data/ocular_v2_annotations/ANOTACIONES_SCHEMA.md` + protocolos en `docs/protocolos/` | Capturas RGB propias y recortes P98/manuales |
| **Asistencia (`app/data/`)** | `app/data/` | ~19 MB | `alumnos.json`, `referencia/`, `centinela.sqlite`, `config.json`, `certs/`, `README.md` | Datos de demostración activos de Centinela Control (`prueba/` y `datasets/` ignorados) |

---

## 2. Datasets externos (descarga y reconstrucción)

### 2.1. WIDER FACE (Detección facial)

- **Fuente oficial:** http://shuoyang1213.me/WIDERFACE/ (MMLab, CUHK — Yang et al., CVPR 2016).
- **Espejo utilizado:** [`CUHK-CSE/wider_face`](https://huggingface.co/datasets/CUHK-CSE/wider_face) en HuggingFace.
- **Licencia:** **CC BY-NC-ND 4.0** (uso de investigación no comercial; prohibida la redistribución y obras derivadas).
- **Archivos requeridos en `data/external_raw/wider/`:**
  - `WIDER_train/images/...` (extraído de `WIDER_train.zip`, ~1.36 GB; 12 880 imágenes).
  - `WIDER_val/images/...` (extraído de `WIDER_val.zip`, ~346 MB; 3 226 imágenes).
  - `wider_face_split/wider_face_train_bbx_gt.txt` y `wider_face_val_bbx_gt.txt` (extraídos de `wider_face_split.zip`, ~3.4 MB).
  - *Nota:* No se utilizó `WIDER_test` porque no cuenta con cajas *ground-truth* públicas.
- **Formato de anotación:** bloques por imagen con `<ruta_relativa>`, `<n_caras>` y filas `x1 y1 w h blur expression illumination invalid occlusion pose`.
- **Particularidades verificadas en el proyecto:**
  - Existen **38 cajas degeneradas** (`w <= 0` o `h <= 0`) que se excluyen en lectura.
  - Existen **2 984 cajas con `invalid=1`**: se tratan como regiones ignoradas (no cuentan ni como positivas ni como fondo).
  - El split global único para evitar fugas entre detector y estimador de puntos está congelado en [`data/external_derived/wider/particion_global_v1.json`](../../data/external_derived/wider/particion_global_v1.json) (`train`: 14 339, `val`: 532, `test`: 1 235; semilla 42) junto con las huellas en [`data/external_derived/wider/huellas_imagenes.jsonl`](../../data/external_derived/wider/huellas_imagenes.jsonl).

### 2.2. WFLW (98 puntos faciales y cajas de ojos/boca)

- **Fuente oficial:** https://wywu.github.io/projects/LAB/WFLW.html (Wu et al., CVPR 2018).
- **Anotaciones utilizadas:** espejo COCO de OpenMMLab (`https://download.openmmlab.com/mmpose/datasets/wflw_annotations.tar`, ~40 MB) extraído en `data/external_raw/wflw/annotations/`:
  - `face_landmarks_wflw_train.json` (7 500 caras / 5 316 imágenes)
  - `face_landmarks_wflw_test.json` (2 500 caras / 2 118 imágenes + 6 subconjuntos de atributos)
- **Imágenes:** No requiere descargar `WFLW_images.tar.gz` aparte (Google Drive oficial suele exceder cuota). Los **6 551 archivos JPG** de WFLW existen directamente como subconjunto de `WIDER_train/images/` y `WIDER_val/images/` con rutas idénticas (0 ausentes, verificado en Fase 7.3).
- **Particularidades verificadas y resueltas:**
  - El split original de WFLW comparte **883 archivos entre train y test** con distintas caras en la misma imagen. Se reasignó por archivo en [`data/external_derived/wflw/puntos_split_global_v1.json`](../../data/external_derived/wflw/puntos_split_global_v1.json) (0 solapamiento entre `train`/`val`/`test`).
  - El espejo COCO de MMPose contiene **100 `bbox` con `h < 0`**: los scripts de entrenamiento ignoran `bbox` y derivan la caja facial directamente de los 98 *landmarks* (`min/max` + 20 % de margen).
  - Para entrenar con el detector propio se usa *jitter* en entrenamiento (traslación ±10 %, escala 0.9–1.3) para cubrir la brecha medida de escala detector vs. landmark (1.26×).

### 2.3. MRL Eye Dataset (Clasificación ocular IR baseline)

- **Fuente oficial:** https://mrl.cs.vsb.cz/eyedataset.html (VSB-TUO — Fusek et al., ISVC 2018).
- **Licencia:** publicado como "publically available" para investigación, sin texto explícito de redistribución. No redistribuir.
- **Archivos requeridos en `data/external_raw/mrl/`:**
  - `mrlEyes_2018_01/` extraído de `mrlEyes_2018_01.zip` (~326 MB): **84 898 imágenes PNG** en escala de grises infrarroja (IR), 37 sujetos (`s0001`..`s0037`), tamaño medio ~87×87 px.
- **Convención del nombre de archivo:**
  ```text
  s<subject>_<img>_<gender 0/1>_<glasses 0/1>_<state 0=closed/1=open>_<reflections 0/1/2>_<lighting 0/1>_<sensor 01/02/03>.png
  ```
- **Distribución verificada (`stats.json`):**
  - Estado ocular: `0` (closed) = 41 946, `1` (open) = 42 952 (sin clase `PARTIAL`).
  - Con gafas (`1`): 24 001; sin gafas (`0`): 60 897.
- **Split congelado:** [`data/external_derived/mrl/split_por_sujeto.json`](../../data/external_derived/mrl/split_por_sujeto.json) divide por sujeto completo (26 train / 5 val / 6 test, semilla 42; `s0004` en val y `s0008` en test son monoclase `closed`).

---

## 3. Dataset ocular propio (`data/ocular_v2_*`)

Las capturas y recortes propios de cámara RGB tampoco se versionan en Git (contienen datos biométricos personales), pero el esquema y las herramientas completas están en [`ml/datos/`](../../ml/datos/) y los protocolos en [`docs/protocolos/`](../protocolos/).

- **Esquema de anotaciones:** [`data/ocular_v2_annotations/ANOTACIONES_SCHEMA.md`](../../data/ocular_v2_annotations/ANOTACIONES_SCHEMA.md)
  - Etiquetas por ojo: `OPEN`, `PARTIAL`, `CLOSED`, `UNKNOWN` (`left`/`right` según perspectiva del espectador).
  - Formato JSONL con `face_box`, `left_eye_box`, `right_eye_box`, visibilidad y procedencia auditable (`manual`, `auto_verificada`, `mixto`).
- **Protocolos de captura:**
  - [`docs/protocolos/PROTOCOLO_R2.md`](../protocolos/PROTOCOLO_R2.md)
  - [`docs/protocolos/guia_sesion_R2.md`](../protocolos/guia_sesion_R2.md)

### Flujo CLI para generar un dataset propio desde cero

```powershell
# 1. Capturar imágenes RGB crudas (640x480 sin detectores de terceros)
.\.venv\Scripts\python.exe ml/datos/capturar_datos_oculares.py --cam 0 --participante P01 --secuencia S01

# 2. (Opcional) Pre-anotar cajas candidatas para acelerar la revisión manual
python ml/datos/preanotar_candidatos.py data/ocular_v2_raw/<sesion>

# 3. Anotar y verificar cada caja/etiqueta manualmente
.\.venv\Scripts\python.exe ml/datos/anotar_datos_oculares.py

# 4. Verificar consistencia y calidad
.\.venv\Scripts\python.exe ml/datos/control_calidad_ocular.py

# 5a. Exportar recortes exactos desde las cajas anotadas (genera manifest.jsonl para entrenar_clasificador_binario.py)
.\.venv\Scripts\python.exe ml/datos/exportar_recortes_oculares.py --session <sesion>

# 5b. O exportar recortes alineados mediante detector + P98 (genera data/ocular_v2_derived/recortes_p98/)
.\.venv\Scripts\python.exe ml/datos/generar_recortes_p98.py
```

---

## 4. Datos de asistencia (`app/data/`)

La aplicación de escritorio **Centinela Control** utiliza `app/data/` (consulte [`app/data/asistencia/README.md`](../../app/data/asistencia/README.md)):

- `app/data/centinela/centinela.sqlite` y `config.json`: base de datos SQLite y configuración local.
- `app/data/asistencia/alumnos.json` y `referencia/`: registro de alumnos y fotos de referencia para embeddings de FaceNet (`InceptionResnetV1`).
- `app/data/certs/`: certificados SSL locales para el servidor HTTPS/WebSocket móvil.

*(Las carpetas `app/data/asistencia/prueba/` y `app/data/datasets/` con imágenes sintéticas de prueba están ignoradas en Git.)*

---

## 5. Reconstrucción tras `git clone`

Para retomar los entrenamientos o evaluaciones sobre datasets externos en una máquina nueva:

1. Crear las carpetas esperadas:
   ```powershell
   mkdir data\external_raw\wider, data\external_raw\wflw, data\external_raw\mrl -Force
   ```
2. Descargar y descomprimir **WIDER FACE** (`WIDER_train.zip`, `WIDER_val.zip`, `wider_face_split.zip`) dentro de `data\external_raw\wider\`.
3. Descargar y descomprimir **WFLW annotations** (`wflw_annotations.tar` de MMPose) dentro de `data\external_raw\wflw\` de modo que exista `data\external_raw\wflw\annotations\face_landmarks_wflw_*.json`.
4. Descargar y descomprimir **MRL Eye** (`mrlEyes_2018_01.zip`) dentro de `data\external_raw\mrl\` de modo que exista `data\external_raw\mrl\mrlEyes_2018_01\`.
5. Verificar inventario y regenerar los manifiestos locales derivados:
   ```powershell
   .\.venv\Scripts\python.exe ml/datos/inventariar_externos.py --dataset all
   .\.venv\Scripts\python.exe ml/datos/normalizar_externos.py --dataset all
   ```
6. Confirmar que los splits versionados ya están presentes en `data/external_derived/` (`particion_global_v1.json`, `huellas_imagenes.jsonl`, `puntos_split_global_v1.json`, `split_por_sujeto.json`) y ejecutar los entrenamientos descritos en [`docs/modelos/MODELOS.md`](../modelos/MODELOS.md).

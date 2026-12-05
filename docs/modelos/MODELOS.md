# Catálogo de Modelos y Guía de Ejecución / Entrenamiento

Todos los modelos propios de detección facial, 98 puntos y clasificación ocular fueron **entrenados desde cero en PyTorch** (sin pesos preentrenados ni detectores externos en inferencia). El reconocimiento de identidad en **Centinela Control** utiliza además `InceptionResnetV1` (`vggface2` de `facenet-pytorch`) para extraer embeddings de 512 dimensiones sobre los rostros recortados por el detector propio.

---

## 1. Pesos incluidos en el repositorio (`models/`)

Por límite de tamaño de GitHub (<100 MB por archivo, sin Git LFS) se versionan únicamente los pesos activos y listos para inferencia (~89.8 MB en total), junto con todos los archivos de configuración y métricas (`.json` / `.jsonl`):

| Archivo | Tamaño | Rol | Arquitectura / Notas |
|---|---:|---|---|
| [`models/detector_facial.pth`](../../models/detector_facial.pth) | 27.16 MB | **Detector facial activo** (usado por Centinela Control y demos ML) | CNN single-stage multi-escala (`strides 8/16/32`, entrada 640×480 RGB, NMS propio). Proviene de `detector_seg2` época 5 (`F1 0.658`, `AP50 0.609` en val WIDER). |
| [`models/ocular_v2/puntos_wing_seg1/best.pth`](../../models/ocular_v2/puntos_wing_seg1/best.pth) | 52.18 MB | **Estimador de 98 puntos faciales** (usado en demos y recortes P98) | `PtsCNN` sobre recorte facial 128×128 RGB, entrenado con Wing Loss (`w=10.0, eps=2.0`, mejor pérdida val `7.87` px en WFLW). |
| [`models/ocular_v2/clasif_binario_s01/best.pth`](../../models/ocular_v2/clasif_binario_s01/best.pth) | 8.37 MB | **Clasificador ocular RGB binario** (`OPEN` / `CLOSED`) | `OjoBin` sobre recorte ocular 64×64 RGB (sesión S01, 1 persona; `acc_val = 1.0`, prototipo controlado). |
| [`models/ocular_v2/mrl_baseline_v1.pth`](../../models/ocular_v2/mrl_baseline_v1.pth) | 2.10 MB | **Clasificador ocular IR baseline** (usado en `probar_puntos_webcam.py`) | `EyeCNN` 1 canal 64×64 sobre MRL Eye (`balanced_accuracy` test `0.613`; `rgb_probe` `0.933`). |

---

## 2. Checkpoints excluidos de Git (pero reproducibles)

Los checkpoints de reanudación (`last.pth`) y modelos experimentales pesados (>100 MB o superados) están ignorados en `.gitignore`. Sus hiperparámetros y curvas de entrenamiento se conservan en `models/ocular_v2/**/*.json`:

| Carpeta / Archivo ignorado | Tamaño | Motivo de exclusión | Cómo reproducir |
|---|---:|---|---|
| `models/ocular_v2/detector_facial_wider_v1.pth` | 9.06 MB | Reemplazado por `models/detector_facial.pth` | `ml/entrenamiento/entrenar_detector_facial_wider.py` |
| `models/ocular_v2/detector_seg2/last.pth` | 27.16 MB | Estado de optimizador para reanudar; `best` ya es `detector_facial.pth` | `--init models/detector_facial.pth` o reanudar desde época 1 |
| `models/ocular_v2/localizador_ojos_boca_seg1/{best,last}.pth` | 109.57 MB c/u | Supera límite de 100 MB de GitHub (v1 reemplazado por P98) | `ml/entrenamiento/entrenar_localizador_ojos_boca.py` |
| `models/ocular_v2/localizador_ojos_boca_seg2/{best,last}.pth` | 109.58 MB c/u | Supera límite de 100 MB de GitHub | `ml/entrenamiento/entrenar_localizador_ojos_boca_v2.py` |
| `models/ocular_v2/puntos_big_seg1/{best,last}.pth` | 156.94 MB c/u | Supera límite de 100 MB de GitHub | `ml/entrenamiento/entrenar_puntos_faciales_wflw.py --arch big --loss wing` |
| `models/ocular_v2/puntos_{rot_seg1,seg2}/{best,last}.pth` | 52.18 MB c/u | Experimentos intermedios (superados por `puntos_wing_seg1`) | `ml/entrenamiento/entrenar_puntos_faciales_wflw.py` |
| `models/ocular_v2/clasif_rgb_seg1/fold*/{best,last}.pth` | 8.37 MB c/u | 4-fold experimental de 3 clases | `ml/entrenamiento/entrenar_clasificador_rgb.py` |
| `models/legacy/*.pth` | 2.10 MB c/u | Modelos heredados `v1`–`v3` obsoletos | — |

---

## 3. Ejecución de la aplicación y demos

### Aplicación principal (Centinela Control)

```powershell
# Verificación de rutas y modelo sin abrir GUI
.\.venv\Scripts\python.exe app/centinela/main.py --check

# Ejecutar interfaz de escritorio
.\.venv\Scripts\python.exe app/centinela/main.py
```

*(Definición del detector en producción: [`app/centinela/vision/detector_facial.py`](../../app/centinela/vision/detector_facial.py).)*

### Demos de visión y somnolencia (`ml/demo/`)

> Nota: Las pruebas `--self-test` y las sesiones en vivo guardan reportes y capturas en `experiments/` (carpeta ignorada por Git).

```powershell
# 1. Detector facial en vivo o autotest sintético
.\.venv\Scripts\python.exe ml/demo/probar_detector_webcam.py --cam 0
.\.venv\Scripts\python.exe ml/demo/probar_detector_webcam.py --self-test 5

# 2. Detector + 98 puntos + clasificador MRL
.\.venv\Scripts\python.exe ml/demo/probar_puntos_webcam.py --cam 0
.\.venv\Scripts\python.exe ml/demo/probar_puntos_webcam.py --self-test 5

# 3. Demo completa de somnolencia (webcam o stream ESP32-CAM + alerta serial opcional)
.\.venv\Scripts\python.exe ml/demo/probar_somnolencia_webcam.py --cam 0 --estudiante demo
.\.venv\Scripts\python.exe ml/demo/probar_somnolencia_webcam.py --cam http://192.168.1.50:81/stream --puerto COM5

# 4. Probar enlace serial de alerta LED con ESP32-S3 (requiere pyserial)
.\.venv\Scripts\python.exe ml/demo/alerta_esp32.py --listar
.\.venv\Scripts\python.exe ml/demo/alerta_esp32.py --puerto COM5 --probar
```

### Empaquetar demo portable en ZIP

```powershell
.\.venv\Scripts\python.exe scripts/empaquetar_demo.py
```

---

## 4. Evaluación y entrenamiento (`ml/evaluar/` y `ml/entrenamiento/`)

Antes de entrenar con datasets externos (WIDER, WFLW, MRL), asegúrese de haberlos reconstruido siguiendo [`docs/datasets/DATASETS.md`](../datasets/DATASETS.md). Todos los scripts admiten `--cpu` si no hay GPU CUDA disponible (por defecto priorizan CUDA).

### Evaluar detector facial en WIDER (`val` / `test`)

```powershell
.\.venv\Scripts\python.exe ml/evaluar/evaluar_detector_facial.py --ckpt models/detector_facial.pth --thr auto
```

### Entrenar o reanudar modelos

```powershell
# Detector facial (WIDER FACE, entrada 640x480)
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_detector_facial_wider.py --smoke
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_detector_facial_wider.py --epochs 25 --batch 8 --exp-dir models/ocular_v2/detector_seg2
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_detector_facial_wider.py --init models/detector_facial.pth --epochs 25 --exp-dir models/ocular_v2/detector_seg3

# Estimador de 98 puntos faciales (WFLW, entrada 128x128)
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_puntos_faciales_wflw.py --loss wing --epochs 30 --batch 64 --exp-dir models/ocular_v2/puntos_wing_seg1
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_puntos_faciales_wflw.py --loss wing --arch big --epochs 30 --exp-dir models/ocular_v2/puntos_big_seg1

# Localizador de cajas ojos + boca (v1 y v2 con parametrización cxcywh)
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_localizador_ojos_boca.py --epochs 30 --batch 64
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_localizador_ojos_boca_v2.py --epochs 30 --batch 64

# Clasificador ocular MRL (IR) y prueba diagnóstica RGB
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_clasificador_mrl.py
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_clasificador_mrl.py --solo-rgb

# Clasificador ocular binario RGB (requiere manifest de exportación propia en data/ocular_v2_derived/)
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_clasificador_binario.py

# Clasificador ocular RGB de 3 clases OPEN/PARTIAL/CLOSED en 4 folds (requiere recortes_p98)
.\.venv\Scripts\python.exe ml/entrenamiento/entrenar_clasificador_rgb.py --epochs 40 --batch 32

# Monitor TUI opcional para seguir el training.log en tiempo real (requiere textual)
.\.venv\Scripts\python.exe ml/comun/monitor.py --exp-dir models/ocular_v2/detector_seg2
```

# Centinela Control

Aplicación de escritorio en Python y PyQt6 (Fluent UI) para control de asistencia y vigilancia en aula mediante reconocimiento facial en tiempo real desde múltiples cámaras, acompañada del pipeline de entrenamiento y demos de visión propios en PyTorch.

## Características principales

- **Múltiples fuentes de cámara**:
  - **Webcam local** (índice OpenCV).
  - **ESP32-CAM**: construcción automática de URL `http://<host>:81/stream?res=...&fps=...&calidad=...` y prueba directa de conectividad.
  - **Stream HTTP MJPEG** genérico.
  - **Teléfono como cámara**: servidor HTTPS integrado con mDNS (`https://centinela.local:8443/telefono`) y streaming binario por WebSocket a baja latencia.
- **Reconocimiento facial**:
  - Detector facial propio entrenado desde cero ([`models/detector_facial.pth`](models/detector_facial.pth)) + embeddings de 512 dimensiones (`InceptionResnetV1` / FaceNet).
  - Confirmación temporal configurable, seguimiento multi-rostro y HUD en vivo.
- **Gestión académica y asistencia**:
  - Alta/edición de alumnos con captura por cámara o imagen, cursos/secciones, franjas horarias, tolerancia de tardanzas e historial diario en SQLite.
- **Integración LCD WiFi**:
  - Envío de estado en tiempo real a un módulo ESP32 con pantalla LCD 16×2 y simulador integrado en la interfaz.
- **Exportar e importar (`.centinela`)**:
  - Respaldo completo o exportación selectiva por grupos (configuración/cámaras, cursos con sus horarios, alumnos inscritos con sus fotos y embeddings, e historial), con modos combinar o reemplazar.
- **Pipeline ML propio (`ml/`)**:
  - Scripts reproducibles para inventario/anotación de datos, entrenamiento y evaluación de detector facial, 98 puntos faciales y clasificadores oculares, más demos de somnolencia en vivo.

## Estructura del proyecto

```text
app/
  centinela/
    main.py                 Punto de entrada de la aplicación
    core/                   Rutas, configuración, SQLite, respaldo y gestión de alumnos
    vision/                 Detector facial, embeddings e hilos de cámara
    red/                    Servidor HTTPS/WebSocket y enlace WiFi con ESP32 LCD
    lcd/                    Estado y animaciones para pantalla LCD 16×2
    ui/                     Ventana principal, paneles, diálogos y widgets
  data/                     Datos persistentes (SQLite, config.json, alumnos, fotos, certificados)
ml/
  entrenamiento/            Scripts de entrenamiento desde cero (detector, 98 puntos, clasificadores)
  evaluar/                  Evaluación de métricas del detector facial (P/R/F1/AP50/FPPI)
  datos/                    Captura, anotación, control de calidad e inventario/normalización
  demo/                     Demos webcam (detector, puntos, somnolencia) y alerta serial ESP32
  comun/                    Monitor TUI y utilidades compartidas de terminal
models/
  detector_facial.pth       Pesos activos del detector facial
  ocular_v2/                Pesos activos de puntos/clasificadores y métricas JSON de experimentos
data/
  external_raw/             Procedencia e inventarios de WIDER FACE, WFLW y MRL Eye
  external_derived/         Splits globales congelados sin solapamiento (seed 42)
  ocular_v2_annotations/    Esquema de anotaciones oculares propias
docs/
  arquitectura_centinela_control.md   Arquitectura completa y fases de desarrollo
  modelos/MODELOS.md                  Catálogo de pesos y comandos de ejecución/entrenamiento
  datasets/DATASETS.md                Guía de descarga y reconstrucción de datasets
  protocolos/                         Protocolos R2 de captura y sesión
assets/                     Iconos y recursos gráficos SVG
firmware/
  CentinelaCamWifi/         Sketch Arduino para ESP32-CAM
  CentinelaLcd/             Sketch Arduino para ESP32 receptor LCD 16×2 + LEDs
  AlertaLed/                Sketch Arduino serial para ESP32-S3 (demo de somnolencia)
scripts/
  construir_exe.py          Genera el ejecutable de Windows (.exe)
  empaquetar_demo.py        Empaqueta las demos de visión en dist/centinela_demo.zip
tests/
  test_lcd_animacion.py     Pruebas unitarias de animaciones LCD
  test_respaldo.py          Pruebas de exportación/importación .centinela
```

## Requisitos e instalación

- Windows con Python 3.12 (`py -3.12`).
- Opcional: GPU NVIDIA con CUDA para inferencia y entrenamiento acelerados.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Para utilidades extra de ML (`ml/comun/monitor.py` y `ml/demo/alerta_esp32.py`):

```powershell
python -m pip install -r requirements-ml.txt
```

Para ejecutar la aplicación de escritorio en modo desarrollo:

```powershell
python app/centinela/main.py
```

## Documentación técnica

- Arquitectura del sistema y hardware IoT: [`docs/arquitectura_centinela_control.md`](docs/arquitectura_centinela_control.md)
- Modelos, demos y entrenamiento: [`docs/modelos/MODELOS.md`](docs/modelos/MODELOS.md)
- Datasets y reconstrucción tras clonar: [`docs/datasets/DATASETS.md`](docs/datasets/DATASETS.md)
- Firmwares ESP32: [`firmware/README.md`](firmware/README.md)

## Generar ejecutable para Windows (`.exe`)

Instala PyInstaller si aún no está en `.venv`:

```powershell
python -m pip install pyinstaller
```

Luego ejecuta el script de compilación:

```powershell
python scripts/construir_exe.py --limpiar
```

El ejecutable se generará en `dist/CentinelaControl/CentinelaControl.exe`, con su carpeta `data/` editable junto al binario.

Opciones útiles de `scripts/construir_exe.py`:

- `--onefile`: empaqueta todo en un único `.exe` (arranque más lento que el modo carpeta por defecto).
- `--consola`: mantiene la consola visible para depuración.
- `--con-datos`: copia la carpeta `app/data/` actual dentro de `dist/CentinelaControl/data/`.
- `--incluir-facenet`: incluye el checkpoint local de FaceNet (`vggface2`) para funcionar sin conexión en el primer arranque.
- `--dry-run`: genera el icono `.ico`, valida dependencias y muestra el comando de PyInstaller sin compilar.

## Verificación rápida

```powershell
python app/centinela/main.py --check
python tests/test_lcd_animacion.py
python tests/test_respaldo.py
python ml/demo/probar_detector_webcam.py --self-test 2
python ml/demo/probar_puntos_webcam.py --self-test 2
```

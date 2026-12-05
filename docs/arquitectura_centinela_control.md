# Centinela Control

> **Proyecto:** Centinela Control — Sistema IoT de asistencia y vigilancia de aula mediante visión por computadora y reconocimiento facial en tiempo real.  
> **Repositorio:** `centinela-vial` (`app/centinela/`, `firmware/`, `models/`, `scripts/`, `tests/`)  
> **Stack principal:** Python 3.12 · PyTorch · FaceNet (`InceptionResnetV1`) · OpenCV · PyQt6 Fluent UI · SQLite 3 · ESP32 / ESP32-CAM · HTTPS / WebSocket / mDNS · PyInstaller

---

## 1. Origen del Problema y Visión del Sistema

En entornos educativos, el registro manual de asistencia al inicio de cada clase consume tiempo lectivo efectivo, introduce errores de transcripción y no ofrece visibilidad sobre la permanencia real ni las tardanzas por sección. Por otro lado, los sistemas biométricos comerciales (huella dactilar, relojes con tarjeta RFID o cámaras con reconocimiento en la nube) presentan limitaciones clave:

1. **Contacto físico y cuellos de botella:** los lectores de huella o tarjetas generan filas al ingreso.
2. **Dependencia de internet o servicios pagos:** enviar rostros a APIs externas eleva el costo recurrente y expone datos biométricos sensibles fuera de la institución.
3. **Rigidez de hardware:** muchos prototipos académicos quedan atados a una sola webcam USB o a una única placa ESP32-CAM que se congela o no logra transmitir con fluidez.

**Centinela Control** nació para resolver estos tres puntos mediante una **arquitectura híbrida IoT + Edge-PC**:

- **Nodos físicos livianos e inalámbricos:** una **ESP32-CAM** dedicada a capturar video por Wi-Fi y un segundo nodo **ESP32 DevKit + pantalla LCD 16×2 I2C + LEDs** que retroalimenta al estudiante al instante (_esperando_, _procesando %_, _confirmado_, _desconocido_).
- **Soporte multicámara flexible:** además de ESP32-CAM y webcams USB locales, cualquier teléfono conectado a la red local puede funcionar como cámara inalámbrica de alta fluidez mediante navegador móvil sin instalar ninguna app adicional.
- **Procesamiento centralizado privado en PC:** toda la inferencia de detección facial, extracción de rasgos, registro de asistencia y persistencia ocurre localmente (GPU CUDA o CPU), sin subir imágenes a internet y sin entrenar redes neuronales con los rostros de los alumnos.

---

## 2. Paso a Paso del Desarrollo del Proyecto (Fases 1 a 9)

### Fase 1: Concepción y Diseño de la Arquitectura IoT

Desde el inicio se aplicó el principio de **separación de responsabilidades entre captura, procesamiento y señalización**:

1. **Capa de Captura (Edge / Sensado):** dispositivos económicos cuyo único trabajo es capturar frames JPEG y transmitirlos por la red local (ESP32-CAM vía MJPEG HTTP, teléfonos vía WebSocket binario sobre HTTPS, o webcam local vía captura directa).
2. **Capa de Procesamiento Central (PC):** aplicación de escritorio que ingiere múltiples flujos en paralelo en hilos independientes (`QThread`), ejecuta detección de rostros y reconocimiento facial en un trabajador de IA dedicado, mantiene seguimiento espacial/temporal por rostro y aplica las reglas de asistencia académica.
3. **Capa de Retroalimentación Física y Web:**
   - En el aula: el PC envía el estado de verificación por HTTP Keep-Alive hacia el **ESP32 receptor LCD 16×2 I2C + LEDs** (verde, amarillo, rojo) y al mismo tiempo lo refleja en un simulador integrado en la UI.
   - En dispositivos móviles y red local: servidor HTTPS con mDNS (`centinela.local:8443`) que expone visor en vivo, API JSON de asistencia y página de cámara remota con HUD a 60 fps.

---

### Fase 2: Selección de Hardware, Electrónica y Carcasa 3D

Para construir un prototipo portable, modular y mantenible con presupuesto estudiantil (**S/ 320.00** incluyendo materiales de desarrollo), se ensamblaron dos bloques electrónicos diferenciados:

#### A. Nodo de Captura de Video

- **ESP32-CAM (AI-Thinker):** microcontrolador con cámara integrada (OV2640) y soporte de PSRAM para búferes dobles de imagen JPEG, programado con cable Micro-USB mediante su adaptador/programador y alimentado en operación continua a 5 V.

#### B. Nodo de Señalización y Alimentación Autónoma (ESP32 LCD)

- **ESP32 DevKit V1 (30 pines, USB Tipo-C):** controla la pantalla, los LEDs y la comunicación Wi-Fi con el PC.
- **Shield Expansor ESP32 (_Terminal Adapter_ 30 pines):** placa con borneras de tornillo que evita falsos contactos de cables _jumper_ sueltos en el prototipo final.
- **Pantalla LCD 16×2 con adaptador I2C (PCF8574):** conectada en solo 4 cables (`SDA -> GPIO 21`, `SCL -> GPIO 22`, `VCC -> 5 V`, `GND`).
- **LEDs de señalización (verde `GPIO 25`, amarillo `GPIO 26`, rojo `GPIO 27`)** con resistencias limitadoras de $220\ \Omega$.
- **Sistema de energía portátil:**
  - **2 baterías recargables Li-Ion 18650** (3.7 V) en **portabatería 18650** con **interruptor basculante ON/OFF**.
  - **Módulo cargador TP4056** con circuito de protección para carga segura de celda Li-Ion.
  - **Módulo elevador DC-DC Step-Up Boost (0.9–5 V → 5 V USB-A):** eleva el voltaje de la batería a 5 V estables para alimentar el ESP32 y la pantalla LCD sin caídas de tensión por consumo Wi-Fi.
- **Carcasa e integración mecánica:** maqueta impresa en 3D con fijación mediante tornillería pequeña (`M2/M3`), cableado interno de alimentación y protoboard empleado durante la etapa previa de pruebas en banco.

---

### Fase 3: Diseño y Entrenamiento del Detector Facial Propio desde Cero

Una de las decisiones técnicas clave fue **no depender de modelos genéricos preentrenados para localizar rostros**, sino construir y entrenar desde cero un detector convolucional ligero adaptado al tamaño de entrada `640×480`.

#### 3.1. Dataset, Procedencia y Política de Etiquetado

- **Dataset base:** **WIDER FACE** (_Yang et al., CVPR 2016_, Multimedia Laboratory — **MMLab, The Chinese University of Hong Kong, CUHK**), web oficial `http://shuoyang1213.me/WIDERFACE/`.
- **Origen de descarga verificado (`data/external_raw/wider/PROVENANCE.md`):** descargado el **9 de octubre de 2026** desde el repositorio oficial en **Hugging Face** (`CUHK-CSE/wider_face`, https://huggingface.co/datasets/CUHK-CSE/wider_face, enlazado desde la web oficial), bajo licencia **CC BY-NC-ND 4.0** (uso de investigación local no comercial, sin redistribución):
  - `WIDER_train.zip` (**1.36 GB**, 12,880 imágenes).
  - `WIDER_val.zip` (**345.9 MB**, 3,226 imágenes).
  - `wider_face_split.zip` (**3.42 MB**, archivos de _ground truth_ `wider_face_train_bbx_gt.txt`, `wider_face_val_bbx_gt.txt`, `.mat` y `readme.txt`).
  - _(No se descargó `WIDER_test.zip` porque no incluye etiquetas públicas supervisadas)._
- **Validación e integridad local:** **16,106 imágenes** verificadas (`0` archivos faltantes) y partición global unificada sin solapamiento (`data/external_derived/wider/particion_global_v1.json`, `seed = 42`) de **14,339 imágenes en `train` / 532 en `val` / 1,235 en `test`**.
- **Política estricta de cajas (_ground truth_):**
  - **38 cajas degeneradas** (`w <= 0` o `h <= 0`) excluidas de todo el pipeline.
  - **2,984 regiones** marcadas con `invalid == 1` en WIDER FACE etiquetadas como `ignore (-1)` para no penalizar ni como objeto ni como fondo.
  - Se añadieron **4 imágenes sin rostros como negativos puros** para reducir falsos positivos en paredes, pizarras o fondos de aula.

#### 3.2. Arquitectura de la Red (`Detector` en `app/centinela/vision/detector_facial.py`)

Se implementó un detector **single-stage multi-escala con anclas** de **2,365,005 parámetros entrenables** (sin _backbone_ preentrenado):

1. **Backbone convolucional de 5 etapas:** cada bloque `blk(ci, co, stride)` encadena `Conv2d(3×3, stride=s, padding=1) -> BatchNorm2d -> ReLU -> Conv2d(3×3, padding=1) -> BatchNorm2d -> ReLU`:
   - `c1`: `3 -> 32` (`stride=2`, salida `320×240`)
   - `c2`: `32 -> 64` (`stride=2`, salida `160×120`)
   - `c3`: `64 -> 128` (`stride=2`, salida **`80×60`**, mapa de características **`s=8`** para rostros pequeños)
   - `c4`: `128 -> 256` (`stride=2`, salida **`40×30`**, mapa **`s=16`** para rostros medianos)
   - `c5`: `256 -> 256` (`stride=2`, salida **`20×15`**, mapa **`s=32`** para rostros grandes/cercanos)
2. **Cabezas de detección (`1×1 Conv` por cada escala `[8, 16, 32]`):**
   - `obj`: predice _objectness_ (probabilidad de rostro) para `n_anc = 3` anclas por celda.
   - `box`: predice 4 desplazamientos por ancla (`dx, dy, dw, dh`). Inicialización de pesos con $\mathcal{N}(0, 0.01)$ y sesgo en cero.
3. **Sistema de anclas multi-escala (18,900 anclas en total sobre `640×480`):**
   - `stride 8` (`80×60×3` = `14,400` anclas): tamaños `[16, 32, 64]` px
   - `stride 16` (`40×30×3` = `3,600` anclas): tamaños `[32, 64, 128]` px
   - `stride 32` (`20×15×3` = `900` anclas): tamaños `[64, 128, 256]` px

#### 3.3. Asignación de Targets, Función de Pérdida e Hiperparámetros

- **Asignación por IoU:**
  - `IoU >= 0.50` (`POS_IOU`) → ancla positiva (`obj = 1`).
  - `IoU < 0.40` (`NEG_IOU`) → ancla negativa / fondo (`obj = 0`).
  - `0.40 <= IoU < 0.50` o solapamiento con zona `invalid=1` (`IoU >= 0.50`) → ignorada (`obj = -1`).
- **Codificación de cajas:** desplazamiento normalizado respecto al centro/tamaño del ancla `(dx/aw, dy/ah, log(gw/aw), log(gh/ah))`.
- **Función de pérdida combinada:**
  - Clasificación de presencia de rostro: `BCEWithLogitsLoss` sobre anclas válidas (`obj >= 0`).
  - Regresión geométrica: `Smooth L1 Loss` sobre anclas positivas (`obj == 1`), promediada entre las 3 escalas.
- **Entrenamiento reproducible y tolerante a cortes (`entrenar_detector_facial_wider.py`):**
  - Preprocesamiento: redimensionado bilineal a `640×480`, normalización RGB con media `[0.485, 0.456, 0.406]` y desviación `[0.229, 0.224, 0.225]`.
  - Optimizador **Adam** (`lr = 1e-3`), **batch size = 8**, semilla determinista `SEED = 42`, ejecutado sobre GPU **NVIDIA RTX 3050 Laptop (6 GB VRAM)** con **CUDA obligatorio** (salvo `--cpu`).
  - Scheduler `ReduceLROnPlateau(mode="min", factor=0.5, patience=3)` y parada temprana (_early stopping_, `patience=6`).
  - Guardas de ingeniería: archivo `.lock` con verificación de PID para evitar ejecuciones duplicadas, guardado atómico (`tmp + os.replace`), soporte `--init` (_warm-start_ desde segmento previo) y `--resume` (restaurando pesos, optimizador, scheduler, `wait`, historial y estados RNG de Python/NumPy/PyTorch/CUDA).

#### 3.4. Resultados Reales del Entrenamiento y Evolución del Checkpoint (`models/detector_facial.pth`)

El entrenamiento se ejecutó en dos segmentos progresivos:

- **Segmento 1 (`4` épocas, referencia congelada):** alcanzó en validación **`F1 = 0.550`**, **`Recall = 0.444`** y **`AP50 = 0.498`**.
- **Segmento 2 (`best.pth` → modelo final desplegado en `models/detector_facial.pth`):** reanudado desde `detector_seg2/last.pth` (`epochs = 14` configuradas), elevó las métricas de detección en validación hasta **`F1 = 0.658`** y **`AP50 = 0.609`**, alcanzando su mejor pérdida de validación en la época 8:

| Época (seg. 2) | `train_loss`  |  `val_loss`   | Observación                                  |
| :------------: | :-----------: | :-----------: | :------------------------------------------- |
|  Inicio ref.   |       —       |   `0.01177`   | Línea base de validación                     |
|       1        |   `0.00885`   |   `0.01017`   | Descenso inicial rápido                      |
|       2        |   `0.00795`   |   `0.00983`   | Mejora sostenida                             |
|       3        |   `0.00724`   |   `0.00916`   | Mejor validación parcial                     |
|       4        |   `0.00666`   |   `0.00921`   | Ligera meseta                                |
|       5        |   `0.00622`   |   `0.00880`   | Recuperación                                 |
|       6        |   `0.00574`   |   `0.00865`   | Ajuste fino                                  |
|       7        |   `0.00535`   |   `0.00870`   | Oscilación mínima                            |
|  **8 (Best)**  | **`0.00502`** | **`0.00862`** | **Checkpoint final desplegado (`best.pth`)** |

En inferencia (`infer()`), las predicciones se filtran por `score > 0.05`, se decodifican a coordenadas `xyxy`, se recortan al marco `640×480`, pasan por **NMS (Non-Maximum Suppression)** propio (`nms_thr=0.5`, `topk=500`) y se filtran al umbral de operación (`thr = 0.50` en vigilancia).

---

### Fase 4: Reconocimiento por Embeddings, Tracking y Optimización de Rendimiento

Una vez detectados los rostros, el sistema debía reconocer múltiples personas en tiempo real sin congelar la interfaz ni requerir reentrenamiento al matricular nuevos alumnos:

1. **Extracción de Embeddings sin reentrenamiento (`app/centinela/vision/rostros.py`):**
   - Cada caja detectada con lado mínimo $\ge 60\text{ px}$ se recorta con un margen relativo de $+25\%$ (`recorte_cara`) para preservar el contorno facial.
   - Los recortes de todos los rostros de un frame se redimensionan a `160×160` y se apilan en un **lote único (`extraer_embeddings_lote`)**, normalizados al rango `[-1, 1]`.
   - Un modelo **FaceNet (`InceptionResnetV1` preentrenado en VGGFace2 vía `facenet-pytorch`)** genera vectores de **512 dimensiones normalizados $L_2$** (importación perezosa de PyTorch para que la ventana abra sin esperar ~7 s de carga inicial, y carga protegida con `threading.Lock`).
   - En GPU CUDA se activa `torch.backends.cudnn.benchmark = True`, tensores de media/desviación residentes en GPU, `torch.inference_mode()` y `torch.amp.autocast("cuda", dtype=torch.float16)`, además de caché de anclas planas en dispositivo (`_ANCH_FLAT_CACHE`).
2. **Comparación matricial vectorizada y doble umbral:**
   - Las referencias activas se preapilan en una matriz `_refs_mat` ($N_{\text{alumnos}} \times 512$): un solo producto matriz-vector calcula simultáneamente la similitud coseno contra toda la base de alumnos.
   - Una identidad solo se acepta si supera tanto el **umbral global** (`0.70` por defecto) como el **umbral individual del alumno**.
3. **Seguimiento temporal, confirmación y anti-duplicado (`camara_hilo.py`):**
   - Los rostros entre frames se asocian por distancia euclidiana entre centros ($\le 100\text{ px}$, con margen de tolerancia ante oclusiones breves).
   - El estudiante debe mantenerse reconocido **3.0 segundos continuos** (`segundos_confirmacion`) antes de disparar el registro; durante ese lapso el HUD muestra una barra/anillo de progreso y el ESP32 LCD muestra `PROCESANDO xx%`.
   - Al confirmarse, la ventana anti-duplicado (`30 s` en app, `300 s` de resguardo en `db.ventana_abierta`) evita múltiples marcas repetidas y calcula la permanencia diaria.
4. **Optimizaciones críticas de latencia en el PC (`ventana_principal.py` + `camara_hilo.py`):**
   - **Desacoplamiento captura vs. IA:** el hilo lector captura y decodifica frames sin bloquearse esperando a PyTorch, mientras un **hilo trabajador de IA persistente (`_ai_thread`)** procesa siempre el último frame disponible.
   - **Lectura MJPEG sin bloqueo por cola de chunk:** se reemplazó `read(1024)` de `urllib` (que bloqueaba ~300 ms esperando llenar 1 KB en transferencias HTTP _chunked_) por `read1(16384)` sobre `bytearray`, reduciendo la latencia de primer byte por frame de ~300 ms a ~2 ms.
   - **HUD fluido a 60 fps:** filtro **One-Euro** + interpolación suave en coordenadas normalizadas (`_cajas_norm_display`) para que los recuadros sigan la cara sin saltos entre pasadas de IA, dibujo de esquinas curvas estilo FaceID y caché de etiquetas estáticas (`_TAG_STATIC_CACHE`).
   - **Renderizado zero-copy en Qt (`VideoWidget`):** uso directo de `QImage.Format.Format_BGR888` sin conversiones extra BGR→RGB ni copias de QPixmap, recortado mediante `QPainterPath` cacheado al tamaño del widget y telemetría discreta en vivo (`FPS · ms`) en cada cámara.

---

### Fase 5: Desarrollo de los Firmwares Embebidos (`firmware/`)

#### 5.1. Firmware de Cámara Wi-Fi (`firmware/CentinelaCamWifi/CentinelaCamWifi.ino`)

Basado en doble instancia de `esp_http_server` (de modo que si el stream en el puerto 81 sufre un corte de cliente, el servidor de control en el puerto 80 sigue respondiendo sin reiniciar la placa):

- **Puerto 80 (Control y diagnóstico):**
  - `/` → estado actual en JSON/texto (resolución, PSRAM, `fps_max`, `calidad`, RSSI).
  - `/jpg` o `/foto` → captura instantánea JPEG.
  - `/res?val=QVGA|VGA|SVGA`, `/fps?val=0..60`, `/calidad?val=10..40` y `/config?res=...&fps=...&calidad=...` → ajuste dinámico en caliente sin reflashear.
- **Puerto 81 (Streaming MJPEG):**
  - `/stream` (acepta parámetros `?res=&fps=&calidad=` directamente desde la URL generada por la app para el tipo de cámara `ESP32-CAM`).
  - Pinning al Core 1, `TCP_NODELAY = 1`, cabecera HTTP + frame JPEG unificados para reducir paquetes TCP, **doble búfer en PSRAM** con `CAMERA_GRAB_LATEST` (evita servir frames viejos encolados), calibración de sensor (`gainceiling`, `lenc`, `bpc`, `wpc`), **hasta 25 fps** (`FPS_MAX = 25`), calidad JPEG `16`, y mDNS `centinela-cam.local`.

#### 5.2. Firmware Receptor LCD + LEDs (`firmware/CentinelaLcd/CentinelaLcd.ino`)

- Expone `GET /estado?e=<estado>&f1=<fila_1>&f2=<fila_2>`, `GET /` (panel web de diagnóstico) y `GET /ping` bajo mDNS **`centinela-lcd.local`**.
- Actualiza las 2 filas de 16 caracteres del **LCD 16×2 I2C** únicamente cuando el texto cambia (evitando parpadeo del HD44780) y conmuta los 3 LEDs físicos según el estado del reconocimiento:
  - `esperando`: LED azul/apagado según estado neutro.
  - `procesando`: LED amarillo (`GPIO 26`).
  - `confirmado`: LED verde (`GPIO 25`).
  - `desconocido` / `incompleto`: LED rojo (`GPIO 27`).

---

### Fase 6: Red Local, Celular como Cámara y Enlace Wi-Fi Optimizado

#### 6.1. Teléfonos como Cámaras Inalámbricas (`app/centinela/red/servidor_web.py`)

Los navegadores móviles bloquean el acceso a `navigator.mediaDevices.getUserMedia()` si no existe **HTTPS** (contexto seguro). Para resolverlo sin configuración manual de certificados ni servidores externos:

1. **Certificado autofirmado automático (`cryptography`):** se genera en `data/certs/` incluyendo en el **SAN** (`SubjectAlternativeName`) tanto `127.0.0.1` como la IP LAN actual (regenerándose automáticamente si cambia la red Wi-Fi).
2. **Descubrimiento local mDNS (`zeroconf`):** anuncia `https://centinela.local:8443` en la LAN.
3. **Transporte binario de ultra baja latencia:**
   - WebSocket RFC 6455 implementado directamente sobre sockets Python con `TCP_NODELAY = 1` y búfer `_SocketBuffer` alineado a 16 KB TLS.
   - En el teléfono (`/telefono`): captura sincronizada al refresco del sensor mediante `requestVideoFrameCallback`, pre-codificación en **`OffscreenCanvas` 1-deep pipelining**, despacho inmediato tras `ack` del servidor y **HUD local a 60 fps** con coordenadas normalizadas recibidas del PC.
   - Respaldo automático HTTP/1.1 Keep-Alive (`/api/telefono/frame`) y panel de **Dispositivos** en el PC (`panel_dispositivos.py`) para fijar políticas remotas en tiempo real (_Libre_, _Ocultar controles_, _Bloquear pantalla completa_).
   - Visor web (`/`, `/stream`, `/foto`, `/api/asistencia`, `/api/status`) para consulta desde cualquier dispositivo en la red.

#### 6.2. Enlace Wi-Fi con el ESP32 LCD y Motor de Animaciones (`enlace_wifi.py`, `estado_lcd.py`, `lcd_animacion.py`)

- **`EnlaceWifi`:** utiliza una conexión persistente `http.client.HTTPConnection` con **HTTP/1.1 Keep-Alive**, `TCP_NODELAY = 1`, caché de resolución mDNS (evita la penalización de ~1 s por consulta `.local` en Windows) y reconexión automática en 1 intento ante corte.
- **`lcd_animacion.py`:** genera animaciones estrictamente válidas para HD44780 (exactamente 16 caracteres por línea, ASCII seguro sin tildes ni caracteres de control): barra de progreso por bloques, desplazamiento _marquesina_ para nombres largos, y destello de confirmación sincronizados tanto con el hardware físico como con el widget `SimuladorLCD`.

---

### Fase 7: Ingeniería de Software — Interfaz Fluent UI, Datos y Gestión Académica

La aplicación de escritorio (`PyQt6` + `PyQt6-Fluent-Widgets`) organiza toda la operación en 6 secciones laterales:

1. **Vigilancia (`ventana_principal.py`):** grilla dinámica $1 \dots N$ de cámaras (Webcam local, ESP32-CAM con constructor automático de URL `res/fps/calidad`, HTTP MJPEG o Teléfono), tarjetas de rostros en verificación en vivo y `SimuladorLCD`.
2. **Asistencias (`ventana_principal.py` + `widgets_historial.py`):** matriz agrupada por **curso → sección** y rango de fechas, cálculo automático de **puntual / tardanza / falta** según el horario y tolerancia del curso/sección, edición/justificación manual (`asistencia_manual`), permanencia en minutos y exportación a **CSV**.
3. **Alumnos (`ventana_principal.py` + `dialogo_alumno.py` + `dialogo_captura.py`):** galería con búsqueda instantánea en memoria, caché de miniaturas en disco (`ui_util.py`), alta/edición con ficha completa (nombre, apellidos, DNI, tutor, dirección, condición), captura directa desde cámara sin colisionar con la vigilancia (pausa/reanuda la cámara compartida) y baja lógica que conserva el historial.
4. **Cursos y horarios (`panel_clases.py` + `dialogo_horarios.py`):** gestión jerárquica Curso → Secciones → Alumnos asignados + Franjas horarias (días de semana, rango de horas y fechas de vigencia opcionales) + tolerancia de tardanzas independiente por curso y por sección.
5. **Dispositivos (`panel_dispositivos.py`):** monitoreo y control de políticas de los teléfonos conectados.
6. **Configuración (`panel_configuracion.py`):** sub-secciones segmentadas para Cámaras (incluyendo prueba de conectividad previa sin cargar modelos), Parámetros de reconocimiento/horarios, Servidor web y **Exportar e importar**.

**Persistencia dual (`core/config.py`, `core/gestor_alumnos.py`, `core/db.py`):**

- `alumnos.json` actúa como fuente de verdad de alumnos e inscripciones multi-curso (escritura atómica `.tmp + os.replace`, caché validada por `(st_mtime_ns, st_size)` y protección con lock para concurrencia).
- `centinela.sqlite` almacena 4 tablas relacionales con índices y claves foráneas activas (`PRAGMA foreign_keys=ON`): `alumnos`, `asistencia`, `permanencia` y `asistencia_manual`.
- `config.json` persiste cámaras, cursos, franjas horarias, parámetros de IA, ajustes web y animaciones LCD de forma atómica.

---

### Fase 8: Sistema de Exportación e Importación Portátil (`.centinela`)

Para evitar depender de copias manuales de carpetas o perder fotos al migrar de PC o compartir grupos entre aulas, se implementó el sistema de paquetes **`.centinela`** (`core/respaldo.py` + `dialogo_respaldo.py`):

- **Formato:** archivo ZIP autocontenido y atómico que agrupa `manifest.json`, `config.json`, `cursos.json`, `alumnos.json` (con embeddings 512-d), carpeta `imagenes/<id>.<ext>` con todas las fotos de referencia originales y `asistencia.json` (las 3 tablas de historial).
- **Exportación total o granular por grupos:**
  - Desde **Configuración → Exportar e importar** se puede exportar el respaldo completo o elegir secciones/cursos específicos (presets _Todo_ / _Solo configuración_).
  - Desde **Cursos y horarios** cada tarjeta de curso tiene un botón rápido para exportar ese curso con sus franjas, **únicamente los alumnos inscritos en él**, sus fotos e historial.
- **Importación inteligente con vista previa y seguridad:**
  - `inspeccionar_paquete()` valida la estructura y rechaza rutas maliciosas (_path traversal_ tipo `../`) antes de extraer nada.
  - Modo **Combinar**: fusiona cámaras/configuración, une cursos y horarios sin duplicarlos, identifica alumnos existentes por DNI o nombre completo, **remapea automáticamente colisiones de `alumno_id` (`E001` → siguiente libre) junto con sus fotos y claves foráneas SQLite**, y evita duplicar marcas de asistencia.
  - Modo **Reemplazar**: sobrescribe limpiamente solo las secciones marcadas preservando la integridad referencial SQLite.
  - Al finalizar, la UI recarga en caliente cámaras, referencias en memoria, caché de avatares, cursos e historial sin reiniciar la aplicación.

---

### Fase 9: Modularización, Empaquetado Ejecutable (`.exe`) y Verificación

1. **Modularización limpia del repositorio:** se consolidó una única versión canónica sin etiquetas de versión (`app/centinela/` dividida en `core/`, `vision/`, `red/`, `lcd/`, `ui/{paneles,dialogos,widgets}`; `firmware/` en la raíz con `CentinelaCamWifi/` y `CentinelaLcd/`; `models/detector_facial.pth`; `assets/`; `scripts/`; `tests/`).
2. **Resolución unificada de rutas (`core/rutas.py`):** detecta si corre desde código fuente o congelado (`sys.frozen` / `sys._MEIPASS`), leyendo el modelo y SVGs empaquetados dentro del binario y manteniendo una carpeta `data/` editable junto al `.exe`.
3. **Script de compilación Windows (`scripts/construir_exe.py`):** genera automáticamente el `.ico` multi-resolución desde `assets/favicon.svg`, excluye dependencias opcionales pesadas no usadas (`mediapipe`, `scipy`, `jax`, `matplotlib`, `tkinter`), soporta `--onedir`, `--onefile`, `--con-datos`, `--incluir-facenet` (uso 100 % offline) y `--dry-run`.
4. **Verificación automatizada:**
   - Modo diagnóstico sin GUI (`python app/centinela/main.py --check` y `CentinelaControl.exe --check`).
   - Pruebas unitarias de animaciones HD44780 (`tests/test_lcd_animacion.py`) y pruebas de aislamiento temporal/seguridad/UI para respaldos `.centinela` (`tests/test_respaldo.py`).

---

## 3. Arquitectura Técnica del Sistema

### 3.1. Arquitectura General IoT (Hardware, Red Local y PC)

El sistema se divide en nodos físicos/móviles distribuidos en el aula (sobre Wi-Fi LAN) y la aplicación central en PC:

- **Nodos IoT en el aula (Wi-Fi LAN):**
  - **ESP32-CAM (OV2640):** ejecuta el firmware `CentinelaCamWifi` con servidor HTTP de control en el puerto 80 (`/jpg`, `/config`, estado) y streaming MJPEG en el puerto 81 (`/stream`) a hasta 25 fps.
  - **Teléfono móvil (HTTPS):** accede al cliente web del sistema usando WebRTC / Canvas y `requestVideoFrameCallback`, enviando frames por WebSocket binario y pintando un HUD local a 60 fps.
  - **Webcam local USB:** captura directa por OpenCV sin pasar por red.
  - **ESP32 DevKit + LCD 16×2 I2C + 3 LEDs:** nodo de retroalimentación portátil alimentado con batería 18650, cargador TP4056 y elevador Step-Up a 5 V; expone su servidor HTTP para recibir estados visuales en el aula.

- **PC Principal — Aplicación Centinela Control:**
  - **`CamaraHilo` (`QThread`):** ingesta frames de cada fuente (lector MJPEG `read1()`, WebSocket o OpenCV) de forma asíncrona.
  - **`ServidorWeb` HTTPS + mDNS:** publica `centinela.local:8443` con WebSocket binario y endpoints web para teléfonos y visor remoto.
  - **Trabajador de IA persistente:** ejecuta el detector facial propio y FaceNet en GPU CUDA o CPU sobre el último frame disponible.
  - **Tracking y suavizado:** asocia rostros por centroide (`<= 100 px`), exige 3.0 s de confirmación continua, aplica filtro One-Euro para el HUD y controla ventanas anti-duplicado.
  - **Persistencia local:** SQLite 3 + `alumnos.json` + paquetes portátiles `.centinela`.
  - **`EnlaceWifi` + motor LCD:** mantiene HTTP/1.1 Keep-Alive con el ESP32 receptor enviando animaciones 16×2 válidas.
  - **Interfaz PyQt6 Fluent UI:** organiza las pantallas de Vigilancia, Asistencias, Alumnos, Cursos, Dispositivos y Configuración.

- **Flujo de comunicación entre nodos y PC:**
  - La ESP32-CAM transmite video hacia `CamaraHilo` vía `HTTP MJPEG :81/stream`; la webcam USB entrega frames directos a `CamaraHilo`.
  - El teléfono intercambia frames JPEG binarios y coordenadas JSON bidireccionalmente con `ServidorWeb` (`WSS`), el cual deposita los frames frescos en `CamaraHilo`.
  - `CamaraHilo` pasa el último frame al trabajador de IA, que devuelve cajas y embeddings 512-d al módulo de tracking.
  - Al confirmar o evaluar un rostro, el tracking actualiza los recuadros y progreso en la interfaz Fluent UI, registra asistencia/permanencia en SQLite (consultada por la UI) y envía el estado a `EnlaceWifi`, que lo despacha por `GET /estado` (HTTP Keep-Alive) al ESP32 LCD.

### 3.2. Estructura Modular del Código Fuente (`app/centinela/`)

La aplicación desktop está organizada en paquetes con responsabilidades separadas:

- **Punto de entrada:**
  - `app/centinela/main.py` y `__main__.py`: inicializan la aplicación Qt y soportan el flag `--check` para validación sin entorno gráfico.
- **`centinela.core` (núcleo y persistencia):**
  - `rutas.py`: resolución unificada de rutas en modo desarrollo y ejecutable congelado PyInstaller (`sys.frozen` / `sys._MEIPASS`).
  - `config.py`: gestión atómica de `config.json`, cursos, franjas horarias y constructor de URL para ESP32-CAM.
  - `db.py`: base de datos SQLite (`alumnos`, `asistencia`, `permanencia` y `asistencia_manual`) con integridad referencial.
  - `gestor_alumnos.py`: escritura atómica de `alumnos.json` con caché validada y sincronización hacia SQLite.
  - `respaldo.py`: exportación e importación de paquetes ZIP portátiles `.centinela`.
- **`centinela.vision` (detección, embeddings y captura):**
  - `detector_facial.py`: `Backbone` convolucional de 5 etapas, `Detector` multi-escala, decodificación de anclas y NMS.
  - `rostros.py`: carga perezosa, inferencia en FP16 del detector propio y extracción en lote de embeddings 512-d con FaceNet.
  - `camara_hilo.py`: captura asíncrona de cámaras, hilo trabajador de IA, tracking espacial y suavizado HUD One-Euro.
- **`centinela.red` y `centinela.lcd` (comunicaciones y pantalla física):**
  - `servidor_web.py`: servidor HTTPS con certificados SAN automáticos, descubrimiento mDNS y WebSocket binario RFC 6455.
  - `enlace_wifi.py`: cliente HTTP/1.1 Keep-Alive con `TCP_NODELAY` y caché de resolución mDNS.
  - `estado_lcd.py`: almacén de estado _thread-safe_ compartido entre hilos de cámara y enlace Wi-Fi.
  - `lcd_animacion.py`: generación de marquesinas, barras de progreso y mensajes ASCII seguros de 16×2 caracteres.
- **`centinela.ui` (interfaz gráfica Fluent UI):**
  - `ventana_principal.py`: ventana principal y widget `VideoWidget` zero-copy.
  - `paneles/`: `panel_clases`, `panel_configuracion` y `panel_dispositivos`.
  - `dialogos/`: `dialogo_alumno`, `dialogo_captura`, `dialogo_horarios` y `dialogo_respaldo`.
  - `widgets/`: `simulador_lcd` y `widgets_historial`.

**Dependencias principales entre módulos:** `main.py` lanza `ventana_principal.py`, la cual coordina paneles, diálogos, widgets y los hilos de visión, red y persistencia. En visión, `camara_hilo` delega la inferencia a `rostros`, que consume `detector_facial`. Los módulos `rostros`, `config`, `db`, `gestor_alumnos` y `servidor_web` resuelven rutas mediante `rutas`; `respaldo` orquesta `config`, `db` y `gestor_alumnos`; y `enlace_wifi` consume las secuencias de `lcd_animacion` apoyadas en `estado_lcd`.

### 3.3. Flujo del Pipeline de Visión y Registro

1. **Recepción y preprocesamiento:** el frame entrante (Webcam USB, ESP32-CAM MJPEG o Teléfono WSS) se redimensiona a `640×480` RGB y se normaliza en GPU o CPU.
2. **Detección facial:** el detector propio (2.37M parámetros en 3 escalas `s8`/`s16`/`s32`) genera predicciones de objetividad y cajas candidatas.
3. **Filtrado geométrico:** se aplica NMS (`IoU = 0.5`) y se conservan únicamente rostros con `score >= 0.50` y tamaño mínimo de lado `>= 60 px`.
4. **Verificación de presencia:** si no hay rostros válidos en la escena, el HUD se mantiene limpio y el LCD permanece en estado `esperando`. Si existen rostros válidos, cada caja se recorta con `+25%` de margen y se redimensiona a `160×160` formando un lote único.
5. **Extracción y comparación de identidad:** FaceNet (`InceptionResnetV1` VGGFace2) calcula el embedding de 512 dimensiones normalizado $L_2$ para cada rostro, y mediante un producto matricial se obtiene la similitud coseno contra todas las referencias activas.
6. **Evaluación de umbral:** si el rostro no supera tanto el umbral global como el umbral individual del alumno, se etiqueta como `DESCONOCIDO` y enciende el LED rojo en el módulo LCD.
7. **Tracking temporal (3.0 s):** si la identidad es válida, se asocia por centroide (`<= 100 px`) entre frames y se acumula el tiempo continuo; mientras no complete `3.0 s` seguidos, el HUD muestra el anillo de progreso y el LCD indica `PROCESANDO xx%`.
8. **Registro y control anti-duplicado:** una vez cumplidos los `3.0 s`, si el alumno ya está dentro de la ventana anti-duplicado solo se actualiza su tiempo de permanencia sin duplicar la marca; en caso contrario, se inserta la entrada en SQLite, se calcula puntualidad o tardanza según la franja horaria del curso/sección y se confirma con LED verde en el LCD.

---

## 4. Valor Agregado del Proyecto

Frente a un sistema convencional de toma de lista o a un prototipo básico de clase (que suele limitarse a abrir una webcam en consola con un modelo descargado y guardar un CSV), **Centinela Control** aporta un conjunto concreto de diferenciales técnicos, operativos, económicos y éticos:

### 4.1. Comparativa Directa

| Dimensión                       | Método tradicional / prototipo típico                       | Centinela Control                                                                                      |
| :------------------------------ | :---------------------------------------------------------- | :----------------------------------------------------------------------------------------------------- |
| **Detección facial**            | Clasificador Haar Cascade genérico o API externa            | **Detector CNN propio desde cero** (2.37M params, multi-escala, entrenado en WIDER FACE)               |
| **Privacidad biométrica**       | Fotos enviadas a la nube o modelos reentrenados con alumnos | **100 % local (on-premise)** y _zero-training_ sobre estudiantes (vectores 512-d con FaceNet VGGFace2) |
| **Fuentes de video**            | Solo 1 webcam USB o 1 ESP32 fija                            | **Multi-cámara heterogénea simultánea:** ESP32-CAM, Webcam USB y **Teléfonos vía HTTPS/WebSocket**     |
| **Fluidez y latencia**          | UI congelada durante inferencia (~3–10 fps bloqueantes)     | Hilo lector desacoplado de IA + MJPEG `read1()` (2 ms) + One-Euro HUD a 60 fps + CUDA FP16             |
| **Retroalimentación al alumno** | El alumno no sabe si fue escaneado                          | **Nodo ESP32 portátil con LCD 16×2 animada y LEDs** (con batería 18650 + TP4056 + Step-Up)             |
| **Gestión académica**           | Lista plana de nombres sin contexto de clases               | **Multi-curso, secciones, franjas horarias con vigencia, tardanzas por sección y edición manual**      |
| **Portabilidad de datos**       | Dependencia manual de archivos sueltos o reinicio en cero   | **Paquetes `.centinela` (exportar/importar todo o por curso con fotos)** + respaldo CSV                |
| **Despliegue en PC**            | Requiere instalar Python y dependencias manualmente         | **Script de compilación PyInstaller a `.exe`** con datos editables y pesos offline opcionales          |

### 4.2. Pilares de Valor Agregado

1. **Soberanía y Privacidad Biométrica por Diseño:**
   No existen suscripciones en la nube ni transferencia externa de imágenes faciales. Además, al usar FaceNet únicamente como extractor geométrico de embeddings y comparar por similitud coseno en tiempo real, matricular o dar de baja a un alumno toma segundos (basta una foto de referencia) sin reentrenar jamás la red neuronal.

2. **Reutilización Inteligente de Dispositivos (Modo Teléfono HTTPS + WebSocket):**
   Si una cámara IoT falla, falta iluminación o el docente requiere un punto móvil adicional, cualquier celular en la misma red Wi-Fi se convierte al instante en cámara biométrica con HUD de retorno en pantalla en tiempo real —eliminando el punto único de fallo de depender solo de una placa embebida.

3. **Ingeniería de Rendimiento Real en Software y Firmware:**
   La optimización de extremo a extremo (_TCP_NODELAY_, `HTTP/1.1 Keep-Alive`, caché mDNS, doble búfer PSRAM en ESP32-CAM con control remoto `/config`, _pipelining_ con `OffscreenCanvas`, inferencia por lotes en CUDA FP16 y renderizado zero-copy `BGR888`) resuelve el problema típico de los prototipos IoT con visión: pasar de streams trabados de 2–3 segundos de retraso a una experiencia fluida utilizable en aula.

4. **Confirmación Temporal + Reglas Académicas Reales:**
   Un falso acierto instantáneo de un solo frame nunca registra asistencia errónea gracias a los 3 segundos continuos de tracking espacial, la ventana anti-duplicado, los umbrales configurables por alumno y la evaluación automática de tardanzas según la tolerancia específica de cada curso y sección.

5. **Portabilidad Operativa Total (`.centinela` + `.exe`):**
   El sistema no termina en el IDE: cuenta con paquetes `.centinela` para trasladar cursos completos con alumnos y fotos entre computadoras con remapeo automático de IDs sin conflictos, y con compilación automatizada a ejecutable Windows (`.exe`) listo para entregar a usuarios finales no técnicos.

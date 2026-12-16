# Manual de Usuario - Centinela Control

## Tabla de Contenidos

1. [¿Qué es Centinela Control?](#1-qué-es-centinela-control)
2. [Instalación y Arranque](#2-instalación-y-arranque)
3. [Cómo Conectar Cámaras y Dispositivos a la App](#3-cómo-conectar-cámaras-y-dispositivos-a-la-app)
    - [3.1. Webcam USB local](#31-webcam-usb-local)
    - [3.2. Cámara ESP32-CAM por Wi-Fi](#32-cámara-esp32-cam-por-wi-fi)
    - [3.3. Teléfono móvil como cámara inalámbrica](#33-teléfono-móvil-como-cámara-inalámbrica)
    - [3.4. Stream HTTP MJPEG genérico](#34-stream-http-mjpeg-genérico)
    - [3.5. Enlace opcional con pantalla LCD Wi-Fi](#35-enlace-opcional-con-pantalla-lcd-wi-fi)
4. [Guía de Uso por Sección](#4-guía-de-uso-por-sección)
    - [4.1. Orden recomendado de puesta en marcha](#41-orden-recomendado-de-puesta-en-marcha)
    - [4.2. Cursos y horarios](#42-cursos-y-horarios)
    - [4.3. Alumnos (ficha, foto facial y baja)](#43-alumnos-ficha-foto-facial-y-baja)
    - [4.4. Configuración (cámaras, reconocimiento y red)](#44-configuración-cámaras-reconocimiento-y-red)
    - [4.5. Vigilancia en tiempo real](#45-vigilancia-en-tiempo-real)
    - [4.6. Asistencias e historial](#46-asistencias-e-historial)
    - [4.7. Dispositivos y Visor Web](#47-dispositivos-y-visor-web)
5. [Exportar e Importar Respaldos (.centinela)](#5-exportar-e-importar-respaldos-centinela)
6. [Atajos de Teclado y Archivos de Datos](#6-atajos-de-teclado-y-archivos-de-datos)
7. [Solución de Problemas Frecuentes](#7-solución-de-problemas-frecuentes)

---

## 1. ¿Qué es Centinela Control?

**Centinela Control** es una aplicación de escritorio para Windows diseñada para automatizar el registro de asistencia en el aula mediante reconocimiento facial en tiempo real desde una o varias cámaras simultáneas (webcam USB, ESP32-CAM, stream HTTP o teléfonos celulares conectados por Wi-Fi).

Todo el análisis biométrico y el almacenamiento de datos se ejecutan **de forma 100 % local en tu PC**: no se envían fotografías a servicios externos en la nube y no es necesario reentrenar ningún modelo al matricular nuevos estudiantes.

La barra lateral izquierda organiza el flujo de trabajo en **6 secciones**:

| Sección | Función principal |
|---|---|
| **Vigilancia** | Visualización de cámaras en vivo, seguimiento de rostros en verificación, Simulación LCD 16×2 y control de inicio/parada. |
| **Asistencias** | Matriz de asistencia agrupada por curso y sección, cálculo automático de puntualidad/tardanza/falta, edición manual y exportación a CSV. |
| **Alumnos** | Galería de estudiantes con buscador instantáneo, ficha personal, captura o carga de foto facial y baja/reactivación lógica. |
| **Cursos y horarios** | Creación de cursos, secciones (por ejemplo `B1` y `C1`), tolerancias de tardanza, asignación de alumnos y franjas horarias. |
| **Dispositivos** | Monitoreo de teléfonos conectados al servidor web y control remoto de su pantalla (*Libre*, *Ocultar controles*, *Bloquear*). |
| **Configuración** | Alta y prueba de cámaras, parámetros de reconocimiento facial, servidor web local y exportación/importación `.centinela`. |

---

## 2. Instalación y Arranque

**Requisitos previos:** Windows 10/11 (64 bits), misma red Wi-Fi/LAN para cámaras en red o celulares, y opcionalmente GPU NVIDIA con CUDA (también funciona en CPU).

### Opción A: Descarga desde GitHub Releases (ejecutable `.exe` para Windows)
1. Ingresa a la última versión publicada en GitHub Releases:
    - Última versión: [https://github.com/iZeroKey/centinela-vial/releases/latest](https://github.com/iZeroKey/centinela-vial/releases/latest)
    - Todas las versiones: [https://github.com/iZeroKey/centinela-vial/releases](https://github.com/iZeroKey/centinela-vial/releases)
2. Descarga **`CentinelaControl-v1.0.0-Windows.zip`** (o el `.zip` de la última release) desde la sección **Assets**. Esta versión ya incluye los pesos locales de FaceNet para funcionar **100 % sin internet** desde el primer arranque.
3. Descomprime la carpeta en tu equipo (por ejemplo en `C:\CentinelaControl\`).
4. Haz doble clic en **`CentinelaControl.exe`** (la carpeta `data/` junto al ejecutable guarda tus datos y se crea automáticamente si aún no existe).
5. Si el Firewall de Windows solicita permiso de red al iniciar el servidor local, marca **Redes privadas** y pulsa **Permitir acceso**.

### Opción B: Ejecución desde el código fuente (Python 3.12)
Abre una terminal **PowerShell** en la raíz del proyecto (`centinela-vial`) y ejecuta:

```powershell
# Crear y activar entorno virtual con Python 3.12
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Instalar dependencias
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Antes de abrir la interfaz gráfica puedes validar módulos, rutas y modelo con:

```powershell
python app/centinela/main.py --check
```

Para iniciar la aplicación:

```powershell
python app/centinela/main.py
```

### Opción C: Compilar tu propio ejecutable `.exe`
Si modificaste el código fuente y quieres generar tu propio paquete ejecutable para Windows con PyInstaller:

```powershell
python -m pip install pyinstaller
python scripts/construir_exe.py --limpiar
```

Al finalizar la compilación, PyInstaller creará localmente la carpeta de salida `dist/CentinelaControl/` con `CentinelaControl.exe` (esta carpeta no forma parte del repositorio Git). Puedes añadir `--con-datos` para copiar tu carpeta `app/data/` actual y `--incluir-facenet` para empaquetar los pesos locales de FaceNet (uso sin conexión a internet desde el primer arranque).

> [!NOTE]
> Si ejecutas por primera vez sin `--incluir-facenet`, la librería descargará automáticamente los pesos de FaceNet (`vggface2`, ~107 MB) a la caché local de PyTorch la primera vez que se registre o reconozca un rostro.

---

## 3. Cómo Conectar Cámaras y Dispositivos a la App

Centinela Control soporta cuatro tipos de fuente de video que puedes combinar libremente en **Configuración → Cámaras**. Para cámaras en red (ESP32-CAM, HTTP o Teléfono), el PC y los dispositivos deben estar en la **misma red Wi-Fi / LAN**.

### 3.1. Webcam USB local
1. Conecta la cámara USB al PC.
2. En la app ve a **Configuración → Cámaras** y pulsa **Agregar cámara**.
3. En **Tipo**, selecciona **Webcam local**.
4. Elige el dispositivo detectado en el desplegable (por ejemplo `0 · FHD Camera` o `1 · TE-9072`), o cambia a índice manual (`0`, `1`, `2`…) si tienes varias cámaras.
5. Pulsa **Probar conexión** para confirmar la recepción de imagen y haz clic en **Guardar**.

> [!TIP]
> Windows no permite que dos ventanas o programas abran la misma webcam USB al mismo tiempo. Si necesitas capturar la foto de un alumno mientras **Vigilancia** está activa, la app pausa automáticamente esa cámara durante la captura y la reanuda al cerrar el diálogo.

---

### 3.2. Cámara ESP32-CAM por Wi-Fi
Si tu ESP32-CAM tiene el firmware `firmware/CentinelaCamWifi/CentinelaCamWifi.ino` cargado con el nombre y clave de tu Wi-Fi (líneas `WIFI_SSID` y `WIFI_PASS`, en red de **2.4 GHz**):

1. Enciende la cámara en la misma red que el PC (su hostname mDNS por defecto es `centinela-cam.local`; también puedes ver su IP en el Monitor Serie a `115200` baud).
2. En la aplicación ve a **Configuración → Cámaras → Agregar cámara**.
3. Selecciona **Tipo: ESP32-CAM**.
4. En **Fuente**, escribe `centinela-cam.local` o la IP de la cámara (por ejemplo `192.168.18.50`).
5. Ajusta los parámetros propios de la ESP32-CAM:
    - **Resolución:** `QVGA`, `VGA` (recomendada) o `SVGA`.
    - **FPS máximos:** `0` a `60` (por defecto `25 fps`).
    - **Calidad JPEG:** `10` (máxima nitidez) a `40` (mayor compresión; `16`–`20` ofrece el mejor balance de fluidez).
    - Verás en tiempo real la **URL** generada automáticamente (por ejemplo `http://centinela-cam.local:81/stream?res=VGA&fps=25&calidad=16`).
6. Asigna el **Curso**, pulsa **Probar conexión** y luego **Guardar**.

![Diálogo Nueva cámara en modo ESP32-CAM](imagenes/manual/08_dialogo_camara_esp32.png)

---

### 3.3. Teléfono móvil como cámara inalámbrica
No es necesario instalar ninguna aplicación adicional en el celular: el navegador móvil se conecta directamente al servidor HTTPS integrado de Centinela Control.

1. En la app ve a **Configuración → Red y servidor** y verifica que el interruptor **Servidor web** esté en **On**.
2. Copia o consulta la dirección que aparece en **Estado del servidor web** (o en la pestaña **Dispositivos**), con el formato:
   `https://<IP_DEL_PC>:8443/telefono` (por ejemplo `https://192.168.18.15:8443/telefono`, o `https://centinela.local:8443/telefono`).
3. Conecta el teléfono al **mismo Wi-Fi** que el PC y abre esa URL en **Chrome** (Android) o **Safari** (iOS).
4. **Acepta el aviso de certificado autofirmado (solo la primera vez):**
    - El servidor genera un certificado propio en `data/certs/` porque los navegadores exigen HTTPS para habilitar la cámara del celular (`getUserMedia`).
    - En **Chrome:** toca *Configuración avanzada → Continuar a* `<IP>` *(no seguro)*.
    - En **Safari:** toca *Mostrar detalles → Visitar este sitio web*.
5. Concede el **permiso de cámara** cuando el navegador lo solicite.
6. En la interfaz del teléfono:
    - Opcionalmente escribe un nombre en **`Tu nombre (opcional)`** (por ejemplo `Celular Entrada`) para distinguirlo en el PC.
    - Selecciona la resolución (`720 px` por defecto) y alterna entre cámara frontal o trasera con **`Cambiar cámara`**.
    - Toca **`Pantalla completa`** para fijar el visor en el aula.
    - En la esquina superior izquierda verás **`● WS listo`** (o los `fps` y `ms` en tiempo real cuando está transmitiendo).
7. Vuelve al PC, abre **Configuración → Cámaras → Agregar cámara**, elige **Tipo: Teléfono**, selecciona tu celular en el desplegable (usa el botón de recarga si acaba de conectarse), marca **Activa en Vigilancia** y guarda.

![Vista real de la página /telefono en el navegador móvil](imagenes/manual/14_web_telefono.png)

---

### 3.4. Stream HTTP MJPEG genérico
Para cámaras IP externas u otras fuentes MJPEG por HTTP:

1. Abre **Configuración → Cámaras → Agregar cámara**.
2. Selecciona **Tipo: Stream HTTP genérico**.
3. Escribe la URL completa en **Fuente** (por ejemplo `http://192.168.18.50:81/stream`).
4. Pulsa **Probar conexión** y **Guardar**.

---

### 3.5. Enlace opcional con pantalla LCD Wi-Fi
Si utilizas el receptor externo con firmware `firmware/CentinelaLcd/CentinelaLcd.ino`, la aplicación le envía automáticamente por Wi-Fi el estado actual cada vez que cambia (sincronizado con el cuadro **Simulación LCD 16×2** de Vigilancia).

Para indicarle a la app la dirección del receptor LCD, edita `app/data/centinela/config.json` (o `data/centinela/config.json` si usas el `.exe`) y coloca su hostname mDNS o IP en `"host_lcd"`:

```json
{
  "host_lcd": "centinela-lcd.local",
  "lcd_animacion": {
    "activa": true,
    "velocidad": 1.0,
    "estilo_barra": "bloques",
    "marquesina": true,
    "iconos_ascii": true,
    "destello_confirmado": true
  }
}
```

- Si `centinela-lcd.local` no resuelve en tu red, escribe directamente su IP (por ejemplo `"192.168.18.60"`).
- Si dejas `"host_lcd": ""`, la app omite la conexión de red y muestra únicamente el simulador en pantalla.

---

## 4. Guía de Uso por Sección

### 4.1. Orden recomendado de puesta en marcha
1. **Cursos y horarios:** crea el curso, sus secciones y sus franjas horarias.
2. **Alumnos:** registra a cada estudiante con su correo `@ucvvirtual.edu.pe` y su foto facial.
3. **Cursos y horarios:** asigna los alumnos a cada sección (`B1`, `C1`, etc.).
4. **Configuración:** agrega y prueba tus cámaras y ajusta los parámetros de reconocimiento.
5. **Vigilancia:** inicia las cámaras para registrar asistencias en vivo.
6. **Asistencias:** revisa la matriz, realiza ajustes manuales si hacen falta y exporta a CSV.

---

### 4.2. Cursos y horarios

Desde **Cursos y horarios** administras la estructura académica de manera jerárquica (`Curso → Secciones → Alumnos asignados y Franjas horarias`).

![Pestaña Cursos y horarios con el curso GESTION DE INTERNET DE LAS COSAS y secciones B1 y C1](imagenes/manual/05_cursos_horarios.png)

1. **Crear un curso (`+ Nuevo curso`):**
    - **Nombre:** por ejemplo `GESTION DE INTERNET DE LAS COSAS`.
    - **Clases:** cantidad total de sesiones del ciclo (por ejemplo `15`; `0` significa *Sin límite*).
    - **Tardanza:** minutos de tolerancia tras la hora de inicio antes de considerar tardanza (por defecto `5 min`).
    - **Secciones:** opcionalmente puedes crearlas desde aquí separadas por coma (ej. `B1, C1`).
2. **Gestionar secciones (`+ Agregar sección` o icono lápiz `✎`):**
    - Cada tarjeta de sección muestra la cantidad de alumnos asignados y sus horarios.
    - Al crear o editar una sección puedes marcar **"Usar un margen de tardanza diferente en esta sección"** (en la captura superior, la **Sección B1** tiene insignia **`Tardanza 10 min`**, mientras que la **Sección C1** hereda los `5 min` del curso).
3. **Asignar alumnos a una sección (`Asignar alumnos`):**
    - Abre la lista de todos los alumnos activos, con buscador por apellido/nombre/DNI, filtro **Solo asignados** y botones **Marcar visibles / Desmarcar visibles**.
    - Un alumno puede estar inscrito en varios cursos, pero solo en **una sección por curso**. Si marcas a un alumno que estaba en otra sección del mismo curso, la tabla te indicará *Se moverá desde…*.
4. **Agregar o editar horarios (`+ Agregar horario`):**
    - Indica **Nombre** (ej. `Sesión Laboratorio`), **Curso**, **Sección** (o deja el horario para todas las secciones con el botón inferior **`Agregar horario para todas las secciones`**), **Días** (`L M X J V S D`), hora de **Inicio** y **Fin** (formato 24 h).
    - Marca **Limitar vigencia por fechas** (`Desde` / `Hasta`) si el horario aplica únicamente a un ciclo académico concreto (`2026-12-01 → 2026-12-22`).
5. **Exportar curso rápido:** el botón de compartir (`↗`) en la cabecera del curso genera un paquete `.centinela` con ese curso, sus horarios, únicamente los alumnos inscritos en él y su historial.

![Diálogo Nueva franja horaria](imagenes/manual/06_dialogo_franja.png)

---

### 4.3. Alumnos (ficha, foto facial y baja)

La pestaña **Alumnos** muestra la galería ordenada alfabéticamente por apellido, con búsqueda instantánea en tiempo real por apellido, nombre, DNI, teléfono, correo o condición.

![Galería de Alumnos con fotos y búsqueda](imagenes/manual/03_alumnos.png)

1. Pulsa **Agregar alumno** (o `Ctrl + N`) para crear un registro nuevo, o haz clic sobre la tarjeta de cualquier estudiante para editar su ficha.
2. Completa los campos disponibles:
    - **Nombre** y **Apellidos** (obligatorios).
    - **DNI**, **Teléfono**, **Email** (por ejemplo `usuario@ucvvirtual.edu.pe`), **Tutor**, **Tel. tutor**, **Condición** (`Regular` o `Irregular`) y **Notas**.
3. Asigna o actualiza la **foto facial** desde el panel derecho:
    - **`Capturar con cámara…`:** abre la vista en vivo de cualquiera de tus cámaras configuradas, pulsa **Capturar** y luego **Usar foto** (o **Repetir**).
    - **`Elegir archivo…`:** carga una fotografía `.jpg`, `.jpeg`, `.png`, `.bmp` o `.webp`.
4. Al pulsar **Guardar**, el sistema detecta el rostro en segundo plano, valida que sea único y claro, calcula su vector facial de 512 dimensiones y guarda la imagen.

![Diálogo Nuevo alumno (vista de registro)](imagenes/manual/04_dialogo_alumno.png)

> [!TIP]
> **Recomendaciones para la foto de referencia:** utiliza una foto frontal, con buena iluminación uniforme, sin sombras marcadas y con una sola persona en el encuadre.

#### Baja lógica y reactivación
- Al editar un alumno activo aparece el botón **`Dar de baja…`**, que cambia su estado a *inactivo* para excluirlo del reconocimiento **conservando todo su historial de asistencias**.
- Si deseas consultar o reactivar alumnos dados de baja, marca **`Ver inactivos`** en la barra superior de Alumnos, haz clic en su tarjeta y pulsa **`Reactivar`**.

---

### 4.4. Configuración (cámaras, reconocimiento y red)

La pestaña **Configuración** cuenta con cuatro sub-secciones en la barra superior:

#### Cámaras

![Configuración de Cámaras configuradas](imagenes/manual/07_configuracion_camaras.png)

- Muestra la tabla con **Nombre**, **Tipo**, **Fuente**, **Curso** asignado y el interruptor **Activa**.
- Al crear o editar una cámara también puedes ajustar **`Intervalo`** (`0.05 – 2.0 s`, por defecto `0.10 s`, frecuencia de análisis por cámara) y **`Recorte`** (`Original`, `16:9`, `4:3`, `1:1` o `21:9` para adaptar el encuadre mostrado).
- Puedes encender o apagar qué cámaras se abrirán en **Vigilancia** directamente desde el switch de la columna **Activa** sin tener que eliminarlas.
- Los botones inferiores permiten **Agregar cámara**, **Editar**, **Probar conexión** (verifica la cámara seleccionada antes de iniciar vigilancia) y **Quitar**.

#### Asistencia y horarios

![Parámetros de reconocimiento y horarios en Configuración](imagenes/manual/09_configuracion_asistencia.png)

| Parámetro | Valor por defecto | Descripción práctica |
|---|---|---|
| **Umbral de similitud** | `0.70` | Exigencia mínima de parecido facial (`0.10 – 0.99`). Súbelo (`0.75`) para ser más estricto; bájalo ligeramente (`0.65`) si hay poca luz o cámara de baja resolución. |
| **Segundos de confirmación** | `3.00 s` | Segundos continuos que el rostro debe permanecer reconocido antes de registrar la asistencia (`1.0 – 10.0 s`). |
| **Intervalo anti-duplicado** | `30 s` | Segundos mínimos entre marcas repetidas del mismo estudiante (`5 – 600 s`). |
| **Modo de escaneo** | `Uno` | `Uno` prioriza solo el rostro más grande/cercano; `Varios` evalúa todos los rostros visibles al mismo tiempo. |
| **Procesar 1 de cada N frames** | `1 frames` | En equipos sin GPU o con muchas cámaras, subir a `2` o `3` reduce la carga de CPU manteniendo fluida la vista previa. |
| **Aplicar horarios al marcado** | `Off` | Si lo activas (**On**), la app solo guarda asistencias cuando el alumno se encuentra dentro de una franja horaria activa de su curso/sección. |

Pulsa **Guardar parámetros** después de editar los valores numéricos o el modo de escaneo; se aplican de inmediato incluso si las cámaras están activas.

#### Red y servidor

![Configuración de Red y Servidor web](imagenes/manual/10_configuracion_red.png)

- Permite encender o apagar el **Servidor web** local sin reiniciar la aplicación y muestra en **Estado del servidor web** la URL exacta para conectar celulares (`https://<IP_PC>:8443/telefono`).

---

### 4.5. Vigilancia en tiempo real

![Pestaña Vigilancia con panel de cámara, Control, Simulación LCD 16x2 y Verificando rostros](imagenes/manual/01_vigilancia.png)

1. Pulsa **Iniciar cámaras** (o presiona **`F5`**). Se abrirán en grilla dinámica todas las cámaras que tengan activo su switch en Configuración.
2. En la cabecera de cada panel de video se muestran el nombre de la cámara, el curso asignado y las métricas en tiempo real (`FPS · ms`).
3. Cuando un estudiante aparece frente a la cámara:
    - El recuadro sobre el video y las tarjetas de **Verificando rostros** muestran el progreso hacia los `3.0 s` de confirmación.
    - **Verificando (turquesa):** identidad detectada acumulando tiempo continuo.
    - **Confirmado (verde):** asistencia registrada (`✓ Asistencia registrada hoy · HH:MM`) o ya marcada previamente en el día.
    - **Fuera de horario (ámbar):** alumno reconocido cuando *Aplicar horarios al marcado* está activado fuera de su franja.
    - **No registrado (gris/rojo):** rostro detectado que no coincide con ningún alumno activo.
4. **Simulación LCD 16×2:** muestra exactamente las dos líneas que recibe el módulo LCD físico (`ESPERANDO`, nombre y barra de progreso, `[OK]`, `DESCONOCIDO` o `INCOMPLETO`).
5. **Recargar embeddings:** calcula vectores faciales faltantes si agregaste fotos externamente.
6. Pulsa **Detener todas** (o **`F6`**) para cerrar todas las cámaras.

---

### 4.6. Asistencias e historial

![Pestaña Asistencias con matriz de secciones B1 y C1](imagenes/manual/02_asistencias.png)

La pestaña **Asistencias** agrupa los registros por **Curso → Sección** (en la imagen: `GESTION DE INTERNET DE LAS COSAS` con **`Sección B1`** de 20 alumnos y **`Sección C1`** de 21 alumnos):

- **Filtros superiores:** selecciona **Curso**, **Sección** (`Todas`, `B1`, `C1`), escribe en **`Buscar alumno…`** y usa **`Actualizar`** para recargar desde SQLite.
- **Switch `Detalles`:** activado muestra la hora exacta de entrada en cada celda (`07:58`, `08:15`); desactivado muestra únicamente iconos compactos.
- **Significado de colores y cálculo de porcentaje:**
    - **Verde (`Presente`):** ingreso dentro de la tolerancia de la sección (`1.0` punto en el porcentaje).
    - **Ámbar (`Tardanza`):** ingreso pasado el margen de tolerancia (`0.5` puntos).
    - **Rojo (`✕` Ausente):** día con clase programada sin registro de entrada (`0.0` puntos).
    - **Gris (`-` Sin clase / Sin registro):** día sin horario programado para esa sección.
- **Tooltip de detalle:** al pasar el cursor sobre una celda se muestra entrada, salida, minutos de permanencia, confianza promedio y cantidad de marcas.
- **Edición y justificación manual:** haz **clic sobre cualquier celda** de fecha para abrir el menú emergente y cambiar manualmente el estado a **Presente (Asistencia)**, **Tardanza**, **Ausente (Falta)** o **Vacío (Sin registro)**, ajustar la **Hora de entrada** y pulsar **Aplicar** (o **Auto** para revertir una edición manual).
- **Exportar CSV:** genera un archivo `.csv` (UTF-8 con separador `;`, listo para Excel) con `Fecha`, `Curso`, `Sección`, `Apellidos`, `Nombres`, `Estado`, `Entrada`, `Salida`, `Minutos` y `Marcas`.

---

### 4.7. Dispositivos y Visor Web

![Pestaña Dispositivos para gestionar teléfonos conectados](imagenes/manual/13_dispositivos.png)

En **Dispositivos** aparecen todos los teléfonos que abrieron `/telefono`, junto con su dirección IP, cámara seleccionada (frontal/trasera), última actividad y estado actual:

- **Liberar (`Libre`):** el celular muestra todos los controles (nombre, cambio de cámara y pantalla completa).
- **Ocultar controles (`Controles ocultos`):** oculta la barra inferior en el celular dejando solo el video y el HUD.
- **Bloquear (`Bloqueado`):** pone la página del teléfono en pantalla completa sin controles interactivos (ideal para equipos fijos en el aula).

Además, desde cualquier navegador en la misma red Wi-Fi puedes abrir el **Visor Web** en `https://centinela.local:8443/` (o `https://<IP_DEL_PC>:8443/`). Rutas disponibles del servidor local:

| Ruta HTTPS | Función |
|---|---|
| `/` | Visor web en vivo con el stream anotado y la asistencia del día. |
| `/telefono` | Interfaz móvil para usar el navegador del celular como cámara inalámbrica. |
| `/stream` | Transmisión MJPEG en vivo de la cámara activa. |
| `/foto` | Captura JPEG instantánea del frame actual. |
| `/api/asistencia` | Respuesta JSON con los registros de asistencia de hoy. |
| `/api/status` | Estado JSON en tiempo real de cámaras y teléfonos conectados. |
| `/ping` | Verificación rápida de disponibilidad del servidor (`{"ok": true}`). |

---

## 5. Exportar e Importar Respaldos (`.centinela`)

Desde **Configuración → Exportar e importar** puedes crear copias de seguridad completas o trasladar cursos y alumnos entre computadoras mediante paquetes **`.centinela`**.

![Subsección Exportar e importar datos](imagenes/manual/11_configuracion_respaldo.png)

### Exportar datos
Al pulsar **Exportar…** se abre el diálogo de selección:

![Diálogo Exportar datos y respaldo](imagenes/manual/12_dialogo_exportar.png)

- Puedes usar los botones rápidos **`Todo (respaldo completo)`** o **`Solo configuración`**, o marcar sección por sección:
    - Configuración general y cámaras.
    - Cursos, secciones y horarios (eligiendo qué cursos incluir).
    - Alumnos (todos los registrados o solo los inscritos en los cursos elegidos, junto con sus fotos y embeddings, y opcionalmente los dados de baja).
    - Historial de asistencias y ajustes manuales.

### Importar datos
1. Pulsa **Importar…** y selecciona un archivo `.centinela` (o `.zip` compatible).
2. La aplicación muestra una **vista previa** con la fecha del archivo y el resumen de cámaras, cursos, horarios, alumnos, fotos y asistencias disponibles.
3. Marca las secciones que deseas cargar y selecciona el modo:
    - **`Combinar con los datos actuales (recomendado)`:** fusiona cámaras y cursos sin duplicar, detecta alumnos existentes por DNI o nombre completo, **remapea automáticamente cualquier colisión de ID** junto con sus fotos y registros SQLite, y evita duplicar asistencias.
    - **`Reemplazar las secciones seleccionadas`:** sobrescribe por completo las secciones marcadas (pide confirmación previa).
4. Al finalizar, toda la interfaz recarga cámaras, alumnos, cursos e historial en caliente sin necesidad de reiniciar.

---

## 6. Atajos de Teclado y Archivos de Datos

### Atajos de teclado

| Atajo | Acción |
|---|---|
| `F5` | Iniciar todas las cámaras activas en **Vigilancia**. |
| `F6` | Detener todas las cámaras activas. |
| `Ctrl + N` | Abrir el diálogo **Nuevo alumno**. |
| `Ctrl + Q` | Cerrar la aplicación deteniendo cámaras y servidor web de forma segura. |

### Archivos de datos locales
*(En modo desarrollo se guardan en `app/data/`; en el ejecutable `.exe`, en la carpeta `data/` junto al binario).*

| Archivo / Carpeta | Contenido |
|---|---|
| `data/centinela/config.json` | Cámaras, cursos, secciones, horarios, parámetros de reconocimiento, web y `host_lcd`. |
| `data/centinela/centinela.sqlite` | Tablas relacionales `alumnos`, `asistencia`, `permanencia` y `asistencia_manual`. |
| `data/asistencia/alumnos.json` | Fichas de alumnos, inscripciones por curso/sección y embeddings 512-d. |
| `data/asistencia/referencia/` | Fotografías de referencia de los alumnos. |
| `data/certs/` | Certificado autofirmado (`centinela.crt`, `centinela.key`) regenerado automáticamente si cambia la IP del PC. |

---

## 7. Solución de Problemas Frecuentes

| Problema | Causa probable | Cómo resolverlo |
|---|---|---|
| **El celular no carga `https://<IP>:8443/telefono`** | Firewall de Windows bloqueando el puerto `8443` o teléfono en otra red Wi-Fi / datos móviles. | Conecta ambos equipos al mismo Wi-Fi, confirma que **Servidor web** está **On** en Configuración y permite el puerto TCP `8443` en el Firewall de Windows. |
| **El navegador del celular bloquea la cámara** | No se aceptó el certificado autofirmado o cambió la IP LAN del PC desde que se generó el certificado. | Reinicia el switch **Servidor web** (apagar/encender) en **Configuración → Red y servidor** para regenerar el certificado con la IP actual y acepta el aviso de seguridad en el navegador móvil. |
| **`centinela.local` o `centinela-cam.local` no abren** | La red Wi-Fi bloquea multicast mDNS (UDP `5353`). | Usa directamente la **IP numérica** del PC (mostrada en Configuración/Dispositivos) o la IP de la cámara. |
| **Error al probar webcam USB** | Otra aplicación (Zoom, Teams, Cámara de Windows) está usando la cámara. | Cierra el programa que ocupa la webcam y pulsa **Probar conexión** nuevamente. |
| **Un alumno aparece como `No registrado`** | Foto de referencia borrosa, iluminación muy diferente o umbral muy alto. | Actualiza su foto desde **Alumnos → Editar → Capturar con cámara…** con luz frontal o reduce el **Umbral de similitud** en **Configuración → Asistencia y horarios** (por ejemplo de `0.70` a `0.65`). |
| **La app va lenta en un PC sin GPU** | Varias cámaras procesando todos los frames en CPU. | Sube **Procesar 1 de cada N frames** a `2` o `3` en **Configuración → Asistencia y horarios** o reduce la resolución/FPS de la cámara ESP32-CAM. |
| **La asistencia no se guarda al confirmar el rostro** | Está activado **Aplicar horarios al marcado** y la hora actual está fuera de la franja del curso/sección del alumno. | Verifica las franjas en **Cursos y horarios** o desactiva temporalmente **Aplicar horarios al marcado** en Configuración. |

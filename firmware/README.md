# Firmware ESP32 — Centinela Control y Demos

Cada subcarpeta sigue la convención de **Arduino IDE** (carpeta con el mismo nombre que el archivo `.ino` principal).

| Carpeta | Archivo | Placa objetivo | Uso principal |
|---|---|---|---|
| [`CentinelaCamWifi/`](CentinelaCamWifi/CentinelaCamWifi.ino) | `CentinelaCamWifi.ino` | ESP32-CAM AI-Thinker (con o sin PSRAM) | Servidor dual HTTP: control en puerto `80` (`/`, `/jpg`, `/res`, `/fps`, `/calidad`, `/config`) y streaming MJPEG en puerto `81` (`/stream`) para **Centinela Control**. |
| [`CentinelaLcd/`](CentinelaLcd/CentinelaLcd.ino) | `CentinelaLcd.ino` | ESP32 Dev Module + LCD 16×2 I2C (`PCF8574`, SDA `GPIO21`, SCL `GPIO22`) + LEDs (`GPIO25/26/27`) | Receptor HTTP Wi-Fi (`centinela-lcd.local`, ruta `/estado?e=...&f1=...&f2=...`) que muestra el estado de asistencia en tiempo real. Librería requerida: `LiquidCrystal I2C` (Frank de Brabander). |
| [`AlertaLed/`](AlertaLed/AlertaLed.ino) | `AlertaLed.ino` | ESP32-S3 | Receptor serial (`115200` baud, LED en `GPIO2`) para la demo de somnolencia ([`ml/demo/alerta_esp32.py`](../ml/demo/alerta_esp32.py)): recibe `ALERT\n` / `CLEAR\n` y responde `OK ALERT` / `OK CLEAR`. |

Antes de compilar `CentinelaCamWifi` o `CentinelaLcd`, configure `WIFI_SSID` y `WIFI_PASS` al inicio de cada sketch. Para el detalle de arquitectura e integración de red, consulte [`docs/arquitectura_centinela_control.md`](../docs/arquitectura_centinela_control.md).

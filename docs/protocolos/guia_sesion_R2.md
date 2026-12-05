# Guía operativa — sesión supervisada R2

## Antes de empezar
- Voluntario informado, entorno seguro, sin inducir somnolencia (estados actuados).
- Cámara fija a ~60 cm, rostro centrado. Comando base:
  `python ml/datos/capturar_datos_oculares.py --cam 0 --participante P0X --secuencia S0Y`
- La **condición solicitada** (teclas O/P/C/I/J/D/L) es solo procedencia; **nunca** se convierte en etiqueta. El valor por defecto `open` no es una etiqueta real.

## Bloques (~8 min por secuencia)
1. `O` frontal neutro, 60 s (mirada frente).
2. Parpadeo natural 30 s + mirada izq/der/arriba/abajo (tecla `Y` en anotación).
3. `P` parcial sostenido 30 s.
4. `C` cerrado voluntario 30 s.
5. Transiciones lentas abrir↔cerrar ×10 (tecla `S` en cada extremo).
6. `I`/`J` inclinación delante/lados con ojos abiertos y cerrados.
7. `D` distancias (cerca/media/lejos), `L` dos iluminaciones.
8. Gafas si corresponde (registrar en notas, no en la etiqueta).

## Verificación de cobertura (sin exigir etiqueta válida por foto)
Al cerrar (Q), revisar `session_meta.json`: contar fotos por `condition_registered`. Basta que cada bloque tenga ≥5 fotos; las etiquetas las decide después el anotador.

## Anotación
- Teclas 1–8 por ojo; `Y` mirada; `O/P/B/N` oclusión/borroso; `C` notas; `T` rechazo **con motivo**; `R` revisado; `U` segunda revisión/desacuerdo.
- UNKNOWN ≠ CLOSED ≠ corrupto ≠ recorte inútil (tres categorías separadas).
- Re-revisar las 33 rechazadas R1 una por una (clase real si determinable, si no UNKNOWN).

## Registro ejemplo (session_meta, por foto)
```json
{"file": "img_0007_open_204101.jpg", "participante": "P01", "secuencia": "S01",
 "condition_registered": "open", "timestamp": "...", "resolution": {"width": 640, "height": 480}}
```

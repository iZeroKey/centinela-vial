# Protocolo R2 — segunda colección RGB para clasificación ocular

## 1. Estado del dataset R1

- 48 fotos anotadas + 33 rechazadas (1 sujeto, 1 sesión, captura c/2 s).
- 89 recortes P98 utilizables (CLOSED 24 / OPEN 29 / PARTIAL 36); 7 excluidos por mismatch (casi todos `inclined_closed`).
- 5 fotos con blur; 10 recortes blurry; condiciones: open 44, partial 10, closed 14, inclined 28.
- **Ausentes del set de 89**: inclinados cerrados (excluidos por P98), gafas (0), 2.º sujeto (0), transiciones reales abrir↔cerrar, oclusiones.
- **Recuperables sin capturar**: las 33 rechazadas deben **re-revisarse una por una**: si el estado es determinable, se anotan con su clase real; solo si no lo es, UNKNOWN. Nunca conversión automática.
- Tres niveles distintos, sin confundir: (a) **UNKNOWN** = ojo visible pero estado indeterminable; (b) **recorte no utilizable** = la caja (manual o P98) no contiene el ojo; (c) **imagen original inválida** = corrupta, sin rostro o imposible de anotar (se descarta con motivo, no se entrena con ella).

## 2. Protocolo de captura (piloto, no garantía de generalización)

- **Participantes**: 4–6 seudonimizados (P01…), con y sin gafas; 2 sesiones/persona en días distintos. IDs: participante/sesión/secuencia/foto en todo el manifiesto.
- **Por sesión (~10 min)**: frontal, ±30° yaw, ±15° pitch, 3 distancias, 2 iluminaciones; bloques: OPEN 60 s, parpadeo natural, PARTIAL sostenido 30 s, CLOSED 30 s, transiciones lentas abrir↔cerrar ×10, movimientos de cabeza con ojos fijos.
- **Diversidad real, no fotogramas**: los bloques aportan poses/estados distintos; N fotogramas consecutivos de la misma pose cuentan como **una** condición (registrar poses/condiciones por bloque, no solo conteo). Captura en entorno seguro, sin inducir somnolencia real (estados actuados y transiciones voluntarias).
- **Meta piloto**: ~150 fotos útiles/persona (~300 ojos) → ~1 200–1 800 ojos totales. Suficiente para pilotos por-participante; insuficiente para generalización poblacional (declararlo).
- Herramienta: `capturar_datos_oculares.py` (añadir campo `participante` + `sesion`; intervalo 2 s ya evita duplicados).

## 3. Guía de etiquetas (humana, nunca de landmarks)

Criterio principal: **grado observable de apertura palpebral** (no % clínico del iris; los umbrales son operativos del proyecto y se revisarán tras el piloto):
- **OPEN**: párpados claramente separados, ojo inequívocamente abierto.
- **PARTIAL**: apertura intermedia inequívoca (rendija visible sin contacto de párpados).
- **CLOSED**: párpados en contacto, sin apertura visible.
- Referencia visual obligatoria: crear `docs/guia_etiquetas/` con 5 ejemplos por clase recortados de R1.
- Registrar por separado (no mezclados con el estado): `direccion_mirada` (frente/izq/der/arriba/abajo), `oclusion`, `desenfoque`, `inclinacion_cabeza`, calidad de imagen.
- Si el estado no se distingue con confianza → **UNKNOWN** (no es CLOSED ni recuperable como clase).
- Ojos independientes: L y R se etiquetan por separado aunque difieran.

## 4. Anotaciones y manifiesto R2

Por ojo: `foto_id, sesion, secuencia, participante, grupo_temporal, ojo(L/R-imagen), estado, direccion_mirada, caja_manual[x,y,w,h], oclusion, desenfoque, revisado, anotador, revisor2`. Por foto: condición de captura (solo procedencia). Sin datos identificables (nombres→códigos; no publicar rostros).

### 4b. Control de calidad de etiquetas
- Segunda persona independiente re-anota una muestra ≥10 % (estratificada por clase); se mide acuerdo (p. ej. kappa o % coincidencia por clase).
- Desacuerdos: los resuelve un tercer criterio documentado (regla de la guía + ejemplo de referencia más cercano); si persiste, la muestra queda UNKNOWN.
- Sin segunda persona: re-anotación ciega diferida (≥7 días después, orden aleatorio, sin ver la primera etiqueta) + registro de cambios; acuerdo <90 % obliga a revisar la guía antes de seguir.

## 5. Partición: por participante (leave-one-subject-out si n≥4)

- Train/val/test por **persona completa** (todas sus sesiones y ojos juntos). Con 4–6 sujetos: LOSO o 2 sujetos test.
- **Validación cruzada agrupada por participante** = estimación exploratoria (sirve para comparar variantes).
- **Evaluación final** = participantes reservados que **no influyeron en ninguna decisión** (ni arquitectura, ni umbrales, ni selección); se evalúan una sola vez al final.
- Con <4 sujetos: declararlo **exploratorio**, sin claim de generalización.
- Grupos temporales solo como segundo nivel dentro de persona.

## 6. Separar fuentes de error (tres evaluaciones)

- **A. Clasificación pura**: recortes manuales → mide solo el clasificador.
- **B. Pipeline**: recortes P98 → incluye fallos de localización como errores (nunca excluirlos en silencio); reportar tasa de recorte inutilizable por condición. Los casos difíciles excluidos (p. ej. inclinados que P98 no recorta) se contabilizan como fallos del sistema completo, no desaparecen del denominador.
- **C. Diagnóstico**: matriz P98-correcto vs P98-fallido × acierto del clasificador.

## 7. Herramientas: reutilizar / cambiar

- Reutilizar: captura, anotación (añadir `participante/sesion/UNKNOWN`), exportación, `generar_recortes_p98.py`, `entrenar_clasificador_rgb.py` (ya admite 3 clases + folds por grupo → adaptar a folds por persona).
- Cambiar: `anotar_datos_oculares.py` (+campos, guía visual), manifiesto R2 (esquema §4), contact sheets por participante.

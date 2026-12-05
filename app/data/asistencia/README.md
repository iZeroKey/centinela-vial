# Carpeta de datos — Asistencia y vigilancia de aula

## Estructura

```
app/data/asistencia/
├── alumnos.json        # Registro de alumnos (template + datos reales)
├── referencia/         # Fotos tipo DNI (UNA por alumno, foto REAL)
│   └── E001_dni.jpg    # Ejemplo: foto de Erick (poner aquí la real)
└── prueba/             # Fotos de prueba/test (pueden ser generadas por IA)
    ├── E001_test_01.jpg
    └── E001_test_02.jpg
```

## Reglas

1. **Foto de referencia**: debe ser una foto real del alumno (tipo DNI, frente, iluminación uniforme, sin gafas preferiblemente). Una sola por alumno.
2. **Fotos de prueba**: pueden ser fotos reales del mismo alumno en distintas condiciones o imágenes generadas por IA solo para probar que el software no peta. Nunca sirven como referencia de identidad real.
3. **Embedding**: el campo `embedding` en `alumnos.json` se llena automáticamente al pasar la foto de referencia por el modelo de embeddings preentrenado. No editar a mano.
4. **Sin entrenar con caras de alumnos**: este sistema usa embeddings de un modelo preentrenado externo y compara contra la foto de referencia. Nunca se entrena un clasificador con rostros de los estudiantes.
5. **Privacidad**: las carpetas `referencia/` y `prueba/` contienen datos biometricos. No subirlas a repositorio público ni compartirlas sin consentimiento.

## Cómo agregar un alumno nuevo

1. Copiar su foto tipo DNI a `referencia/<ID>_dni.jpg`.
2. Agregar un objeto en `alumnos.json` con su `alumno_id`, `nombre`, `curso`, etc.
3. Procesar la foto de referencia con el modelo de embeddings y guardar el vector en `embedding`.

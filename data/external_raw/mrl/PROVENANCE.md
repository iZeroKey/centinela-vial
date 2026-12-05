# Procedencia — MRL Eye Dataset

- Fuente oficial: https://mrl.cs.vsb.cz/eyedataset.html (VSB-TUO, Multimodal and Multimedia Research Lab).
- Archivos: `mrlEyes_2018_01.zip` (342 MB, 84 898 PNG) + `mrl_pupil.txt` (anotación de pupilas, ~15 000 puntos).
- Fecha de descarga: 2026-10-09. Conservados intactos en `data/external_raw/`.
- Referencia: Fusek et al., "Pupil localization using geodesic distance" (ISVC 2018). Citar en cualquier uso.
- Licencia: la página oficial declara el dataset "publically available" para descarga, **sin texto de licencia explícito**. Tratamiento: uso de investigación no comercial, sin redistribución, con cita. Derechos de redistribución: NO ACLARADOS.
- Contenido: recortes oculares **infrarrojos en escala de grises** (verificado: modo L), 37 sujetos (s0001…), propiedades codificadas en el nombre:
  `s<subject>_<img>_<gender 0/1>_<glasses 0/1>_<state 0=closed/1=open>_<reflections 0/1/2>_<lighting 0/1>_<sensor 01/02/03>.png`.
- Sensores: 01 RealSense 640×480, 02 IDS 1280×1024, 03 Aptina 752×480 (recortes derivados de ~57–90 px).
- Sin etiquetas PARTIAL: solo OPEN/CLOSED. No inventar PARTIAL.

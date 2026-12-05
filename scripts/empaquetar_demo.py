#!/usr/bin/env python3
"""Empaqueta las demos (detector + somnolencia) en un ZIP portable.
Incluye scripts + dependencias como modulos + checkpoints + LEEME.
Uso: .venv\\Scripts\\python.exe scripts/empaquetar_demo.py
Sale: dist/centinela_demo.zip
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "dist", "centinela_demo.zip")

ARCHIVOS = [
    "ml/demo/probar_detector_webcam.py",
    "ml/demo/probar_somnolencia_webcam.py",
    "ml/entrenamiento/entrenar_detector_facial_wider.py",
    "ml/entrenamiento/entrenar_puntos_faciales_wflw.py",
    "models/detector_facial.pth",
    "models/ocular_v2/puntos_wing_seg1/best.pth",
    "models/ocular_v2/clasif_binario_s01/best.pth",
]

LEEME = """CENTINELA VIAL - DEMO
1. Requisito: Windows, Python 3.12 y webcam.
2. Instalar: pip install torch opencv-python numpy
3. Ejecutar: python ml/demo/probar_detector_webcam.py --cam 0
4. Ejecutar: python ml/demo/probar_somnolencia_webcam.py --cam 0
"""


def main():
    faltan = [f for f in ARCHIVOS if not os.path.isfile(os.path.join(ROOT, f))]
    if faltan:
        sys.exit("[ERROR] faltan: %s" % faltan)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    total = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in ARCHIVOS:
            p = os.path.join(ROOT, f)
            z.write(p, f)
            total += os.path.getsize(p)
            print("  +%s (%.1f MB)" % (f, os.path.getsize(p) / 1e6))
        z.writestr("LEEME_DEMO.txt", LEEME)
    print("OK %s (%.1f MB total)" % (OUT, os.path.getsize(OUT) / 1e6))


if __name__ == "__main__":
    main()

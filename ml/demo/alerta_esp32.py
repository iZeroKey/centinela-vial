#!/usr/bin/env python3
"""Enlace PC -> ESP32-S3 por serial para la alerta de somnolencia.
Protocolo: 'ALERT\\n' / 'CLEAR\\n' a 115200. Sin hardware responde en seco.
Uso:
  listar puertos:  .venv\\Scripts\\python.exe ml/demo/alerta_esp32.py --listar
  probar (3 parpadeos): .venv\\Scripts\\python.exe ml/demo/alerta_esp32.py --puerto COM5 --probar
"""
import argparse, sys, time


def listar():
    from serial.tools import list_ports
    pts = list(list_ports.comports())
    if not pts:
        print("sin puertos serie (conecta el ESP32 por USB)");
    for p in pts:
        print(p.device, "-", (p.description or "")[:60])
    return pts


class AlertaESP32:
    def __init__(self, puerto=None, baud=115200):
        self.ser = None
        if puerto:
            import serial
            self.ser = serial.Serial(puerto, baud, timeout=1)
            time.sleep(2.0)  # el ESP32-S3 se reinicia al abrir el puerto
            self.ser.reset_input_buffer()

    def enviar(self, cmd):
        if self.ser is None:
            return "seco:" + cmd
        self.ser.write((cmd + "\n").encode())
        try:
            return self.ser.readline().decode(errors="replace").strip()
        except Exception:
            return ""

    def alertar(self):
        return self.enviar("ALERT")

    def limpiar(self):
        return self.enviar("CLEAR")

    def avisar(self, cmd):
        """Sin bloqueo: escribe sin esperar respuesta (para el loop de video)."""
        if self.ser is None:
            return
        try:
            self.ser.write((cmd + "\n").encode())
        except Exception:
            pass

    def cerrar(self):
        if self.ser is not None:
            try:
                self.enviar("CLEAR"); self.ser.close()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--puerto", default=None)
    ap.add_argument("--probar", action="store_true")
    a = ap.parse_args()
    if a.listar or (not a.puerto and not a.probar):
        listar(); return 0
    al = AlertaESP32(a.puerto)
    if a.probar:
        for i in range(3):
            print("ALERT ->", al.alertar()); time.sleep(0.5)
            print("CLEAR ->", al.limpiar()); time.sleep(0.5)
    al.cerrar()
    print("OK"); return 0


if __name__ == "__main__":
    sys.exit(main())

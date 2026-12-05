#!/usr/bin/env python3
"""Tablero de progreso para terminal (reutilizable, sin dependencias).

Sin codigos de movimiento de cursor (no todos los terminales los procesan):
- durante la epoca: UNA linea viva con \\r (universal).
- al cerrar cada epoca: bloque enmarcado estatico con los numeros finales.
Sin tty es no-op silencioso. Solo ASCII (consola Windows cp1252).

Uso:
    from tablero import Tablero
    tab = Tablero("Detector facial seg-2", total_epocas=21, batches=450)
    for ep in ...:
        tab.epoca(ep, total)
        for b in ...:
            tab.update(b, loss, {...})
        tab.resumen_epoca(ep, total, train, val, best, lr, espera, paciencia, dur_s)
    tab.cerrar()
"""
import os
import sys
import time

try:
    if os.name == "nt":
        os.system("")
except Exception:
    pass


class Tablero:
    _SPIN = ["|", "/", "-", "\\"]

    def __init__(self, titulo, total_epocas=0, batches=0, ancho=70,
                 intervalo=0.1, force=False):
        self.titulo = str(titulo)[: max(ancho - 4, 10)]
        self.total_epocas = total_epocas
        self.batches = batches
        self.ancho = max(ancho, 48)
        self.intervalo = intervalo
        self.activo = bool(force) or sys.stdout.isatty()
        self._color = self.activo and not os.environ.get("NO_COLOR", "")
        self._abierto = False
        self._ultimo = 0.0
        self._t0 = time.time()
        self._giro = 0

    def _c(self, codigo, texto):
        if not self._color:
            return texto
        return "\x1b[%sm%s\x1b[0m" % (codigo, texto)

    def _barra(self, frac, w=None):
        if w is None:
            w = max(10, self.ancho - 40)
        frac = max(0.0, min(1.0, frac))
        n = int(round(frac * w))
        pct = int(round(frac * 100))
        return "[%s%s] %3d%%" % ("#" * n, "-" * (w - n), pct)

    @staticmethod
    def _eta(elapsed, hecho, total):
        if hecho <= 0:
            return "--"
        rest = elapsed / hecho * max(total - hecho, 0)
        if rest > 5400:
            return "+90m"
        return "%dm%02ds" % (int(rest // 60), int(rest % 60))

    def epoca(self, ep, ep_total):
        self._ep, self._ep_total = ep, ep_total
        self._t0 = time.time()
        self._ultimo = 0.0
        if not self.activo:
            return
        a = self.ancho
        tit = self._c("1;36", self.titulo)
        vis = tit
        import re as _re
        vis = _re.sub(r"\x1b\[[0-9;]*m", "", tit)
        sys.stdout.write("+ " + tit + " " + "-" * max(0, a - 4 - len(vis)) + "+\n")
        txt = "ep %d/%d en curso - %d batches" % (ep, ep_total, self.batches or 0)
        sys.stdout.write("| " + txt + " " * max(0, a - 3 - len(txt)) + "|\n")
        sys.stdout.write("+" + "-" * (a - 2) + "+\n")
        sys.stdout.flush()

    def update(self, batch, loss=None, extra=None):
        if not self.activo:
            return False
        now = time.time()
        if now - self._ultimo < self.intervalo and batch < getattr(self, "batches", 1):
            return False
        self._ultimo = now
        el = now - self._t0
        spin = self._SPIN[self._giro % len(self._SPIN)]
        self._giro += 1
        b = self._barra(batch / max(self.batches or 1, 1))
        sys.stdout.write("\r%s [%s] ep=%d/%d batch=%d/%d loss~%.4f ETA=%s" % (
            spin, time.strftime("%H:%M:%S"),
            getattr(self, "_ep", 0), getattr(self, "_ep_total", self.total_epocas),
            batch, self.batches or 1,
            loss if loss is not None else 0.0,
            self._eta(el, batch, self.batches or 1)))
        sys.stdout.flush()
        self._abierto = True
        return True

    def resumen_epoca(self, ep, ep_total, train, val, best, lr, espera,
                      paciencia, dur_s):
        if not self.activo:
            return
        a = self.ancho
        fila = lambda t: "| " + t + " " * max(0, a - 3 - len(t)) + "|"
        import re as _re
        tit = self._c("1;36", self.titulo)
        vis = _re.sub(r"\x1b\[[0-9;]*m", "", tit)
        sys.stdout.write("\n")
        sys.stdout.write("+ " + tit + " " + "-" * max(0, a - 4 - len(vis)) + "+\n")
        sys.stdout.write(fila("ep %d/%d   train %.4f   val %.4f   best %s" % (
            ep, ep_total, train, val,
            ("%.4f" % best) if best != float("inf") else "--")) + "\n")
        sys.stdout.write(fila("batches %d   duracion %s   lr %s   paciencia %d/%d" % (
            self.batches or 0,
            "%dm%02ds" % (int(dur_s // 60), int(dur_s % 60)),
            lr, espera, paciencia)) + "\n")
        sys.stdout.write("+" + "-" * (a - 2) + "+\n")
        sys.stdout.flush()
        self._abierto = False

    def cerrar(self):
        if self.activo and self._abierto:
            sys.stdout.write("\n")
            sys.stdout.flush()
        self._abierto = False
        self.activo = False

#!/usr/bin/env python3
"""Monitor TUI del entrenamiento (Textual). No toca el entrenador.

Observa training.log + historial.jsonl de un exp-dir y muestra progreso,
sparkline de val/train y cola del log. Sirve con entrenamientos ya en curso.
Uso: .venv\\Scripts\\python.exe ml/comun/monitor.py [--exp-dir DIR]
Teclas: q = salir.
"""
import argparse
import json
import os
import re
import sys

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Footer, Header, ProgressBar, RichLog, Sparkline, Static

RE_LATIDO = re.compile(r"LATIDO epoca (\d+)/(\d+) batch=(\d+)/(\d+) loss~([0-9.]+)")
RE_INICIO = re.compile(r"INICIO epoca (\d+)/(\d+) segment=(\S+)")


def parse_latido(line):
    m = RE_LATIDO.search(line)
    if not m:
        return None
    ep, ep_total, batch, batches, loss = m.groups()
    return {"ep": int(ep), "ep_total": int(ep_total), "batch": int(batch),
            "batches": int(batches), "loss": float(loss)}


def parse_inicio(line):
    m = RE_INICIO.search(line)
    if not m:
        return None
    ep, ep_total, seg = m.groups()
    return {"ep": int(ep), "ep_total": int(ep_total), "segment": seg}


def read_history(path):
    """Devuelve (epocas, trains, vals, mejor_val, ultima_fila). Tolera archivo ausente."""
    eps, trs, vas, ultima = [], [], [], {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                eps.append(r.get("epoch_seg"))
                trs.append(r.get("train_loss"))
                vas.append(r.get("val_loss"))
                ultima = r
    except FileNotFoundError:
        pass
    trs = [v for v in trs if isinstance(v, (int, float))]
    vas = [v for v in vas if isinstance(v, (int, float))]
    mejor = min(vas) if vas else None
    return eps, trs, vas, mejor, ultima


class Monitor(App):
    CSS = """
    #info { height: 5; }
    #chispas { height: 7; }
    #bitacora { height: 1fr; }
    """

    BINDINGS = [("q", "salir", "Salir")]

    def __init__(self, exp_dir, intervalo=1.0):
        super().__init__()
        self.exp_dir = exp_dir
        self.intervalo = intervalo
        self.log_path = os.path.join(exp_dir, "training.log")
        self.hist_path = os.path.join(exp_dir, "historial.jsonl")
        self._log_off = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(id="info"):
            yield Static("sin datos (esperando training.log...)", id="estado")
            yield ProgressBar(total=100, show_eta=False, id="barra")
        with Horizontal(id="chispas"):
            with Vertical():
                yield Static("val_loss")
                yield Sparkline([], id="sp_val")
            with Vertical():
                yield Static("train_loss")
                yield Sparkline([], id="sp_train")
        yield RichLog(id="bitacora", highlight=True, markup=True, max_lines=300)
        yield Footer()

    def on_mount(self):
        self.set_interval(self.intervalo, self.actualizar)

    def action_salir(self):
        self.exit()

    def actualizar(self):
        try:
            size = os.path.getsize(self.log_path)
        except OSError:
            return
        nuevas = []
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                if size < self._log_off:
                    self._log_off = 0
                f.seek(self._log_off)
                nuevas = f.read().splitlines()
                self._log_off = f.tell()
        except OSError:
            return
        bit = self.query_one("#bitacora", RichLog)
        barra = self.query_one("#barra", ProgressBar)
        estado = self.query_one("#estado", Static)
        ultimo = {}
        for ln in nuevas:
            bit.write(ln[-400:])
            ini = parse_inicio(ln)
            if ini:
                ultimo = ini
                barra.update(total=1, progress=0)
                continue
            lat = parse_latido(ln)
            if lat:
                ultimo = lat
                barra.update(total=lat["batches"], progress=lat["batch"])
        _, trs, vas, mejor, ult = read_history(self.hist_path)
        try:
            self.query_one("#sp_val", Sparkline).data = vas
            self.query_one("#sp_train", Sparkline).data = trs
        except Exception:
            pass
        if ultimo:
            if "batch" in ultimo:
                txt = ("ep %d/%d  batch %d/%d  loss %.4f" % (
                    ultimo["ep"], ultimo["ep_total"], ultimo["batch"],
                    ultimo["batches"], ultimo["loss"]))
            else:
                txt = "ep %d/%d (iniciando)" % (ultimo["ep"], ultimo["ep_total"])
            if mejor is not None:
                txt += "  best_val %.4f" % mejor
            if ult.get("lr") is not None:
                txt += "  lr %g" % ult["lr"]
            estado.update(txt)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp-dir", default=os.path.join("models", "ocular_v2", "detector_seg2"))
    ap.add_argument("--intervalo", type=float, default=1.0)
    a = ap.parse_args(argv)
    if not os.path.isdir(a.exp_dir):
        print("No existe: %s" % a.exp_dir)
        return 2
    Monitor(a.exp_dir, a.intervalo).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())

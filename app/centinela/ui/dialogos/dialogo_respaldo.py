#!/usr/bin/env python3
"""
Centinela Control — Diálogos Fluent para exportar e importar respaldos y grupos.
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout, QWidget, QFrame
from qfluentwidgets import (
    CheckBox,
    ComboBox,
    PushButton,
    MessageBoxBase,
    SubtitleLabel,
    StrongBodyLabel,
    CaptionLabel,
    CardWidget,
    ScrollArea,
)

from centinela.core import config as config_app
from centinela.core import gestor_alumnos as gestor
from centinela.ui.dialogos.dialogos_fluent import aviso, pregunta


class DialogoExportar(MessageBoxBase):
    """Permite elegir exportar un respaldo completo o grupos específicos."""

    def __init__(self, cfg, parent=None, cursos_preseleccionados=None,
                 modo_curso_unico=False):
        super().__init__(parent=parent)
        self._cfg = cfg or {}
        self._modo_curso_unico = bool(modo_curso_unico)
        self._cursos_pre = (
            {str(c).strip() for c in cursos_preseleccionados}
            if cursos_preseleccionados is not None else None
        )
        self._checks_cursos = []

        self.widget.setMinimumWidth(560)
        self.titleLabel = SubtitleLabel(
            "Exportar curso" if self._modo_curso_unico else "Exportar datos y respaldo"
        )
        self.viewLayout.setSpacing(12)
        self.viewLayout.addWidget(self.titleLabel)

        desc_txt = (
            "Exporta este curso con sus horarios, alumnos inscritos, fotos de referencia y su historial."
            if self._modo_curso_unico
            else "Genera un archivo .centinela con toda la configuración o con grupos específicos."
        )
        lbl_desc = CaptionLabel(desc_txt)
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("color: rgba(148, 163, 184, 0.95);")
        self.viewLayout.addWidget(lbl_desc)

        if not self._modo_curso_unico:
            h_pre = QHBoxLayout()
            h_pre.setSpacing(8)
            self.btn_preset_todo = PushButton("Todo (respaldo completo)")
            self.btn_preset_cfg = PushButton("Solo configuración")
            self.btn_preset_todo.clicked.connect(self._aplicar_preset_todo)
            self.btn_preset_cfg.clicked.connect(self._aplicar_preset_solo_config)
            h_pre.addWidget(self.btn_preset_todo)
            h_pre.addWidget(self.btn_preset_cfg)
            h_pre.addStretch(1)
            self.viewLayout.addLayout(h_pre)

        self.chk_config = CheckBox(
            "Configuración general y cámaras (parámetros, servidor web, LCD)"
        )
        self.chk_config.setChecked(not self._modo_curso_unico and self._cursos_pre is None)
        self.viewLayout.addWidget(self.chk_config)

        self.chk_cursos = CheckBox("Cursos, secciones y horarios")
        self.chk_cursos.setChecked(True)
        self.viewLayout.addWidget(self.chk_cursos)

        # Subpanel de selección por cursos
        self.panel_cursos = QFrame()
        self.panel_cursos.setObjectName("panelCursosExportar")
        self.panel_cursos.setStyleSheet(
            "QFrame#panelCursosExportar {"
            " background: rgba(255, 255, 255, 0.025);"
            " border: 1px solid rgba(255, 255, 255, 0.08);"
            " border-radius: 8px;"
            "}"
        )
        vc = QVBoxLayout(self.panel_cursos)
        vc.setContentsMargins(12, 10, 12, 10)
        vc.setSpacing(6)

        h_cursos_top = QHBoxLayout()
        h_cursos_top.addWidget(CaptionLabel("Cursos incluidos:"))
        h_cursos_top.addStretch(1)
        self.btn_toggle_cursos = PushButton("Todos / Ninguno")
        self.btn_toggle_cursos.clicked.connect(self._alternar_cursos)
        h_cursos_top.addWidget(self.btn_toggle_cursos)
        vc.addLayout(h_cursos_top)

        cursos = config_app.lista_cursos(self._cfg)
        try:
            conteo_curso, _ = gestor.contar_por_curso_seccion()
        except Exception:
            conteo_curso = {}

        if cursos:
            scroll_c = ScrollArea()
            scroll_c.setWidgetResizable(True)
            scroll_c.setFrameShape(QFrame.Shape.NoFrame)
            scroll_c.setMaximumHeight(130)
            scroll_c.setStyleSheet("QScrollArea { border: none; background: transparent; }")
            cont_c = QWidget()
            cont_c.setStyleSheet("background: transparent;")
            vlc = QVBoxLayout(cont_c)
            vlc.setContentsMargins(2, 2, 2, 2)
            vlc.setSpacing(4)
            for c in cursos:
                nombre = c["nombre"]
                n_alu = conteo_curso.get(nombre, 0)
                chk = CheckBox(f"{nombre} ({n_alu} alumno{'s' if n_alu != 1 else ''})")
                marcado = True if self._cursos_pre is None else (nombre in self._cursos_pre)
                chk.setChecked(marcado)
                chk.stateChanged.connect(self._actualizar_resumen)
                vlc.addWidget(chk)
                self._checks_cursos.append((nombre, chk))
            vlc.addStretch(1)
            scroll_c.setWidget(cont_c)
            scroll_c.enableTransparentBackground()
            vc.addWidget(scroll_c)
        else:
            lbl_sin = CaptionLabel("No hay cursos configurados actualmente.")
            lbl_sin.setStyleSheet("color: rgba(148, 163, 184, 0.85);")
            vc.addWidget(lbl_sin)

        self.chk_alumnos_curso = CheckBox(
            "Incluir alumnos inscritos en los cursos seleccionados (con sus fotos)"
        )
        self.chk_alumnos_curso.setChecked(True)
        vc.addWidget(self.chk_alumnos_curso)
        self.viewLayout.addWidget(self.panel_cursos)

        self.chk_todos_alumnos = CheckBox(
            "Todos los alumnos registrados (con fotos de referencia y embeddings)"
        )
        self.chk_todos_alumnos.setChecked(not self._modo_curso_unico and self._cursos_pre is None)
        self.viewLayout.addWidget(self.chk_todos_alumnos)

        h_inac = QHBoxLayout()
        h_inac.setContentsMargins(24, 0, 0, 0)
        self.chk_inactivos = CheckBox("Incluir alumnos dados de baja (inactivos)")
        self.chk_inactivos.setChecked(False)
        h_inac.addWidget(self.chk_inactivos)
        h_inac.addStretch(1)
        self.viewLayout.addLayout(h_inac)

        self.chk_asistencia = CheckBox(
            "Historial de asistencias (registros de entrada/salida y ajustes manuales)"
        )
        self.chk_asistencia.setChecked(True)
        self.viewLayout.addWidget(self.chk_asistencia)

        self.lbl_resumen = CaptionLabel("")
        self.lbl_resumen.setWordWrap(True)
        self.lbl_resumen.setStyleSheet("color: rgba(94, 234, 212, 0.92);")
        self.viewLayout.addWidget(self.lbl_resumen)

        for w in (
            self.chk_config,
            self.chk_cursos,
            self.chk_alumnos_curso,
            self.chk_todos_alumnos,
            self.chk_inactivos,
            self.chk_asistencia,
        ):
            w.stateChanged.connect(self._actualizar_estado_controles)

        self.yesButton.setText("Exportar…")
        self.cancelButton.setText("Cancelar")
        self._actualizar_estado_controles()

    def _aplicar_preset_todo(self):
        self.chk_config.setChecked(True)
        self.chk_cursos.setChecked(True)
        for _nom, chk in self._checks_cursos:
            chk.setChecked(True)
        self.chk_alumnos_curso.setChecked(True)
        self.chk_todos_alumnos.setChecked(True)
        self.chk_asistencia.setChecked(True)

    def _aplicar_preset_solo_config(self):
        self.chk_config.setChecked(True)
        self.chk_cursos.setChecked(False)
        self.chk_todos_alumnos.setChecked(False)
        self.chk_asistencia.setChecked(False)

    def _alternar_cursos(self):
        if not self._checks_cursos:
            return
        alguno_sin = any(not chk.isChecked() for _nom, chk in self._checks_cursos)
        for _nom, chk in self._checks_cursos:
            chk.setChecked(alguno_sin)

    def _cursos_elegidos(self):
        return [nom for nom, chk in self._checks_cursos if chk.isChecked()]

    def _actualizar_estado_controles(self):
        cursos_act = self.chk_cursos.isChecked()
        self.panel_cursos.setVisible(cursos_act)
        self.chk_alumnos_curso.setEnabled(cursos_act and not self.chk_todos_alumnos.isChecked())
        self.chk_inactivos.setEnabled(self.chk_todos_alumnos.isChecked())
        self._actualizar_resumen()

    def _actualizar_resumen(self):
        partes = []
        if self.chk_config.isChecked():
            n_cam = len(self._cfg.get("camaras", []) or [])
            partes.append(f"Configuración ({n_cam} cámara{'s' if n_cam != 1 else ''})")
        if self.chk_cursos.isChecked():
            elegidos = self._cursos_elegidos()
            if self._checks_cursos:
                partes.append(f"{len(elegidos)} curso{'s' if len(elegidos) != 1 else ''} y horarios")
            else:
                partes.append("Cursos/horarios (0)")
        if self.chk_todos_alumnos.isChecked():
            partes.append("Todos los alumnos + fotos")
        elif self.chk_cursos.isChecked() and self.chk_alumnos_curso.isChecked():
            partes.append("Alumnos de los cursos elegidos + fotos")
        if self.chk_asistencia.isChecked():
            partes.append("Historial de asistencias")

        if partes:
            self.lbl_resumen.setText("Se incluirá: " + " · ".join(partes) + ".")
        else:
            self.lbl_resumen.setText("Selecciona al menos una sección para exportar.")

    def validate(self):
        cfg_on = self.chk_config.isChecked()
        cur_on = self.chk_cursos.isChecked()
        alu_all = self.chk_todos_alumnos.isChecked()
        asist_on = self.chk_asistencia.isChecked()
        if not any((cfg_on, cur_on, alu_all, asist_on)):
            aviso(self, "Nada seleccionado",
                  "Marca al menos una sección para generar el archivo de exportación.")
            return False
        if cur_on and self._checks_cursos and not self._cursos_elegidos():
            aviso(self, "Sin cursos marcados",
                  "Marca al menos un curso para exportar o desmarca «Cursos, secciones y horarios».")
            return False
        return True

    def opciones(self):
        incluir_cursos = self.chk_cursos.isChecked()
        elegidos = self._cursos_elegidos()
        todos_cursos_marcados = (
            bool(self._checks_cursos) and len(elegidos) == len(self._checks_cursos)
        )
        cursos_sel = None
        if incluir_cursos and self._checks_cursos and not todos_cursos_marcados:
            cursos_sel = elegidos

        incluir_todos_alu = self.chk_todos_alumnos.isChecked()
        incluir_alu_curso = incluir_cursos and self.chk_alumnos_curso.isChecked()
        incluir_alumnos = incluir_todos_alu or incluir_alu_curso
        solo_de_cursos = (not incluir_todos_alu) and incluir_alu_curso and (cursos_sel is not None)

        return {
            "incluir_config": self.chk_config.isChecked(),
            "incluir_cursos": incluir_cursos,
            "cursos_seleccionados": cursos_sel,
            "incluir_alumnos": incluir_alumnos,
            "solo_alumnos_de_cursos": solo_de_cursos,
            "incluir_inactivos": bool(incluir_todos_alu and self.chk_inactivos.isChecked()),
            "incluir_asistencia": self.chk_asistencia.isChecked(),
        }


class DialogoImportar(MessageBoxBase):
    """Vista previa de un paquete `.centinela` y selección de modo de importación."""

    def __init__(self, info, parent=None):
        super().__init__(parent=parent)
        self._info = info or {}
        self._secciones = self._info.get("secciones", {})
        res = self._info.get("resumen", {})

        self.widget.setMinimumWidth(560)
        self.titleLabel = SubtitleLabel("Importar datos desde paquete")
        self.viewLayout.setSpacing(12)
        self.viewLayout.addWidget(self.titleLabel)

        # Tarjeta de resumen del archivo
        tarjeta = CardWidget()
        vt = QVBoxLayout(tarjeta)
        vt.setContentsMargins(14, 10, 14, 10)
        vt.setSpacing(4)
        import os
        nombre_arch = os.path.basename(self._info.get("archivo", ""))
        creado = self._info.get("creado_en", "").replace("T", " ") or "—"
        vt.addWidget(StrongBodyLabel(nombre_arch))
        vt.addWidget(CaptionLabel(f"Generado: {creado}"))
        self.viewLayout.addWidget(tarjeta)

        self.viewLayout.addWidget(StrongBodyLabel("Secciones disponibles para importar"))

        n_cam = res.get("camaras", 0)
        self.chk_config = CheckBox(
            f"Configuración general y cámaras ({n_cam} cámara{'s' if n_cam != 1 else ''})"
        )
        self.chk_config.setEnabled(bool(self._secciones.get("config")))
        self.chk_config.setChecked(bool(self._secciones.get("config")))
        self.viewLayout.addWidget(self.chk_config)

        cursos = res.get("cursos", []) or []
        n_hor = res.get("horarios", 0)
        detalle_cur = ", ".join(cursos[:4]) + ("…" if len(cursos) > 4 else "")
        txt_cur = f"Cursos y horarios ({len(cursos)} curso{'s' if len(cursos) != 1 else ''}, {n_hor} horarios)"
        if detalle_cur:
            txt_cur += f": {detalle_cur}"
        self.chk_cursos = CheckBox(txt_cur)
        self.chk_cursos.setEnabled(bool(self._secciones.get("cursos")))
        self.chk_cursos.setChecked(bool(self._secciones.get("cursos")))
        self.viewLayout.addWidget(self.chk_cursos)

        n_alu = res.get("alumnos", 0)
        n_img = res.get("imagenes", 0)
        self.chk_alumnos = CheckBox(
            f"Alumnos e imágenes ({n_alu} alumno{'s' if n_alu != 1 else ''}, {n_img} foto{'s' if n_img != 1 else ''})"
        )
        self.chk_alumnos.setEnabled(bool(self._secciones.get("alumnos")))
        self.chk_alumnos.setChecked(bool(self._secciones.get("alumnos")))
        self.viewLayout.addWidget(self.chk_alumnos)

        n_as = res.get("asistencias", 0)
        n_man = res.get("manuales", 0)
        self.chk_asistencia = CheckBox(
            f"Historial de asistencias ({n_as} marcas, {n_man} ajustes manuales)"
        )
        self.chk_asistencia.setEnabled(bool(self._secciones.get("asistencia")))
        self.chk_asistencia.setChecked(bool(self._secciones.get("asistencia")))
        self.viewLayout.addWidget(self.chk_asistencia)

        h_modo = QHBoxLayout()
        h_modo.setSpacing(10)
        lbl_m = StrongBodyLabel("Modo:")
        lbl_m.setFixedWidth(70)
        self.combo_modo = ComboBox()
        self.combo_modo.addItems([
            "Combinar con los datos actuales (recomendado)",
            "Reemplazar las secciones seleccionadas",
        ])
        self.combo_modo.currentIndexChanged.connect(self._on_modo_cambiado)
        h_modo.addWidget(lbl_m)
        h_modo.addWidget(self.combo_modo, 1)
        self.viewLayout.addLayout(h_modo)

        self.lbl_aviso_reemplazo = CaptionLabel(
            "Advertencia: el modo «Reemplazar» sobrescribe por completo las secciones "
            "marcadas que existan actualmente en el equipo."
        )
        self.lbl_aviso_reemplazo.setWordWrap(True)
        self.lbl_aviso_reemplazo.setStyleSheet("color: #fbbf24;")
        self.lbl_aviso_reemplazo.hide()
        self.viewLayout.addWidget(self.lbl_aviso_reemplazo)

        self.yesButton.setText("Importar")
        self.cancelButton.setText("Cancelar")

    def _on_modo_cambiado(self):
        self.lbl_aviso_reemplazo.setVisible(self.combo_modo.currentIndex() == 1)

    def _modo(self):
        return "reemplazar" if self.combo_modo.currentIndex() == 1 else "combinar"

    def validate(self):
        if not any((
            self.chk_config.isEnabled() and self.chk_config.isChecked(),
            self.chk_cursos.isEnabled() and self.chk_cursos.isChecked(),
            self.chk_alumnos.isEnabled() and self.chk_alumnos.isChecked(),
            self.chk_asistencia.isEnabled() and self.chk_asistencia.isChecked(),
        )):
            aviso(self, "Nada seleccionado",
                  "Selecciona al menos una sección disponible para importar.")
            return False
        if self._modo() == "reemplazar":
            if not pregunta(
                self,
                "Confirmar reemplazo",
                "Se sobrescribirán las secciones seleccionadas con el contenido del paquete.\n"
                "¿Deseas continuar?",
                yes="Reemplazar",
            ):
                return False
        return True

    def opciones(self):
        return {
            "modo": self._modo(),
            "importar_config": self.chk_config.isEnabled() and self.chk_config.isChecked(),
            "importar_cursos": self.chk_cursos.isEnabled() and self.chk_cursos.isChecked(),
            "importar_alumnos": self.chk_alumnos.isEnabled() and self.chk_alumnos.isChecked(),
            "importar_asistencia": self.chk_asistencia.isEnabled() and self.chk_asistencia.isChecked(),
        }

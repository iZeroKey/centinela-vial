"""Pruebas unitarias y de UI para exportar e importar respaldos (.centinela)."""

import os
import sys
import tempfile
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_DIR_APP = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app"))
if _DIR_APP not in sys.path:
    sys.path.insert(0, _DIR_APP)

from PyQt6.QtWidgets import QApplication, QWidget

from centinela.core import config as config_app
from centinela.core import db as db_centinela
from centinela.core import gestor_alumnos as gestor
from centinela.core import respaldo

_APP = QApplication.instance() or QApplication([])


def _con_workspace_temporal(fn):
    """Ejecuta `fn(raiz_tmp)` aislando rutas de config, alumnos y SQLite."""
    orig = (
        config_app.DATA_DIR,
        config_app.CONFIG_PATH,
        db_centinela._DB_DIR,
        db_centinela.DB_PATH,
        db_centinela._db_inicializada,
        gestor.BASE_DATOS,
        gestor.JSON_PATH,
        gestor.REF_DIR,
        gestor._cache_json,
        gestor._cache_firma,
    )
    try:
        with tempfile.TemporaryDirectory() as tmp:
            d_cent = os.path.join(tmp, "centinela")
            d_asist = os.path.join(tmp, "asistencia")
            os.makedirs(d_cent, exist_ok=True)
            os.makedirs(os.path.join(d_asist, "referencia"), exist_ok=True)

            config_app.DATA_DIR = d_cent
            config_app.CONFIG_PATH = os.path.join(d_cent, "config.json")
            db_centinela._DB_DIR = d_cent
            db_centinela.DB_PATH = os.path.join(d_cent, "centinela.sqlite")
            db_centinela._db_inicializada = False
            gestor.BASE_DATOS = d_asist
            gestor.JSON_PATH = os.path.join(d_asist, "alumnos.json")
            gestor.REF_DIR = os.path.join(d_asist, "referencia")
            gestor._cache_json = None
            gestor._cache_firma = None

            return fn(tmp)
    finally:
        (
            config_app.DATA_DIR,
            config_app.CONFIG_PATH,
            db_centinela._DB_DIR,
            db_centinela.DB_PATH,
            db_centinela._db_inicializada,
            gestor.BASE_DATOS,
            gestor.JSON_PATH,
            gestor.REF_DIR,
            gestor._cache_json,
            gestor._cache_firma,
        ) = orig


def _poblar_datos_demo():
    cfg = config_app.cargar()
    cfg["host_lcd"] = "192.168.1.99"
    cfg["camaras"] = [{
        "id": "cam_1",
        "nombre": "Lab ESP32",
        "tipo": "esp32",
        "esp32_host": "192.168.1.50",
        "esp32_res": "VGA",
        "esp32_fps": 25,
        "esp32_calidad": 16,
        "fuente": "http://192.168.1.50:81/stream?res=VGA&fps=25&calidad=16",
        "curso": "IoT",
        "activa": True,
        "intervalo_proceso": 0.1,
    }]
    cfg["cursos"] = [
        {"nombre": "IoT", "secciones": ["A", "B"], "clases": 12, "tolerancia_tardanza_min": 5},
        {"nombre": "Vision", "secciones": ["V1"], "clases": 8, "tolerancia_tardanza_min": 10},
    ]
    cfg["horarios"] = [
        {"id": "h1", "nombre": "Mañana", "curso": "IoT", "seccion": "A", "dias": [0, 2], "inicio": "08:00", "fin": "10:00"},
        {"id": "h2", "nombre": "Tarde", "curso": "Vision", "seccion": "V1", "dias": [1], "inicio": "14:00", "fin": "16:00"},
    ]
    config_app.guardar(cfg)

    foto_1 = os.path.join(gestor.REF_DIR, "E001.jpg")
    foto_2 = os.path.join(gestor.REF_DIR, "E002.png")
    with open(foto_1, "wb") as f:
        f.write(b"\xff\xd8\xff\xe0FOTO_ANA_JPG")
    with open(foto_2, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\nFOTO_LUIS_PNG")

    alumnos = [
        {
            "alumno_id": "E001",
            "nombre": "Ana",
            "apellidos": "Perez",
            "dni": "12345678",
            "inscripciones": [{"curso": "IoT", "seccion": "A"}],
            "foto_referencia": "referencia/E001.jpg",
            "embedding": [0.1] * 16,
            "estado": "activo",
        },
        {
            "alumno_id": "E002",
            "nombre": "Luis",
            "apellidos": "Gomez",
            "dni": "87654321",
            "inscripciones": [{"curso": "Vision", "seccion": "V1"}],
            "foto_referencia": "referencia/E002.png",
            "embedding": [0.2] * 16,
            "estado": "activo",
        },
    ]
    with gestor._lock_json:
        gestor._escribir_json({"alumnos": alumnos})
    db_centinela.sincronizar_alumnos(gestor.JSON_PATH, alumnos=alumnos)

    con = db_centinela._conectar()
    try:
        cur = con.cursor()
        cur.execute(
            "INSERT INTO asistencia (alumno_id, entrada, salida, confianza, camara) "
            "VALUES ('E001', '2026-11-20T08:02:00', NULL, 0.91, 'cam_1')"
        )
        cur.execute(
            "INSERT INTO asistencia (alumno_id, entrada, salida, confianza, camara) "
            "VALUES ('E002', '2026-11-20T14:03:00', NULL, 0.88, 'cam_1')"
        )
        cur.execute(
            "INSERT INTO permanencia (alumno_id, fecha, entrada, salida, minutos) "
            "VALUES ('E001', '2026-11-20', '2026-11-20T08:02:00', NULL, 0)"
        )
        cur.execute(
            "INSERT INTO asistencia_manual (alumno_id, curso, seccion, fecha, estado, hora) "
            "VALUES ('E001', 'IoT', 'A', '2026-11-21', 'justificado', '08:00')"
        )
        con.commit()
    finally:
        con.close()


def test_exportar_e_importar_completo_y_por_curso():
    with tempfile.TemporaryDirectory() as dir_paquetes:
        paq_full = os.path.join(dir_paquetes, "respaldo_total")
        paq_iot = os.path.join(dir_paquetes, "curso_iot.centinela")

        def _exportar(_tmp):
            _poblar_datos_demo()
            res_full = respaldo.exportar_paquete(paq_full)
            assert res_full["archivo"].endswith(".centinela")
            assert res_full["alumnos"] == 2
            assert res_full["imagenes"] == 2
            assert res_full["asistencias"] == 2

            res_iot = respaldo.exportar_paquete(
                paq_iot,
                incluir_config=False,
                incluir_cursos=True,
                cursos_seleccionados=["IoT"],
                incluir_alumnos=True,
                solo_alumnos_de_cursos=True,
                incluir_asistencia=True,
            )
            assert res_iot["cursos"] == ["IoT"]
            assert res_iot["horarios"] == 1
            assert res_iot["alumnos"] == 1
            assert res_iot["imagenes"] == 1
            assert res_iot["asistencias"] == 1
            assert res_iot["manuales"] == 1

        _con_workspace_temporal(_exportar)

        paq_full_real = paq_full + ".centinela"
        info_full = respaldo.inspeccionar_paquete(paq_full_real)
        assert info_full["secciones"] == {
            "config": True, "cursos": True, "alumnos": True, "asistencia": True,
        }
        info_iot = respaldo.inspeccionar_paquete(paq_iot)
        assert info_iot["secciones"] == {
            "config": False, "cursos": True, "alumnos": True, "asistencia": True,
        }
        assert info_iot["resumen"]["cursos"] == ["IoT"]

        # Restaurar paquete completo en entorno vacío
        def _restaurar(_tmp):
            res = respaldo.importar_paquete(paq_full_real, modo="reemplazar")
            assert res["alumnos_nuevos"] == 2
            assert res["imagenes_importadas"] == 2
            assert res["asistencias_nuevas"] == 2
            assert config_app.cargar()["host_lcd"] == "192.168.1.99"
            ana = gestor.obtener("E001")
            assert ana is not None and ana["embedding"] == [0.1] * 16
            with open(gestor.ruta_foto_absoluta(ana["foto_referencia"]), "rb") as f:
                assert f.read() == b"\xff\xd8\xff\xe0FOTO_ANA_JPG"
            luis = gestor.obtener("E002")
            with open(gestor.ruta_foto_absoluta(luis["foto_referencia"]), "rb") as f:
                assert f.read() == b"\x89PNG\r\n\x1a\nFOTO_LUIS_PNG"
            assert db_centinela.primer_dia_actividad() == "2026-11-20"

        _con_workspace_temporal(_restaurar)

        # Combinar paquete de curso IoT sobre otro workspace con colisión de alumno_id E001
        def _combinar_colision(_tmp):
            with open(os.path.join(gestor.REF_DIR, "E001.jpg"), "wb") as f:
                f.write(b"\xff\xd8\xff\xe0OTRO")
            base_alu = [{
                "alumno_id": "E001",
                "nombre": "Carlos",
                "apellidos": "Rojas",
                "dni": "99999999",
                "inscripciones": [{"curso": "Robotica", "seccion": "R1"}],
                "foto_referencia": "referencia/E001.jpg",
                "embedding": [0.9] * 16,
                "estado": "activo",
            }]
            with gestor._lock_json:
                gestor._escribir_json({"alumnos": base_alu})
            db_centinela.sincronizar_alumnos(gestor.JSON_PATH, alumnos=base_alu)

            res = respaldo.importar_paquete(paq_iot, modo="combinar")
            assert res["cursos_nuevos"] == 1
            assert res["alumnos_nuevos"] == 1
            assert res["imagenes_importadas"] == 1
            assert res["asistencias_nuevas"] == 1

            carlos = gestor.obtener("E001")
            ana_remapeada = gestor.obtener("E002")
            assert carlos["nombre"] == "Carlos"
            assert ana_remapeada["nombre"] == "Ana"
            with open(gestor.ruta_foto_absoluta(ana_remapeada["foto_referencia"]), "rb") as f:
                assert f.read() == b"\xff\xd8\xff\xe0FOTO_ANA_JPG"

            # Verificar FK remapeada en SQLite
            con = db_centinela._conectar()
            try:
                rows = con.execute("SELECT alumno_id FROM asistencia").fetchall()
                assert [r[0] for r in rows] == ["E002"]
            finally:
                con.close()

            # Re-importar IoT debe actualizar sin duplicar alumno ni asistencia
            res2 = respaldo.importar_paquete(paq_iot, modo="combinar")
            assert res2["alumnos_nuevos"] == 0
            assert res2["alumnos_actualizados"] == 1
            assert res2["asistencias_nuevas"] == 0

        _con_workspace_temporal(_combinar_colision)


def test_seguridad_y_errores_zip():
    with tempfile.TemporaryDirectory() as tmp:
        invalido = os.path.join(tmp, "no_zip.centinela")
        with open(invalido, "w", encoding="utf-8") as f:
            f.write("basura")
        try:
            respaldo.inspeccionar_paquete(invalido)
            raise AssertionError("Debió rechazar archivo no ZIP")
        except ValueError:
            pass

        malicioso = os.path.join(tmp, "malicioso.centinela")
        with zipfile.ZipFile(malicioso, "w") as zf:
            zf.writestr("manifest.json", '{"version_formato": 1}')
            zf.writestr(
                "alumnos.json",
                '{"alumnos": [{"alumno_id": "E010", "nombre": "Evil", '
                '"archivo_imagen": "../escape.jpg"}]}',
            )
            zf.writestr("../escape.jpg", b"EVIL")

        def _imp(_tmp):
            res = respaldo.importar_paquete(malicioso, modo="combinar")
            assert res["alumnos_nuevos"] == 1
            assert res["imagenes_importadas"] == 0
            assert gestor.obtener("E010")["foto_referencia"] is None
            assert not os.path.exists(os.path.join(gestor.BASE_DATOS, "escape.jpg"))

        _con_workspace_temporal(_imp)


def test_ui_exportar_importar_offscreen():
    from centinela.ui.dialogos.dialogo_respaldo import DialogoExportar, DialogoImportar
    from centinela.ui.paneles.panel_configuracion import PanelConfiguracion
    from centinela.ui.paneles.panel_clases import PanelClases
    from centinela.ui import ventana_principal as vp

    def _run_ui(tmp):
        _poblar_datos_demo()
        cfg = config_app.cargar()
        host = QWidget()
        host.resize(900, 700)
        dlg_full = DialogoExportar(cfg, parent=host)
        assert dlg_full.validate()
        ops_full = dlg_full.opciones()
        assert ops_full["incluir_config"] and ops_full["incluir_alumnos"]
        dlg_full.deleteLater()

        dlg_curso = DialogoExportar(
            cfg, parent=host, cursos_preseleccionados=["IoT"], modo_curso_unico=True
        )
        assert dlg_curso.validate()
        ops_curso = dlg_curso.opciones()
        assert not ops_curso["incluir_config"]
        assert ops_curso["cursos_seleccionados"] == ["IoT"]
        assert ops_curso["solo_alumnos_de_cursos"]
        dlg_curso.deleteLater()

        paq = os.path.join(tmp, "ui_test.centinela")
        respaldo.exportar_paquete(paq)
        info = respaldo.inspeccionar_paquete(paq)
        dlg_imp = DialogoImportar(info, parent=host)
        assert dlg_imp.opciones()["modo"] == "combinar"
        dlg_imp.deleteLater()
        host.deleteLater()

        panel_cfg = PanelConfiguracion()
        assert "datos" in panel_cfg._paginas
        panel_cfg.recargar_desde_cfg(cfg)
        panel_cfg.deleteLater()

        panel_cls = PanelClases()
        panel_cls.refrescar()
        panel_cls.deleteLater()

        sw = vp.ServidorWeb
        orig_puerto = vp.ServidorWeb
        from centinela.red import servidor_web as red_sw
        puerto_prev = red_sw.PUERTO_HTTPS
        orig_mdns = red_sw.ServidorWeb._anunciar_mdns
        red_sw.PUERTO_HTTPS = 0
        red_sw.ServidorWeb._anunciar_mdns = lambda self: None
        try:
            win = vp.VentanaPrincipal()
            win._on_datos_importados({
                "config_actualizada": True,
                "cursos_nuevos": 1,
                "cursos_actualizados": 0,
                "horarios_nuevos": 1,
                "alumnos_nuevos": 2,
                "alumnos_actualizados": 0,
                "imagenes_importadas": 2,
                "asistencias_nuevas": 2,
                "manuales_importados": 1,
                "sin_embedding": 0,
            })
            win.close()
            win.deleteLater()
        finally:
            red_sw.PUERTO_HTTPS = puerto_prev
            red_sw.ServidorWeb._anunciar_mdns = orig_mdns

    _con_workspace_temporal(_run_ui)


if __name__ == "__main__":
    test_exportar_e_importar_completo_y_por_curso()
    test_seguridad_y_errores_zip()
    test_ui_exportar_importar_offscreen()
    print("TODOS LOS TESTS DE RESPALDO OK")

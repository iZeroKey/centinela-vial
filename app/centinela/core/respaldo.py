#!/usr/bin/env python3
"""
Centinela Control — Exportación e importación de respaldos y grupos (.centinela).

Genera archivos ZIP autocontenidos (.centinela) con selección granular:
  - Configuración general y cámaras (config.json, web, LCD, parámetros).
  - Cursos, secciones y franjas horarias (todos o cursos seleccionados).
  - Alumnos registrados con sus fotos de referencia y embeddings.
  - Historial de asistencias (asistencia, permanencia y ajustes manuales).

Al exportar cursos concretos con «solo_alumnos_de_cursos=True», el paquete
incluye únicamente las franjas horarias, los alumnos inscritos en esos cursos
(con sus fotos) y su historial asociado.
"""

import copy
import json
import os
import zipfile
from datetime import datetime

from centinela.core import config as config_app
from centinela.core import db as db_centinela
from centinela.core import gestor_alumnos as gestor

EXTENSION_RESPALDO = ".centinela"
VERSION_FORMATO = 1

_EXTS_IMAGEN = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
_CLAVES_CONFIG_GENERAL = ("camaras", "asistencia", "web", "host_lcd", "lcd_animacion")


def _norm_txt(valor):
    return " ".join(str(valor or "").strip().lower().split())


def _validar_miembro_imagen(nombre):
    """Devuelve la extensión normalizada si la ruta dentro del ZIP es una imagen segura."""
    norm = str(nombre or "").replace("\\", "/")
    partes = norm.split("/")
    if len(partes) != 2 or partes[0] != "imagenes":
        return None
    archivo = partes[1]
    if not archivo or archivo in (".", "..") or ".." in archivo:
        return None
    ext = os.path.splitext(archivo)[1].lower()
    if ext not in _EXTS_IMAGEN:
        return None
    return ext


def _leer_json_zip(zf, miembro):
    with zf.open(miembro, "r") as f:
        return json.loads(f.read().decode("utf-8"))


def _escribir_json_zip(zf, miembro, datos):
    payload = json.dumps(datos, indent=2, ensure_ascii=False).encode("utf-8")
    zf.writestr(miembro, payload)


def _alumnos_de_cursos(alumnos, cursos_sel):
    """Filtra alumnos que tengan al menos una inscripción en `cursos_sel`."""
    res = []
    for a in alumnos:
        insc = gestor._inscripciones_de_alumno(a)
        if any(i["curso"] in cursos_sel for i in insc):
            res.append(a)
    return res


def _leer_asistencia_db(ids_filtro=None, cursos_filtro=None):
    """Extrae registros de asistencia, permanencia y asistencia_manual desde SQLite."""
    db_centinela.init_db()
    con = db_centinela._conectar()
    try:
        cur = con.cursor()
        asist_rows = [dict(r) for r in cur.execute(
            "SELECT alumno_id, entrada, salida, confianza, camara FROM asistencia ORDER BY id"
        ).fetchall()]
        perm_rows = [dict(r) for r in cur.execute(
            "SELECT alumno_id, fecha, entrada, salida, minutos FROM permanencia ORDER BY id"
        ).fetchall()]
        man_rows = [dict(r) for r in cur.execute(
            "SELECT alumno_id, curso, seccion, fecha, estado, hora, actualizado_en "
            "FROM asistencia_manual ORDER BY fecha, alumno_id"
        ).fetchall()]
    finally:
        con.close()

    if ids_filtro is not None:
        asist_rows = [r for r in asist_rows if r.get("alumno_id") in ids_filtro]
        perm_rows = [r for r in perm_rows if r.get("alumno_id") in ids_filtro]
        man_rows = [r for r in man_rows if r.get("alumno_id") in ids_filtro]
    if cursos_filtro is not None:
        man_rows = [
            r for r in man_rows
            if not str(r.get("curso", "") or "").strip()
            or str(r.get("curso", "") or "").strip() in cursos_filtro
        ]

    return {
        "asistencia": asist_rows,
        "permanencia": perm_rows,
        "asistencia_manual": man_rows,
    }


def exportar_paquete(
    ruta_destino,
    incluir_config=True,
    incluir_cursos=True,
    cursos_seleccionados=None,
    incluir_alumnos=True,
    solo_alumnos_de_cursos=False,
    incluir_inactivos=False,
    incluir_asistencia=True,
):
    """Exporta la selección de datos a un archivo `.centinela` (ZIP) y devuelve un resumen."""
    ruta_destino = str(ruta_destino or "").strip()
    if not ruta_destino:
        raise ValueError("Debes indicar una ruta de destino.")
    ext_dst = os.path.splitext(ruta_destino)[1].lower()
    if ext_dst not in (EXTENSION_RESPALDO, ".zip"):
        ruta_destino += EXTENSION_RESPALDO

    if not any((incluir_config, incluir_cursos, incluir_alumnos, incluir_asistencia)):
        raise ValueError("Selecciona al menos una sección para exportar.")

    cfg = config_app.cargar()
    cursos_sel = None
    if cursos_seleccionados is not None:
        cursos_sel = {str(c or "").strip() for c in cursos_seleccionados if str(c or "").strip()}

    secciones = {
        "config": bool(incluir_config),
        "cursos": bool(incluir_cursos),
        "alumnos": bool(incluir_alumnos),
        "asistencia": bool(incluir_asistencia),
    }

    os.makedirs(os.path.dirname(os.path.abspath(ruta_destino)), exist_ok=True)
    tmp_path = ruta_destino + ".tmp"

    resumen = {
        "camaras": 0,
        "cursos": [],
        "horarios": 0,
        "alumnos": 0,
        "imagenes": 0,
        "asistencias": 0,
        "permanencia": 0,
        "manuales": 0,
    }

    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if incluir_config:
                cfg_exp = {k: copy.deepcopy(cfg[k]) for k in _CLAVES_CONFIG_GENERAL if k in cfg}
                resumen["camaras"] = len(cfg_exp.get("camaras", []) or [])
                _escribir_json_zip(zf, "config.json", cfg_exp)

            if incluir_cursos:
                cursos_norm = config_app.lista_cursos(cfg)
                horarios_raw = cfg.get("horarios", []) or []
                if cursos_sel is not None:
                    cursos_exp = [c for c in cursos_norm if c["nombre"] in cursos_sel]
                    horarios_exp = [
                        copy.deepcopy(h)
                        for h in horarios_raw
                        if str(h.get("curso", "") or "").strip() in cursos_sel
                    ]
                else:
                    cursos_exp = cursos_norm
                    horarios_exp = copy.deepcopy(horarios_raw)
                resumen["cursos"] = [c["nombre"] for c in cursos_exp]
                resumen["horarios"] = len(horarios_exp)
                _escribir_json_zip(
                    zf, "cursos.json", {"cursos": cursos_exp, "horarios": horarios_exp}
                )

            alumnos_exp = []
            if incluir_alumnos:
                candidatos = gestor.listar(incluir_inactivos=incluir_inactivos)
                if solo_alumnos_de_cursos and cursos_sel is not None:
                    candidatos = _alumnos_de_cursos(candidatos, cursos_sel)

                imagenes_vistas = set()
                for orig in candidatos:
                    a = copy.deepcopy(orig)
                    if solo_alumnos_de_cursos and cursos_sel is not None:
                        insc = [
                            i for i in gestor._inscripciones_de_alumno(a)
                            if i["curso"] in cursos_sel
                        ]
                        a["inscripciones"] = insc
                        gestor._normalizar_inscripciones(a)
                    gestor._normalizar_alumno(a)

                    aid = str(a.get("alumno_id", "") or "").strip()
                    ruta_img = gestor.ruta_foto_absoluta(a.get("foto_referencia"))
                    if ruta_img and os.path.isfile(ruta_img) and aid:
                        ext_img = os.path.splitext(ruta_img)[1].lower()
                        if ext_img not in _EXTS_IMAGEN:
                            ext_img = ".jpg"
                        miembro_img = f"imagenes/{aid}{ext_img}"
                        if miembro_img not in imagenes_vistas:
                            zf.write(ruta_img, arcname=miembro_img)
                            imagenes_vistas.add(miembro_img)
                        a["archivo_imagen"] = miembro_img
                    else:
                        a["archivo_imagen"] = None
                    alumnos_exp.append(a)

                resumen["alumnos"] = len(alumnos_exp)
                resumen["imagenes"] = len(imagenes_vistas)
                _escribir_json_zip(zf, "alumnos.json", {"alumnos": alumnos_exp})

            if incluir_asistencia:
                ids_filtro = None
                cursos_filtro = None
                if solo_alumnos_de_cursos or cursos_sel is not None:
                    if incluir_alumnos:
                        ids_filtro = {a.get("alumno_id") for a in alumnos_exp if a.get("alumno_id")}
                    elif cursos_sel is not None:
                        con_curso = _alumnos_de_cursos(
                            gestor.listar(incluir_inactivos=True), cursos_sel
                        )
                        ids_filtro = {a.get("alumno_id") for a in con_curso if a.get("alumno_id")}
                    cursos_filtro = cursos_sel
                datos_asist = _leer_asistencia_db(ids_filtro=ids_filtro, cursos_filtro=cursos_filtro)
                resumen["asistencias"] = len(datos_asist["asistencia"])
                resumen["permanencia"] = len(datos_asist["permanencia"])
                resumen["manuales"] = len(datos_asist["asistencia_manual"])
                _escribir_json_zip(zf, "asistencia.json", datos_asist)

            manifest = {
                "app": "Centinela Control",
                "version_formato": VERSION_FORMATO,
                "creado_en": datetime.now().isoformat(timespec="seconds"),
                "secciones": secciones,
                "resumen": resumen,
            }
            _escribir_json_zip(zf, "manifest.json", manifest)

        os.replace(tmp_path, ruta_destino)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise

    return {
        "archivo": ruta_destino,
        "secciones": secciones,
        **resumen,
    }


def inspeccionar_paquete(ruta_origen):
    """Valida e inspecciona el contenido de un archivo `.centinela` antes de importarlo."""
    ruta_origen = str(ruta_origen or "").strip()
    if not os.path.isfile(ruta_origen):
        raise ValueError("El archivo seleccionado no existe.")
    if not zipfile.is_zipfile(ruta_origen):
        raise ValueError("El archivo no es un paquete válido de Centinela Control.")

    with zipfile.ZipFile(ruta_origen, "r") as zf:
        nombres = set(zf.namelist())
        if "manifest.json" not in nombres:
            raise ValueError("El paquete no contiene manifest.json válido.")
        try:
            manifest = _leer_json_zip(zf, "manifest.json")
        except (ValueError, KeyError, UnicodeDecodeError) as e:
            raise ValueError(f"manifest.json inválido: {e}") from e

        if not isinstance(manifest, dict):
            raise ValueError("El manifiesto del paquete tiene un formato inesperado.")

        secciones = {
            "config": "config.json" in nombres,
            "cursos": "cursos.json" in nombres,
            "alumnos": "alumnos.json" in nombres,
            "asistencia": "asistencia.json" in nombres,
        }

        camaras = 0
        cursos_nombres = []
        horarios = 0
        alumnos_cnt = 0
        sin_emb = 0
        imagenes_cnt = sum(1 for n in nombres if _validar_miembro_imagen(n) is not None)
        asistencias_cnt = 0
        permanencia_cnt = 0
        manuales_cnt = 0

        if secciones["config"]:
            cfg_d = _leer_json_zip(zf, "config.json")
            if isinstance(cfg_d, dict):
                camaras = len(cfg_d.get("camaras", []) or [])

        if secciones["cursos"]:
            cur_d = _leer_json_zip(zf, "cursos.json")
            if isinstance(cur_d, dict):
                cursos_nombres = [
                    str(c.get("nombre", "") or "").strip()
                    for c in (cur_d.get("cursos") or [])
                    if isinstance(c, dict) and str(c.get("nombre", "") or "").strip()
                ]
                horarios = len(cur_d.get("horarios", []) or [])

        if secciones["alumnos"]:
            alu_d = _leer_json_zip(zf, "alumnos.json")
            if isinstance(alu_d, dict):
                lista_a = alu_d.get("alumnos", []) or []
                alumnos_cnt = len(lista_a)
                sin_emb = sum(1 for a in lista_a if not a.get("embedding"))

        if secciones["asistencia"]:
            as_d = _leer_json_zip(zf, "asistencia.json")
            if isinstance(as_d, dict):
                asistencias_cnt = len(as_d.get("asistencia", []) or [])
                permanencia_cnt = len(as_d.get("permanencia", []) or [])
                manuales_cnt = len(as_d.get("asistencia_manual", []) or [])

    return {
        "archivo": ruta_origen,
        "version_formato": int(manifest.get("version_formato", 1) or 1),
        "creado_en": str(manifest.get("creado_en", "") or ""),
        "secciones": secciones,
        "resumen": {
            "camaras": camaras,
            "cursos": cursos_nombres,
            "horarios": horarios,
            "alumnos": alumnos_cnt,
            "sin_embedding": sin_emb,
            "imagenes": imagenes_cnt,
            "asistencias": asistencias_cnt,
            "permanencia": permanencia_cnt,
            "manuales": manuales_cnt,
        },
    }


def _combinar_dict_superficial(dst, src):
    for k, v in (src or {}).items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            dst[k].update(v)
        else:
            dst[k] = copy.deepcopy(v)


def _clave_horario(h):
    dias = tuple(sorted(config_app._dias_de(h)))
    sec = config_app._seccion_de_franja(h)
    return (
        str(h.get("curso", "") or "").strip(),
        sec,
        dias,
        str(h.get("inicio", "") or "").strip(),
        str(h.get("fin", "") or "").strip(),
        str(h.get("desde", "") or "").strip(),
        str(h.get("hasta", "") or "").strip(),
    )


def _extraer_imagen_alumno(zf, nombres_zip, src, aid):
    """Extrae la imagen asociada del ZIP a `REF_DIR/<aid><ext>`. Devuelve ruta rel o None."""
    miembro = src.get("archivo_imagen")
    if not miembro or miembro not in nombres_zip:
        # Fallback por id en imagenes/<aid>.*
        src_id = str(src.get("alumno_id", "") or "").strip()
        if src_id:
            for cand in nombres_zip:
                ext = _validar_miembro_imagen(cand)
                if ext and os.path.splitext(os.path.basename(cand))[0] == src_id:
                    miembro = cand
                    break
        if not miembro or miembro not in nombres_zip:
            return None
    ext = _validar_miembro_imagen(miembro)
    if not ext:
        return None
    datos = zf.read(miembro)
    if not datos:
        return None
    os.makedirs(gestor.REF_DIR, exist_ok=True)
    destino = os.path.join(gestor.REF_DIR, f"{aid}{ext}")
    with open(destino, "wb") as f:
        f.write(datos)
    return f"referencia/{aid}{ext}"


def _clave_nombre_alumno(a):
    nom = _norm_txt(a.get("nombre"))
    ape = _norm_txt(a.get("apellidos"))
    return (nom, ape) if nom else None


def _combinar_curso_cfg(cfg, imp_curso):
    """Combina un curso importado en `cfg['cursos']`. Devuelve ('nuevo'|'actualizado'|None)."""
    nombre = str(imp_curso.get("nombre", "") or "").strip()
    if not nombre:
        return None
    nuevas_secs = [
        str(s).strip() for s in (imp_curso.get("secciones") or []) if str(s).strip()
    ]
    for c in cfg.setdefault("cursos", []):
        if str(c.get("nombre", "") or "").strip() == nombre:
            secs_actuales = [
                str(s).strip() for s in (c.get("secciones") or []) if str(s).strip()
            ]
            for s in nuevas_secs:
                if s not in secs_actuales:
                    secs_actuales.append(s)
            c["secciones"] = secs_actuales
            if "tolerancia_tardanza_min" not in c and "tolerancia_tardanza_min" in imp_curso:
                c["tolerancia_tardanza_min"] = imp_curso["tolerancia_tardanza_min"]
            tol_imp = imp_curso.get("tolerancia_secciones")
            if isinstance(tol_imp, dict):
                tol_act = c.setdefault("tolerancia_secciones", {})
                for k, v in tol_imp.items():
                    if k not in tol_act:
                        tol_act[k] = v
            return "actualizado"
    cfg["cursos"].append(copy.deepcopy(imp_curso))
    return "nuevo"


def _importar_config_y_cursos(zf, info, modo, importar_config, importar_cursos, resultado):
    secciones = info["secciones"]
    hacer_cfg = bool(importar_config and secciones["config"])
    hacer_cur = bool(importar_cursos and secciones["cursos"])
    if not (hacer_cfg or hacer_cur):
        return

    cfg = config_app.cargar()

    if hacer_cfg:
        cfg_pkg = _leer_json_zip(zf, "config.json")
        if modo == "reemplazar":
            for k in _CLAVES_CONFIG_GENERAL:
                if k in cfg_pkg:
                    cfg[k] = copy.deepcopy(cfg_pkg[k])
                elif k in config_app.DEFAULTS:
                    cfg[k] = copy.deepcopy(config_app.DEFAULTS[k])
        else:
            for k in ("asistencia", "web", "host_lcd", "lcd_animacion"):
                if k in cfg_pkg:
                    if isinstance(cfg_pkg[k], dict) and isinstance(cfg.get(k), dict):
                        _combinar_dict_superficial(cfg[k], cfg_pkg[k])
                    else:
                        cfg[k] = copy.deepcopy(cfg_pkg[k])
            cam_existentes = cfg.setdefault("camaras", [])
            claves_cam = {
                (str(c.get("tipo", "")).strip(), str(c.get("fuente", "")).strip())
                for c in cam_existentes
            }
            nombres_cam = {_norm_txt(c.get("nombre")) for c in cam_existentes}
            for cam_in in (cfg_pkg.get("camaras") or []):
                clave = (str(cam_in.get("tipo", "")).strip(), str(cam_in.get("fuente", "")).strip())
                nom = _norm_txt(cam_in.get("nombre"))
                if clave in claves_cam or (nom and nom in nombres_cam):
                    continue
                nueva = copy.deepcopy(cam_in)
                nueva["id"] = config_app.nuevo_id_camara(cfg)
                cam_existentes.append(nueva)
                claves_cam.add(clave)
                if nom:
                    nombres_cam.add(nom)
        resultado["config_actualizada"] = True

    if hacer_cur:
        cur_pkg = _leer_json_zip(zf, "cursos.json")
        cursos_in = cur_pkg.get("cursos", []) or []
        horarios_in = cur_pkg.get("horarios", []) or []
        if modo == "reemplazar":
            cfg["cursos"] = copy.deepcopy(cursos_in)
            cfg["horarios"] = copy.deepcopy(horarios_in)
            resultado["cursos_nuevos"] = len(cfg["cursos"])
            resultado["horarios_nuevos"] = len(cfg["horarios"])
        else:
            for c_in in cursos_in:
                estado = _combinar_curso_cfg(cfg, c_in)
                if estado == "nuevo":
                    resultado["cursos_nuevos"] += 1
                elif estado == "actualizado":
                    resultado["cursos_actualizados"] += 1
            existentes_h = {_clave_horario(h) for h in (cfg.get("horarios") or [])}
            lista_h = cfg.setdefault("horarios", [])
            for h_in in horarios_in:
                ch = _clave_horario(h_in)
                if not ch[0] or ch in existentes_h:
                    continue
                nueva_h = copy.deepcopy(h_in)
                nueva_h["id"] = config_app.nuevo_id_horario(cfg)
                lista_h.append(nueva_h)
                existentes_h.add(ch)
                resultado["horarios_nuevos"] += 1
        resultado["cursos_cambiados"] = True

    config_app.guardar(cfg)


def _importar_alumnos(zf, nombres_zip, modo, limpiar_db_asist, resultado):
    alu_pkg = _leer_json_zip(zf, "alumnos.json")
    lista_in = alu_pkg.get("alumnos", []) or []
    mapa_ids = {}

    with gestor._lock_json:
        data = gestor._leer_json_disco()
        os.makedirs(gestor.REF_DIR, exist_ok=True)

        if modo == "reemplazar":
            for nombre_f in os.listdir(gestor.REF_DIR):
                if os.path.splitext(nombre_f)[1].lower() in _EXTS_IMAGEN:
                    try:
                        os.remove(os.path.join(gestor.REF_DIR, nombre_f))
                    except OSError:
                        pass
            nuevos = []
            usados = set()
            for src in lista_in:
                if not isinstance(src, dict):
                    continue
                src_id = str(src.get("alumno_id", "") or "").strip()
                aid = src_id if (src_id and src_id not in usados) else gestor.siguiente_id(
                    {"alumnos": nuevos}
                )
                usados.add(aid)
                if src_id:
                    mapa_ids[src_id] = aid

                item = copy.deepcopy(src)
                ruta_rel = _extraer_imagen_alumno(zf, nombres_zip, item, aid)
                item.pop("archivo_imagen", None)
                item["alumno_id"] = aid
                item["foto_referencia"] = ruta_rel
                if ruta_rel:
                    resultado["imagenes_importadas"] += 1
                gestor._normalizar_alumno(item)
                if item.get("embedding") is None:
                    resultado["sin_embedding"] += 1
                nuevos.append(item)
                resultado["alumnos_nuevos"] += 1
            data = {"alumnos": nuevos}
        else:
            actuales = data.get("alumnos", [])
            por_dni = {}
            por_nombre = {}
            usados = set()
            for a in actuales:
                aid_a = str(a.get("alumno_id", "") or "").strip()
                if aid_a:
                    usados.add(aid_a)
                dni = _norm_txt(a.get("dni"))
                if dni:
                    por_dni[dni] = a
                cn = _clave_nombre_alumno(a)
                if cn:
                    por_nombre[cn] = a

            for src in lista_in:
                if not isinstance(src, dict):
                    continue
                src_id = str(src.get("alumno_id", "") or "").strip()
                dni_s = _norm_txt(src.get("dni"))
                cn_s = _clave_nombre_alumno(src)

                dst = por_dni.get(dni_s) if dni_s else None
                if dst is None and cn_s:
                    dst = por_nombre.get(cn_s)

                if dst is not None:
                    aid = dst["alumno_id"]
                    if src_id:
                        mapa_ids[src_id] = aid
                    # Fusionar inscripciones sin perder las existentes
                    insc_dst = gestor._inscripciones_de_alumno(dst)
                    por_curso = {i["curso"]: i for i in insc_dst}
                    for ins in gestor._inscripciones_de_alumno(src):
                        if ins["curso"] not in por_curso:
                            nueva_i = dict(ins)
                            insc_dst.append(nueva_i)
                            por_curso[ins["curso"]] = nueva_i
                        elif not por_curso[ins["curso"]]["seccion"] and ins["seccion"]:
                            por_curso[ins["curso"]]["seccion"] = ins["seccion"]
                    dst["inscripciones"] = insc_dst

                    for campo in (
                        "apellidos", "dni", "fecha_nacimiento", "sexo", "telefono",
                        "email", "tutor_nombre", "tutor_telefono", "direccion", "observaciones",
                    ):
                        if not str(dst.get(campo, "") or "").strip() and str(src.get(campo, "") or "").strip():
                            dst[campo] = src[campo]

                    if dst.get("estado") != "activo" and src.get("estado") == "activo":
                        dst["estado"] = "activo"

                    tiene_foto = bool(gestor.ruta_foto_absoluta(dst.get("foto_referencia")))
                    if (not tiene_foto or dst.get("embedding") is None):
                        ruta_rel = _extraer_imagen_alumno(zf, nombres_zip, src, aid)
                        if ruta_rel:
                            dst["foto_referencia"] = ruta_rel
                            resultado["imagenes_importadas"] += 1
                    if dst.get("embedding") is None and isinstance(src.get("embedding"), list):
                        dst["embedding"] = copy.deepcopy(src["embedding"])
                    gestor._normalizar_alumno(dst)
                    if dst.get("embedding") is None:
                        resultado["sin_embedding"] += 1
                    resultado["alumnos_actualizados"] += 1
                else:
                    aid = src_id if (src_id and src_id not in usados) else gestor.siguiente_id(data)
                    usados.add(aid)
                    if src_id:
                        mapa_ids[src_id] = aid
                    nuevo = copy.deepcopy(src)
                    ruta_rel = _extraer_imagen_alumno(zf, nombres_zip, nuevo, aid)
                    nuevo.pop("archivo_imagen", None)
                    nuevo["alumno_id"] = aid
                    nuevo["foto_referencia"] = ruta_rel
                    if ruta_rel:
                        resultado["imagenes_importadas"] += 1
                    gestor._normalizar_alumno(nuevo)
                    if nuevo.get("embedding") is None:
                        resultado["sin_embedding"] += 1
                    actuales.append(nuevo)
                    if dni_s:
                        por_dni[dni_s] = nuevo
                    if cn_s:
                        por_nombre[cn_s] = nuevo
                    resultado["alumnos_nuevos"] += 1
            data["alumnos"] = actuales

        gestor._escribir_json(data)

    db_centinela.init_db()
    if modo == "reemplazar":
        con = db_centinela._conectar()
        try:
            cur = con.cursor()
            if limpiar_db_asist:
                cur.execute("DELETE FROM asistencia_manual")
                cur.execute("DELETE FROM permanencia")
                cur.execute("DELETE FROM asistencia")
                cur.execute("DELETE FROM alumnos")
            else:
                nuevos_ids = {a.get("alumno_id") for a in data["alumnos"] if a.get("alumno_id")}
                for (old_id,) in cur.execute("SELECT alumno_id FROM alumnos").fetchall():
                    if old_id not in nuevos_ids:
                        cur.execute(
                            "UPDATE alumnos SET estado='inactivo' WHERE alumno_id=?",
                            (old_id,),
                        )
            con.commit()
        finally:
            con.close()

    db_centinela.sincronizar_alumnos(gestor.JSON_PATH, alumnos=data["alumnos"])
    return mapa_ids


def _importar_asistencia(zf, modo, mapa_ids, resultado):
    datos_asist = _leer_json_zip(zf, "asistencia.json")
    db_centinela.init_db()
    con = db_centinela._conectar()
    try:
        cur = con.cursor()
        if modo == "reemplazar":
            cur.execute("DELETE FROM asistencia_manual")
            cur.execute("DELETE FROM permanencia")
            cur.execute("DELETE FROM asistencia")

        valid_ids = {r[0] for r in cur.execute("SELECT alumno_id FROM alumnos").fetchall()}
        existentes_asist = {
            (r[0], r[1]) for r in cur.execute("SELECT alumno_id, entrada FROM asistencia").fetchall()
        }

        for row in datos_asist.get("asistencia", []) or []:
            aid = mapa_ids.get(row.get("alumno_id"), row.get("alumno_id"))
            entrada = str(row.get("entrada", "") or "")
            if not aid or aid not in valid_ids or not entrada:
                continue
            if modo == "combinar" and (aid, entrada) in existentes_asist:
                continue
            cur.execute(
                "INSERT INTO asistencia (alumno_id, entrada, salida, confianza, camara) "
                "VALUES (?, ?, ?, ?, ?)",
                (aid, entrada, row.get("salida"), row.get("confianza"), row.get("camara")),
            )
            existentes_asist.add((aid, entrada))
            resultado["asistencias_nuevas"] += 1

        sql_perm = (
            "INSERT OR REPLACE INTO permanencia (alumno_id, fecha, entrada, salida, minutos) "
            "VALUES (?, ?, ?, ?, ?)"
            if modo == "reemplazar"
            else "INSERT OR IGNORE INTO permanencia (alumno_id, fecha, entrada, salida, minutos) "
                 "VALUES (?, ?, ?, ?, ?)"
        )
        for row in datos_asist.get("permanencia", []) or []:
            aid = mapa_ids.get(row.get("alumno_id"), row.get("alumno_id"))
            fecha = str(row.get("fecha", "") or "")[:10]
            entrada = str(row.get("entrada", "") or "")
            if not aid or aid not in valid_ids or not fecha or not entrada:
                continue
            cur.execute(
                sql_perm,
                (aid, fecha, entrada, row.get("salida"), int(row.get("minutos", 0) or 0)),
            )

        for row in datos_asist.get("asistencia_manual", []) or []:
            aid = mapa_ids.get(row.get("alumno_id"), row.get("alumno_id"))
            fecha = str(row.get("fecha", "") or "")[:10]
            estado = str(row.get("estado", "") or "").strip()
            if not aid or aid not in valid_ids or not fecha or not estado:
                continue
            curso = str(row.get("curso", "") or "").strip()
            seccion = str(row.get("seccion", "") or "").strip()
            hora = str(row.get("hora", "") or "").strip()[:5]
            act = str(row.get("actualizado_en", "") or datetime.now().isoformat())
            if modo == "reemplazar":
                cur.execute(
                    "INSERT OR REPLACE INTO asistencia_manual "
                    "(alumno_id, curso, seccion, fecha, estado, hora, actualizado_en) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (aid, curso, seccion, fecha, estado, hora, act),
                )
            else:
                cur.execute(
                    "INSERT OR IGNORE INTO asistencia_manual "
                    "(alumno_id, curso, seccion, fecha, estado, hora, actualizado_en) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (aid, curso, seccion, fecha, estado, hora, act),
                )
            resultado["manuales_importados"] += 1

        con.commit()
    finally:
        con.close()


def importar_paquete(
    ruta_origen,
    modo="combinar",
    importar_config=True,
    importar_cursos=True,
    importar_alumnos=True,
    importar_asistencia=True,
):
    """Importa un paquete `.centinela` en modo `combinar` o `reemplazar`."""
    if modo not in ("combinar", "reemplazar"):
        raise ValueError(f"Modo de importación inválido: {modo}")

    info = inspeccionar_paquete(ruta_origen)
    secciones = info["secciones"]
    if not any((
        importar_config and secciones["config"],
        importar_cursos and secciones["cursos"],
        importar_alumnos and secciones["alumnos"],
        importar_asistencia and secciones["asistencia"],
    )):
        raise ValueError("No hay secciones válidas seleccionadas para importar.")

    resultado = {
        "modo": modo,
        "config_actualizada": False,
        "cursos_cambiados": False,
        "cursos_nuevos": 0,
        "cursos_actualizados": 0,
        "horarios_nuevos": 0,
        "alumnos_nuevos": 0,
        "alumnos_actualizados": 0,
        "imagenes_importadas": 0,
        "asistencias_nuevas": 0,
        "manuales_importados": 0,
        "sin_embedding": 0,
    }

    with zipfile.ZipFile(ruta_origen, "r") as zf:
        nombres_zip = set(zf.namelist())
        _importar_config_y_cursos(
            zf, info, modo, importar_config, importar_cursos, resultado
        )

        mapa_ids = {}
        hacer_asist = bool(importar_asistencia and secciones["asistencia"])
        if importar_alumnos and secciones["alumnos"]:
            limpiar_db_asist = (modo == "reemplazar" and hacer_asist)
            mapa_ids = _importar_alumnos(
                zf, nombres_zip, modo, limpiar_db_asist, resultado
            )

        if hacer_asist:
            _importar_asistencia(zf, modo, mapa_ids, resultado)

    return resultado

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pruebas de archivar_salas20.ps1 y poner_mapa_inicio.ps1 (sin PowerShell ni Unreal).

Comprueba el texto de los scripts y una implementación equivalente sobre un proyecto
de ejemplo (ini de muestra, archivado que no toca la versión activa).
Uso: python3 verificacion/probar_ops_ps1.py
"""
from __future__ import print_function

import hashlib
import json
import os
import re
import shutil
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
ARCHIVAR = os.path.join(RAIZ, "archivar_salas20.ps1")
MAPA = os.path.join(RAIZ, "poner_mapa_inicio.ps1")
SECCION = "[/Script/EngineSettings.GameMapsSettings]"
CLAVES = ("EditorStartupMap", "GameDefaultMap")
CARPETAS_ANTIGUAS = ("salas20", "salas20_v2", "salas20_v3", "salas20_v31", "salas20_v32")


def leer(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def aplicar_mapas(texto, mapa):
    """Equivalente a Set-ClavesMapa del .ps1: solo esas dos claves, en esa seccion."""
    if "\r\n" in texto:
        nl = "\r\n"
    elif "\n" in texto:
        nl = "\n"
    else:
        nl = "\r\n"
    ends = texto.endswith("\n") or texto.endswith("\r")
    if texto == "":
        lineas = []
    else:
        lineas = re.split(r"\r\n|\n|\r", texto)
        if ends and lineas and lineas[-1] == "":
            lineas.pop()

    idx_sec = -1
    idx_fin = len(lineas)
    for i, lin in enumerate(lineas):
        if lin.strip() == SECCION:
            idx_sec = i
            for j in range(i + 1, len(lineas)):
                if re.match(r"^\s*\[", lineas[j]) and not re.match(r"^\s*;", lineas[j]):
                    idx_fin = j
                    break
            break

    hechas = {k: False for k in CLAVES}
    if idx_sec < 0:
        if lineas and lineas[-1].strip() != "":
            lineas.append("")
        lineas.append(SECCION)
        for k in CLAVES:
            lineas.append("%s=%s" % (k, mapa))
    else:
        for i in range(idx_sec + 1, idx_fin):
            for k in CLAVES:
                if re.match(r"^\s*" + re.escape(k) + r"\s*=", lineas[i]):
                    lineas[i] = "%s=%s" % (k, mapa)
                    hechas[k] = True
        insertar = ["%s=%s" % (k, mapa) for k in CLAVES if not hechas[k]]
        if insertar:
            pos = idx_fin
            while pos > idx_sec + 1 and lineas[pos - 1].strip() == "":
                pos -= 1
            lineas[pos:pos] = insertar

    out = nl.join(lineas)
    if ends or texto == "":
        out += nl
    return out


def plan_archivado(proyecto, mantener="salas20_v33"):
    """Lista lo que se moveria. Lanza RuntimeError si el runtime PY quedaria archivado."""
    mantener = os.path.basename(mantener.rstrip("\\/"))
    origenes = []
    scripts = os.path.join(proyecto, "Scripts")
    if os.path.isdir(scripts):
        for nombre in CARPETAS_ANTIGUAS:
            if nombre == mantener:
                continue
            ruta = os.path.join(scripts, nombre)
            if os.path.isdir(ruta):
                origenes.append(("scripts", ruta, nombre))
    saved = os.path.join(proyecto, "Saved")
    if os.path.isdir(saved):
        for nom in sorted(os.listdir(saved)):
            if nom.startswith("salas20_bp_backup_"):
                ruta = os.path.join(saved, nom)
                if os.path.isdir(ruta):
                    origenes.append(("backup", ruta, nom))

    cfg = os.path.join(proyecto, "Content", "Python", "salas20_modo.json")
    if os.path.isfile(cfg):
        with open(cfg, encoding="utf-8") as f:
            datos = json.load(f)
        runtime = datos.get("runtime") or ""
        if datos.get("modo") == "PY" and runtime:
            rt = os.path.normcase(os.path.normpath(runtime))
            for _, ruta, nombre in origenes:
                base = os.path.normcase(os.path.normpath(ruta))
                if rt == base or rt.startswith(base + os.sep):
                    raise RuntimeError("runtime PY en carpeta a archivar: %s (%s)" % (runtime, nombre))
            if not os.path.isfile(runtime):
                raise RuntimeError("runtime PY no existe: %s" % runtime)
    return origenes


def archivar(proyecto, mantener="salas20_v33", fecha="20000101_000000"):
    origenes = plan_archivado(proyecto, mantener)
    dest = os.path.join(proyecto, "Saved", "salas20_archivo_" + fecha)
    os.makedirs(dest, exist_ok=True)
    hashes = []
    for _, ruta, nombre in origenes:
        dest_item = os.path.join(dest, nombre)
        shutil.move(ruta, dest_item)
        for root, _, files in os.walk(dest_item):
            for fn in files:
                fp = os.path.join(root, fn)
                rel = os.path.relpath(fp, dest).replace("\\", "/")
                hashes.append((sha256(fp), rel))
    hashes.sort(key=lambda x: x[1])
    return dest, hashes


INI_EJEMPLO = """[/Script/Engine.Engine]
+ActiveGameNameRedirects=(OldGameName="TP",NewGameName="/Script/Proyecto")

[/Script/EngineSettings.GameMapsSettings]
EditorStartupMap=/Game/Sala/L_Sala
GameDefaultMap=/Game/ThirdPerson/L_ThirdPerson
SomeOtherKey=KeepMe

[/Script/Engine.RendererSettings]
r.DefaultFeature.AutoExposure=True
"""


class PruebasTextoScripts(unittest.TestCase):
    def test_archivar_se_niega_si_editor_o_crash_y_no_toca_activa(self):
        t = leer(ARCHIVAR)
        self.assertIn("-Proyecto", t)
        self.assertIn("Mantener", t)
        self.assertIn("salas20_v33", t)
        self.assertIn("salas20_v32", t)
        for n in ("UnrealEditor", "CrashReportClient"):
            self.assertIn(n, t)
        self.assertIn("salas20_v2", t)
        self.assertIn("salas20_v3", t)
        self.assertIn("salas20_v31", t)
        self.assertIn('$Mantener = "salas20_v33"', t)
        self.assertIn("salas20_bp_backup_", t)
        self.assertIn("salas20_archivo_", t)
        self.assertIn("Move-Item", t)
        self.assertNotIn("Remove-Item", t)
        self.assertIn("salas20_modo.json", t)
        # no rutas personales
        self.assertNotRegex(t, r"DESKTOP-|\\\\Users\\\\|W:\\\\")

    def test_mapa_inicio_solo_dos_claves_y_revertir(self):
        t = leer(MAPA)
        self.assertIn("-Proyecto", t)
        self.assertIn("-Mapa", t)
        self.assertIn("Revertir", t)
        self.assertIn("/Game/Salas20/L_Salas20", t)
        self.assertIn(SECCION, t)
        self.assertIn("EditorStartupMap", t)
        self.assertIn("GameDefaultMap", t)
        self.assertIn("DefaultEngine.ini", t)
        self.assertIn("salas20_archivo_", t)
        for n in ("UnrealEditor", "CrashReportClient"):
            self.assertIn(n, t)
        self.assertNotRegex(t, r"DESKTOP-|\\\\Users\\\\|W:\\\\")


class PruebasMapaIni(unittest.TestCase):
    def test_cambia_solo_las_dos_claves(self):
        nuevo = aplicar_mapas(INI_EJEMPLO, "/Game/Salas20/L_Salas20")
        self.assertIn("EditorStartupMap=/Game/Salas20/L_Salas20", nuevo)
        self.assertIn("GameDefaultMap=/Game/Salas20/L_Salas20", nuevo)
        self.assertIn("SomeOtherKey=KeepMe", nuevo)
        self.assertIn('/Game/Sala/L_Sala', INI_EJEMPLO)
        self.assertNotIn('/Game/Sala/L_Sala', nuevo)
        self.assertIn("r.DefaultFeature.AutoExposure=True", nuevo)
        self.assertIn('+ActiveGameNameRedirects=(OldGameName="TP",NewGameName="/Script/Proyecto")', nuevo)
        # no toca otras secciones
        self.assertTrue(nuevo.startswith("[/Script/Engine.Engine]"))

    def test_crea_seccion_y_claves_si_faltan(self):
        base = "[/Script/Engine.Engine]\nFoo=1\n"
        nuevo = aplicar_mapas(base, "/Game/Salas20/L_Salas20")
        self.assertIn(SECCION, nuevo)
        self.assertIn("EditorStartupMap=/Game/Salas20/L_Salas20", nuevo)
        self.assertIn("GameDefaultMap=/Game/Salas20/L_Salas20", nuevo)
        self.assertIn("Foo=1", nuevo)

    def test_crea_clave_faltante_en_seccion_existente(self):
        base = (
            SECCION + "\n"
            "EditorStartupMap=/Game/Sala/L_Sala\n"
            "GlobalDefaultGameMode=/Script/Foo\n"
        )
        nuevo = aplicar_mapas(base, "/Game/Salas20/L_Salas20")
        self.assertIn("EditorStartupMap=/Game/Salas20/L_Salas20", nuevo)
        self.assertIn("GameDefaultMap=/Game/Salas20/L_Salas20", nuevo)
        self.assertIn("GlobalDefaultGameMode=/Script/Foo", nuevo)
        self.assertNotIn("/Game/Sala/L_Sala", nuevo)

    def test_aplicar_y_revertir_sobre_ini_de_ejemplo(self):
        d = tempfile.mkdtemp(prefix="s20ini_")
        try:
            cfg = os.path.join(d, "Config")
            saved = os.path.join(d, "Saved", "salas20_archivo_19990101_000000")
            os.makedirs(cfg)
            os.makedirs(saved)
            ini = os.path.join(cfg, "DefaultEngine.ini")
            with open(ini, "w", encoding="utf-8", newline="\n") as f:
                f.write(INI_EJEMPLO)
            sha_orig = sha256(ini)
            copia = os.path.join(saved, "DefaultEngine.ini")
            shutil.copy2(ini, copia)
            self.assertEqual(sha256(copia), sha_orig)
            nuevo = aplicar_mapas(leer(ini), "/Game/Salas20/L_Salas20")
            with open(ini, "w", encoding="utf-8", newline="\n") as f:
                f.write(nuevo)
            sha_nuevo = sha256(ini)
            self.assertNotEqual(sha_nuevo, sha_orig)
            self.assertIn("EditorStartupMap=/Game/Salas20/L_Salas20", leer(ini))
            # revertir: restaurar la copia
            shutil.copy2(copia, ini)
            self.assertEqual(sha256(ini), sha_orig)
            self.assertEqual(leer(ini), INI_EJEMPLO)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class PruebasArchivado(unittest.TestCase):
    def _proyecto(self):
        d = tempfile.mkdtemp(prefix="s20arc_")
        for sub in (
            os.path.join("Scripts", "salas20_v2"),
            os.path.join("Scripts", "salas20_v3"),
            os.path.join("Scripts", "salas20_v31"),
            os.path.join("Scripts", "salas20_v32"),
            os.path.join("Scripts", "salas20_v33"),
            os.path.join("Saved", "salas20_bp_backup_19990101_000000"),
            os.path.join("Content", "Python"),
        ):
            os.makedirs(os.path.join(d, sub))
        # v1 con el nombre original
        os.makedirs(os.path.join(d, "Scripts", "salas20"))
        rutas = {
            "v1": os.path.join(d, "Scripts", "salas20", "viejo.txt"),
            "v2": os.path.join(d, "Scripts", "salas20_v2", "a.py"),
            "v3": os.path.join(d, "Scripts", "salas20_v3", "b.py"),
            "v31": os.path.join(d, "Scripts", "salas20_v31", "salas20_runtime.py"),
            "v32": os.path.join(d, "Scripts", "salas20_v32", "salas20_runtime.py"),
            "v33": os.path.join(d, "Scripts", "salas20_v33", "salas20_runtime.py"),
            "bak": os.path.join(d, "Saved", "salas20_bp_backup_19990101_000000", "BP.txt"),
        }
        for k, p in rutas.items():
            with open(p, "w", encoding="utf-8") as f:
                f.write("contenido " + k + "\n")
        sha_v33 = sha256(rutas["v33"])
        sha_v32 = sha256(rutas["v32"])
        return d, rutas, sha_v33

    def test_no_toca_la_version_activa_y_mueve_el_resto(self):
        d, rutas, sha_v33 = self._proyecto()
        try:
            runtime = rutas["v33"]
            cfg = os.path.join(d, "Content", "Python", "salas20_modo.json")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"modo": "PY", "runtime": runtime}, f)
            dest, hashes = archivar(d, mantener="salas20_v33", fecha="20260101_120000")
            # activa intacta
            self.assertTrue(os.path.isfile(runtime))
            self.assertEqual(sha256(runtime), sha_v33)
            self.assertTrue(os.path.isdir(os.path.join(d, "Scripts", "salas20_v33")))
            # antiguas movidas (incluye v32), no borradas
            for nombre in ("salas20", "salas20_v2", "salas20_v3", "salas20_v31", "salas20_v32",
                           "salas20_bp_backup_19990101_000000"):
                self.assertFalse(os.path.exists(os.path.join(d, "Scripts", nombre)) or
                                 os.path.exists(os.path.join(d, "Saved", nombre)))
                self.assertTrue(os.path.isdir(os.path.join(dest, nombre)), nombre)
            rels = [r.replace("\\", "/") for _, r in hashes]
            self.assertTrue(any("salas20_v32" in r and r.endswith("salas20_runtime.py") for r in rels), rels)
            self.assertTrue(any("salas20_v31" in r and r.endswith("salas20_runtime.py") for r in rels), rels)
            self.assertFalse(any("salas20_v33" in r for r in rels))
            # el runtime PY sigue siendo el de v33
            with open(cfg, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["runtime"], runtime)
            self.assertTrue(os.path.isfile(runtime))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_se_niega_si_el_runtime_py_sigue_en_v32(self):
        d, rutas, _ = self._proyecto()
        try:
            cfg = os.path.join(d, "Content", "Python", "salas20_modo.json")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"modo": "PY", "runtime": rutas["v32"]}, f)
            with self.assertRaises(RuntimeError) as ctx:
                plan_archivado(d, mantener="salas20_v33")
            self.assertIn("v32", str(ctx.exception))
            # nada se ha movido
            self.assertTrue(os.path.isdir(os.path.join(d, "Scripts", "salas20_v31")))
            self.assertTrue(os.path.isdir(os.path.join(d, "Scripts", "salas20_v32")))
            self.assertTrue(os.path.isdir(os.path.join(d, "Scripts", "salas20_v33")))
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)

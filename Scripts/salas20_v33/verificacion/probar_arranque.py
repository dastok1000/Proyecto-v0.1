# -*- coding: utf-8 -*-
"""(c) Arranque automático del plan B: bloque marcado en <Proyecto>/Content/Python/init_unreal.py.
Prueba con ficheros reales en un directorio temporal: idempotencia, no pisar un init_unreal.py existente,
quitar el bloque en modo BP, marcas desbalanceadas y EJECUCIÓN del bloque generado."""
import json, os, runpy, shutil, sys, tempfile, types, unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, os.path.join(AQUI, "herramientas"))
sys.dont_write_bytecode = True
import unreal_stub_deidara as u  # noqa: E402

u.instalar()
TMP = {"dir": None}
u.Paths = types.SimpleNamespace(
    project_content_dir=lambda: os.path.join(TMP["dir"], "Content"),
    convert_relative_path_to_full=lambda p: p,
    project_dir=lambda: TMP["dir"])
PATHS_OK = u.Paths
u.log_warning = getattr(u, "log_warning")
os.environ["SALAS20_SOLO_IMPORTAR"] = "1"
G = runpy.run_path(os.path.join(RAIZ, "crear_salas20.py"), run_name="integrador")


def init_path():
    return os.path.join(TMP["dir"], "Content", "Python", "init_unreal.py")


def leer(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


class Pruebas(unittest.TestCase):
    def setUp(self):
        TMP["dir"] = tempfile.mkdtemp(prefix="s20_")
        os.makedirs(os.path.join(TMP["dir"], "Content", "Salas20"))
        self.runtime = os.path.join(TMP["dir"], "runtime_falso.py")
        with open(self.runtime, "w") as f:
            f.write("import builtins\nbuiltins._s20_prueba = getattr(builtins, '_s20_prueba', 0) + 1\n")
        del u.LOG[:]

    def tearDown(self):
        shutil.rmtree(TMP["dir"], ignore_errors=True)

    def test_crea_idempotente(self):
        G["instalar_arranque"](self.runtime)
        a = leer(init_path())
        G["instalar_arranque"](self.runtime)
        self.assertEqual(a, leer(init_path()))
        self.assertEqual(a.count(G["MARCA_INI"]), 1)
        with open(os.path.join(TMP["dir"], "Content", "Python", "salas20_modo.json")) as f:
            cfg = json.load(f)
        self.assertEqual(cfg, {"modo": "PY", "runtime": self.runtime})

    def test_no_pisa_init_existente(self):
        os.makedirs(os.path.dirname(init_path()))
        propio = "import unreal\nprint('mio')\n"
        with open(init_path(), "w") as f:
            f.write(propio)
        G["instalar_arranque"](self.runtime); G["instalar_arranque"](self.runtime)
        t = leer(init_path())
        self.assertTrue(t.startswith(propio))
        self.assertEqual(t.count(G["MARCA_INI"]), 1)
        G["quitar_arranque"]()
        self.assertEqual(leer(init_path()).strip(), propio.strip())          # solo desaparece el bloque

    def test_modo_bp_quita_bloque_y_borra_fichero_si_solo_era_el_bloque(self):
        G["instalar_arranque"](self.runtime)
        G["quitar_arranque"]()
        self.assertFalse(os.path.exists(init_path()))
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(init_path()), "salas20_modo.json")))
        G["quitar_arranque"]()                                               # sin nada que quitar: no falla

    def test_marcas_desbalanceadas_no_se_toca(self):
        os.makedirs(os.path.dirname(init_path()))
        raro = "x = 1\n" + G["MARCA_INI"] + "\n# sin fin\n"
        with open(init_path(), "w") as f:
            f.write(raro)
        self.assertFalse(G["instalar_arranque"](self.runtime))
        self.assertEqual(leer(init_path()), raro)
        self.assertTrue([m for t, m in u.LOG if t == "warning" and "init_unreal.py" in m])
        self.assertFalse([m for t, m in u.LOG if t == "error"])

    def test_el_bloque_cargado_arranca_el_runtime(self):
        import builtins
        builtins._s20_prueba = 0
        G["instalar_arranque"](self.runtime)
        runpy.run_path(init_path(), run_name="init_unreal")
        self.assertEqual(builtins._s20_prueba, 1)

    def test_el_bloque_no_arranca_si_no_hay_salas20_o_modo_bp(self):
        import builtins
        builtins._s20_prueba = 0
        G["instalar_arranque"](self.runtime)
        runpy.run_path(init_path(), run_name="init_unreal")
        self.assertEqual(builtins._s20_prueba, 1)
        cfg = os.path.join(os.path.dirname(init_path()), "salas20_modo.json")
        with open(cfg, "w") as f:
            json.dump({"modo": "BP", "runtime": self.runtime}, f)
        runpy.run_path(init_path(), run_name="init_unreal")
        self.assertEqual(builtins._s20_prueba, 1)                            # modo BP: no carga
        with open(cfg, "w") as f:
            json.dump({"modo": "PY", "runtime": self.runtime}, f)
        shutil.rmtree(os.path.join(TMP["dir"], "Content", "Salas20"))
        runpy.run_path(init_path(), run_name="init_unreal")
        self.assertEqual(builtins._s20_prueba, 1)                            # sin Content/Salas20: no carga

    def test_el_bloque_solo_avisa_si_falla(self):
        G["instalar_arranque"](self.runtime)
        sys.modules["unreal"].Paths = types.SimpleNamespace(
            project_content_dir=lambda: (_ for _ in ()).throw(RuntimeError("x")),
            convert_relative_path_to_full=lambda p: p)
        try:
            runpy.run_path(init_path(), run_name="init_unreal")              # no debe lanzar
        finally:
            u.Paths = PATHS_OK
        self.assertFalse([m for t, m in u.LOG if t == "error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

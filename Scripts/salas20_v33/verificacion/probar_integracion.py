#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pruebas locales (sin Unreal) del integrador crear_salas20.py con el stub de Deidara ampliado.
Comprueba: 281 actores de Deidara + extras, tags del contrato, idempotencia, L_Sala intacta,
visuales ocultos con tags propios, PostProcessVolume manual, colocación opcional del BP.
No demuestra que funcione en el editor real. Uso:  python3 probar_integracion.py
"""
import math
import os
import runpy
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, os.path.join(AQUI, "herramientas"))
sys.dont_write_bytecode = True
import unreal_stub_deidara as u  # noqa: E402

u.instalar()


# --- ampliaciones del stub para lo que usa el integrador ---
class _Ajustes(object):
    def __init__(self):
        self.p = {}

    def set_editor_property(self, k, v):
        self.p[k] = v


class PostProcessVolume(u.Actor):
    def __init__(self, loc, rot):
        u.Actor.__init__(self, loc, rot)
        self.settings = _Ajustes()
        self.props = {}

    def set_editor_property(self, k, v):
        if k == "tags":
            self.tags = list(v)
        else:
            self.props[k] = v

    def get_editor_property(self, k):
        return self.settings if k == "settings" else self.props[k]


class BPGestor(u.Actor):
    def __init__(self, *a, **k):
        u.Actor.__init__(self, *a, **k)
        self.props = {}

    def set_editor_property(self, k, v):
        if k == "tags":
            self.tags = list(v)
        else:
            self.props[k] = v

    def get_editor_property(self, k):
        return self.props[k]


class BPPortal(u.StaticMeshActor):
    pass


import tempfile as _tf
_PYDIR = {"d": _tf.mkdtemp(prefix="s20i_")}
u.Paths = type("P", (), {"project_content_dir": staticmethod(lambda: os.path.join(_PYDIR["d"], "Content")),
                         "convert_relative_path_to_full": staticmethod(lambda p: p),
                         "project_dir": staticmethod(lambda: _PYDIR["d"])})
u.Actor.static_class = staticmethod(lambda: "clase")
GUARDADOS = []
u.EditorAssetSubsystem.save_directory = lambda self, d, *a: GUARDADOS.append(("dir", d)) or True
u.EditorAssetSubsystem.save_asset = lambda self, r, *a: GUARDADOS.append(("asset", r)) or True
u.EditorLoadingAndSavingUtils = type("ELSU", (), {"save_dirty_packages": staticmethod(
    lambda *a: GUARDADOS.append(("dirty", a)) or True)})
u.StaticMeshComponent.set_collision_profile_name = lambda self, n: setattr(self, "perfil", n)
# Deliberadamente NO se añade un setter de generate_overlap_events: en UE 5.8 no existe;
# el integrador debe usar set_editor_property('generate_overlap_events', True).


u.PostProcessVolume = PostProcessVolume
u.AutoExposureMethod = u._Enum()
u.Actor.get_actor_location = lambda self: self.location
u.EditorAssetSubsystem.load_blueprint_class = lambda self, ruta: (
    BPGestor if "BP_GestorSalas" in ruta else BPPortal if "BP_Portal" in ruta else None)


def _api_bp_falsa():
    """Inyecta en el stub la API falsa de Blueprints (verificacion/probar_bp_falso.py)."""
    import probar_bp_falso as F
    f = F.hacer_unreal()
    for nombre in ("BlueprintGraphEditor", "BlueprintEditorLibrary", "BlueprintGraphPin", "K2Node",
                   "RandomStream", "AssetRegistryHelpers", "SoftObjectPath"):
        setattr(u, nombre, getattr(f, nombre))
    u.Vector2D = f.Vector2D
    u.IntPoint = f.IntPoint

    def crear(ruta, padre):
        a = u._Asset(ruta.rsplit("/", 1)[-1])
        a.ruta = ruta
        u.ESTADO.assets[ruta] = a
        return a
    u.BlueprintEditorLibrary.create_blueprint_asset_with_parent = staticmethod(crear)
    return f


def _quitar_api_bp():
    for nombre in ("BlueprintGraphEditor", "BlueprintEditorLibrary", "BlueprintGraphPin", "K2Node",
                   "RandomStream"):
        if hasattr(u, nombre):
            delattr(u, nombre)


def ejecutar(con_bp=False, modo=""):
    os.environ["SALAS20_MODO"] = modo
    (_api_bp_falsa if con_bp else _quitar_api_bp)()
    u.ESTADO.reiniciar(mapa_inicial="/Game/Sala/L_Sala", mapas={"/Game/Sala/L_Sala": []})
    u.ESTADO.mapas["/Game/Sala/L_Sala"].append(u.StaticMeshActor((0, 0, 0), None))
    u.ESTADO.mapas["/Game/Sala/L_Sala"][0].tags = [u.Name("Salas20Gen")]     # trampa: no debe borrarse
    if con_bp:
        u.ESTADO.assets["/Game/Salas20/Blueprints/BP_GestorSalas"] = u._Asset("BP_GestorSalas")
    os.environ.pop("SALAS20_SOLO_IMPORTAR", None)
    runpy.run_path(os.path.join(RAIZ, "crear_salas20.py"), run_name="integrador")
    return u.ESTADO.mapas["/Game/Salas20/L_Salas20"]


def tags(a):
    return [str(t) for t in a.tags]


class Pruebas(unittest.TestCase):
    def test_actores_y_tags(self):
        actores = ejecutar()
        gen = [a for a in actores if "Salas20Gen" in tags(a)]
        self.assertEqual(len(gen), len(actores))                       # TODO lleva Salas20Gen
        pps = [a for a in actores if "PuntoPortal" in tags(a)]
        pes = [a for a in actores if any(t.startswith("Entrada_") for t in tags(a))]
        vis = [a for a in actores if "PortalVisual" in tags(a)]
        ppv = [a for a in actores if isinstance(a, PostProcessVolume)]
        self.assertEqual((len(pps), len(pes), len(vis), len(ppv)), (100, 20, 400, 1))
        self.assertEqual(len(actores), 281 + 400 + 1)
        for a in pps:                                                   # contrato: PuntoPortal, Sala_i, K_k
            self.assertTrue(any(t.startswith("Sala_") for t in tags(a)))
            self.assertTrue(any(t.startswith("K_") for t in tags(a)))
        # Sala_i solo en los PP (no en los visuales ni en la geometría)
        self.assertEqual(sum(1 for a in actores if any(t.startswith("Sala_") for t in tags(a))), 100)
        for a in vis:
            self.assertTrue(a.oculto)                                   # ocultos en juego
            self.assertFalse(a.get_component_by_class(u.StaticMeshComponent).colision)
            self.assertTrue(any(t.startswith("VSala_") for t in tags(a)))
            self.assertTrue(any(t.startswith("VK_") for t in tags(a)))

    def test_exposicion_manual(self):
        actores = ejecutar()
        ppv = [a for a in actores if isinstance(a, PostProcessVolume)][0]
        self.assertIs(ppv.props.get("unbound"), True)
        s = ppv.settings.p
        self.assertEqual(s["auto_exposure_method"], "AEM_MANUAL")
        self.assertTrue(s["override_auto_exposure_method"])
        self.assertEqual(s["camera_iso"], 800.0)
        self.assertEqual(s["camera_shutter_speed"], 60.0)
        self.assertEqual(s["auto_exposure_bias"], 0.5)

    def test_idempotente(self):
        a1 = ejecutar()
        n1 = len(a1)
        # segunda ejecución sobre el mismo «disco»
        os.environ.pop("SALAS20_SOLO_IMPORTAR", None)
        runpy.run_path(os.path.join(RAIZ, "crear_salas20.py"), run_name="integrador")
        n2 = len(u.ESTADO.mapas["/Game/Salas20/L_Salas20"])
        runpy.run_path(os.path.join(RAIZ, "crear_salas20.py"), run_name="integrador")
        n3 = len(u.ESTADO.mapas["/Game/Salas20/L_Salas20"])
        self.assertEqual((n1, n2, n3), (682, 682, 682))

    def test_l_sala_intacta(self):
        ejecutar()
        self.assertEqual(len(u.ESTADO.mapas["/Game/Sala/L_Sala"]), 1)   # el actor trampa sigue
        for op, ruta in u.LLAMADAS:
            if op in ("load_level", "new_level", "save_current_level", "delete_asset", "create_asset"):
                self.assertFalse(str(ruta).startswith("/Game/Sala/"), (op, ruta))

    def test_plan_b_sin_api(self):
        actores = ejecutar(con_bp=False)
        self.assertFalse(any(isinstance(a, BPGestor) for a in actores))
        self.assertEqual(len([a for a in actores if "PortalVisual" in tags(a)]), 400)

    def test_plan_a_con_api(self):
        actores = ejecutar(con_bp=True)
        g = [a for a in actores if isinstance(a, BPGestor)]
        self.assertEqual(len(g), 1)
        self.assertIn("GestorSalas", tags(g[0]))
        portales = [a for a in actores if isinstance(a, BPPortal)]
        self.assertEqual(len(portales), 100)
        self.assertEqual(len([a for a in actores if "PortalVisual" in tags(a)]), 0)   # sin visuales PY
        self.assertEqual([len(g[0].props[k]) for k in ("entradas", "portales", "nombres", "hexes")],
                         [20, 100, 20, 20])
        self.assertEqual(g[0].props["nombres"][0], "verde salvia")
        self.assertEqual(g[0].props["hexes"][0], "#80AF88")
        self.assertEqual(g[0].props["hexes"][10], "#C1675C")  # terracota
        for a in portales:
            self.assertTrue(a.oculto)
            self.assertIn("Salas20Gen", tags(a))
            self.assertFalse(any(t.startswith("Sala_") for t in tags(a)))     # Sala_i solo en los PP
            comp = a.get_component_by_class(u.StaticMeshComponent)
            self.assertEqual(comp.perfil, "OverlapAllDynamic")
            self.assertIs(comp.props.get("generate_overlap_events"), True)
            self.assertFalse(hasattr(comp, "set_generate_overlap_events"))

    def test_plan_a_con_bp_roto_usa_nombre_nuevo(self):
        """Si BP_Portal/BP_GestorSalas existen sin GeneratedClass, no se cargan y el nivel
        referencia los de nombre nuevo (_v31)."""
        import probar_bp_falso as F
        import bp_salas20 as bp
        os.environ["SALAS20_MODO"] = ""
        os.environ.pop("SALAS20_SOLO_IMPORTAR", None)
        u.ESTADO.reiniciar(mapa_inicial="/Game/Sala/L_Sala", mapas={"/Game/Sala/L_Sala": []})
        u.ESTADO.mapas["/Game/Sala/L_Sala"].append(u.StaticMeshActor((0, 0, 0), None))
        u.ESTADO.assets["/Game/Salas20/Blueprints/BP_Portal"] = u._Asset("BP_Portal")
        u.ESTADO.assets["/Game/Salas20/Blueprints/BP_GestorSalas"] = u._Asset("BP_GestorSalas")
        _api_bp_falsa()
        F.marcar_sin_generated("/Game/Salas20/Blueprints/BP_Portal",
                               "/Game/Salas20/Blueprints/BP_GestorSalas")
        runpy.run_path(os.path.join(RAIZ, "crear_salas20.py"), run_name="integrador")
        r = bp.rutas_usadas()
        self.assertEqual(r["portal"], "/Game/Salas20/Blueprints/BP_Portal_v31")
        self.assertEqual(r["gestor"], "/Game/Salas20/Blueprints/BP_GestorSalas_v31")
        self.assertNotIn("/Game/Salas20/Blueprints/BP_Portal", bp.CARGAS)
        self.assertNotIn("/Game/Salas20/Blueprints/BP_GestorSalas", bp.CARGAS)
        actores = u.ESTADO.mapas["/Game/Salas20/L_Salas20"]
        self.assertEqual(len([a for a in actores if isinstance(a, BPGestor)]), 1)
        self.assertEqual(len([a for a in actores if isinstance(a, BPPortal)]), 100)

    def test_guarda_solo_salas20(self):
        del GUARDADOS[:]
        ejecutar(con_bp=True)
        self.assertIn(("dir", "/Game/Salas20/Materiales"), GUARDADOS)
        self.assertFalse(any(g == ("dir", "/Game/Salas20") for g in GUARDADOS))
        self.assertFalse(any(g[0] == "dirty" for g in GUARDADOS))
        # solo se guardan los BP que han compilado bien (portal y gestor), nunca una sonda
        assets = [g[1] for g in GUARDADOS if g[0] == "asset"]
        self.assertTrue(any("BP_Portal" in r for r in assets), assets)
        self.assertTrue(any("BP_GestorSalas" in r for r in assets), assets)
        self.assertFalse(any("Sonda" in r for r in assets), assets)

    def test_entrada_none_aborta_plan_a(self):
        orig = u.Actor.get_actor_location
        try:
            # quita la etiqueta Entrada_7 tras generar: simulamos que falta un PE
            import builtins
            real = u.EditorActorSubsystem.get_all_level_actors
            def sin_pe7(self):
                res = real(self)
                for a in res:
                    if "Entrada_7" in tags(a):
                        a.tags = [x for x in a.tags if str(x) != "Entrada_7"]
                return res
            u.EditorActorSubsystem.get_all_level_actors = sin_pe7
            actores = ejecutar(con_bp=True)
        finally:
            u.EditorActorSubsystem.get_all_level_actors = real
            u.Actor.get_actor_location = orig
        self.assertFalse(any(isinstance(a, BPGestor) for a in actores))
        self.assertFalse(any(isinstance(a, BPPortal) for a in actores))       # se deshizo la colocación
        errores = [m for t_, m in u.LOG if t_ == "error"]
        self.assertTrue(any("Entradas[7]" in m for m in errores), errores)

    def test_reejecucion_py_luego_bp_luego_py(self):
        """2ª ejecución en el PC: L_Salas20 guardado en modo PY (400 visuales, sin BP) -> ahora BP -> otra vez PY."""
        a = ejecutar(con_bp=False)
        self.assertEqual(len(a), 682)
        def otra(con_bp):
            os.environ.pop("SALAS20_SOLO_IMPORTAR", None)
            os.environ["SALAS20_MODO"] = ""
            (_api_bp_falsa if con_bp else _quitar_api_bp)()
            runpy.run_path(os.path.join(RAIZ, "crear_salas20.py"), run_name="integrador")
            return u.ESTADO.mapas["/Game/Salas20/L_Salas20"]
        b = otra(True)
        self.assertEqual(len([x for x in b if "PortalVisual" in tags(x)]), 0)       # visuales PY limpiados
        self.assertEqual(len([x for x in b if isinstance(x, BPPortal)]), 100)
        self.assertEqual(len([x for x in b if isinstance(x, BPGestor)]), 1)
        self.assertEqual(len(b), 281 + 1 + 100 + 1)
        c = otra(False)
        self.assertEqual(len([x for x in c if isinstance(x, (BPPortal, BPGestor))]), 0)   # BP limpiados
        self.assertEqual(len(c), 682)
        for x in b + c:
            self.assertIn("Salas20Gen", tags(x))

    def test_arranque_automatico_solo_en_modo_py(self):
        init = os.path.join(_PYDIR["d"], "Content", "Python", "init_unreal.py")
        ejecutar(con_bp=False)                                   # plan B -> instala el bloque
        self.assertTrue(os.path.isfile(init))
        with open(init, encoding="utf-8") as f:
            self.assertIn("SALAS20 AUTOARRANQUE", f.read())
        ejecutar(con_bp=True)                                    # plan A OK -> lo quita
        self.assertFalse(os.path.exists(init))
        ejecutar(con_bp=False)
        self.assertTrue(os.path.isfile(init))

    def test_modo_forzado_py(self):
        actores = ejecutar(con_bp=True, modo="PY")
        self.assertFalse(any(isinstance(a, BPGestor) for a in actores))
        self.assertEqual(len([a for a in actores if "PortalVisual" in tags(a)]), 400)

    def test_visual_junto_al_pp(self):
        actores = ejecutar()
        pp = {}
        for a in actores:
            if "PuntoPortal" in tags(a):
                i = int([t for t in tags(a) if t.startswith("Sala_")][0][5:])
                k = int([t for t in tags(a) if t.startswith("K_")][0][2:])
                pp[(i, k)] = a.location
        for a in actores:
            if "PortalVisual" in tags(a):
                i = int([t for t in tags(a) if t.startswith("VSala_")][0][6:])
                k = int([t for t in tags(a) if t.startswith("VK_")][0][3:])
                l = pp[(i, k)]
                d = math.hypot(a.location.x - l.x, a.location.y - l.y)
                self.assertLessEqual(d, 70.0)                           # a lo sumo a media anchura del marco


    def test_solape_por_set_editor_property(self):
        """El stub no tiene setter de generate_overlap_events; la colocacion del plan A
        debe usar set_editor_property y no dejar aviso de AttributeError."""
        self.assertFalse(hasattr(u.StaticMeshComponent, "set_generate_overlap_events"))
        with open(os.path.join(RAIZ, "crear_salas20.py"), encoding="utf-8") as _f:
            src = _f.read()
        self.assertNotIn(".set_generate_overlap_events(", src)
        self.assertIn("asignar(comp, \"generate_overlap_events\", True)", src)
        actores = ejecutar(con_bp=True)
        portales = [a for a in actores if isinstance(a, BPPortal)]
        self.assertEqual(len(portales), 100)
        for a in portales:
            comp = a.get_component_by_class(u.StaticMeshComponent)
            self.assertIs(comp.props.get("generate_overlap_events"), True)
            self.assertEqual(comp.perfil, "OverlapAllDynamic")
        avisos = [m for t_, m in u.LOG if t_ in ("warning", "aviso", "error") or "AVISO" in str(m)]
        # u.LOG guarda ("warning", msg) / ("error", msg) / ("log", msg)
        malos = [m for t_, m in u.LOG if "Plan A" in str(m) and "AttributeError" in str(m)]
        self.assertEqual(malos, [])
        # asignar cae en set_editor_property si no hay setter
        os.environ["SALAS20_SOLO_IMPORTAR"] = "1"
        try:
            g = runpy.run_path(os.path.join(RAIZ, "crear_salas20.py"), run_name="int_asig")
        finally:
            os.environ.pop("SALAS20_SOLO_IMPORTAR", None)

        class SoloEditor(object):
            def __init__(self):
                self.p = {}
            def set_editor_property(self, k, v):
                self.p[k] = v
        obj = SoloEditor()
        via = g["asignar"](obj, "generate_overlap_events", True)
        self.assertEqual(via, "editor")
        self.assertIs(obj.p["generate_overlap_events"], True)
        # y si tampoco hay set_editor_property, setattr
        class SoloAttr(object):
            pass
        b = SoloAttr()
        self.assertEqual(g["asignar"](b, "collision_enabled", "QUERY_ONLY", setter="set_collision_enabled"), "attr")
        self.assertEqual(b.collision_enabled, "QUERY_ONLY")

    def test_luz_reforzada(self):
        actores = ejecutar()
        luces = [a for a in actores if "Luz" in tags(a)]
        self.assertEqual(len(luces), 20)
        for a in luces:
            comp = a.get_component_by_class(u.LocalLightComponent)
            self.assertEqual(comp.props.get("intensity"), 16000.0)
            self.assertEqual(comp.props.get("attenuation_radius"), 900.0)
            self.assertEqual(comp.props.get("intensity_units"), "LUMENS")


if __name__ == "__main__":
    unittest.main(verbosity=2)

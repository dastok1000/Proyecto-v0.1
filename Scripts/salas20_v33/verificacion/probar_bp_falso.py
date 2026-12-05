# -*- coding: utf-8 -*-
"""Prueba de PYTHON (no de Unreal) del constructor del plan A con un 'unreal' falso permisivo.
Detecta errores de programación en bp_salas20.py (nombres, orden, exec duplicado, exec sin conectar).
NO demuestra que la API real de UE 5.8 acepte los nombres de nodos/pines."""
import os, sys, types, unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import bp_salas20 as B

EXEC_OUT = {"then", "else", "loopbody", "completed"}
# Simulación del fallo real del PC («Failed to set default value 20 on A»): los operadores son comodín y
# no aceptan literal hasta tener un pin conectado (MODO_LIT="conectar") o nunca (MODO_LIT="nunca").
MODO_LIT = ["libre"]
BPS = {}
REGISTRY = {}  # ruta de paquete -> dict de tags o None (dato inválido)
EXEC_IN = {"execute"}


class Pin:
    def __init__(self, nodo, nombre, salida):
        self.nodo, self.nombre, self.salida, self.enlaces, self.valor = nodo, nombre, salida, [], None
    def is_valid(self): return True
    def get_pin_name(self): return self.nombre
    def set_pin_value(self, v):
        if getattr(self.nodo, "wild", False) and MODO_LIT[0] != "libre":
            conectado = any(p.enlaces for p in self.nodo.pins_in.values() if p is not self and p.nombre.lower() != "execute")
            if MODO_LIT[0] == "nunca" or not conectado:
                return False
        self.valor = v; return True
    def try_create_connection(self, otro):
        assert self.salida != otro.salida, "conexion salida-salida: %s.%s -> %s.%s" % (
            self.nodo.titulo, self.nombre, otro.nodo.titulo, otro.nombre)
        a, b = (self, otro) if self.salida else (otro, self)
        if a.nombre.lower() in EXEC_OUT:
            assert not a.enlaces, "exec de salida duplicado: %s.%s" % (a.nodo.titulo, a.nombre)
        a.enlaces.append(b); b.enlaces.append(a); return True


class Nodo:
    def __init__(self, titulo, ent=(), sal=()):
        self.titulo, self.pins_in, self.pins_out = titulo, {}, {}
        for n in ent: self.pins_in[n.lower()] = Pin(self, n, False)
        for n in sal: self.pins_out[n.lower()] = Pin(self, n, True)
    def _p(self, d, n, nuevo, salida):
        k = str(n).lower()
        if k not in d: d[k] = Pin(self, n, salida)
        return d[k]
    def find_input_pin(self, n, *a): return self._p(self.pins_in, n, True, False)
    def find_output_pin(self, n, *a): return self._p(self.pins_out, n, True, True)
    def find_execute_pin(self): return self.find_input_pin("execute")
    def find_then_pin(self): return self.find_output_pin("then")
    def find_result_pin(self): return self.find_output_pin("ReturnValue")
    def find_self_pin(self): return self.find_input_pin("self")
    def list_input_pins(self): return list(self.pins_in.values())
    def list_output_pins(self): return list(self.pins_out.values())
    def get_node_title(self): return self.titulo
    def set_node_pos(self, p): pass


class Editor:
    def __init__(self): self.nodos = []
    def _n(self, t, *a, **k):
        n = Nodo(t, *a, **k); self.nodos.append(n); return n
    def add_call_function_node(self, ruta):
        n = self._n(ruta)
        n.wild = ruta.rsplit(".", 1)[-1] in ("EqualEqual_IntInt", "Subtract_IntInt", "Add_IntInt",
                                              "Multiply_IntInt", "Percent_IntInt")
        if ruta.rsplit(".", 1)[-1] in ("PrintString", "Array_Clear", "Array_Add", "Array_Swap",
                                       "K2_TeleportTo", "SetActorHiddenInGame", "Delay", "SetMaterial",
                                       "SetRandomStreamSeed"):
            n.find_execute_pin(); n.find_then_pin()
        return n
    def create_node_from_name(self, nombre, pos, ctx):
        n = self._n("accion:" + nombre); n.find_execute_pin(); n.find_then_pin(); return n
    def add_branch_node(self):
        n = self._n("Branch"); n.find_execute_pin(); n.find_output_pin("then"); n.find_output_pin("else"); return n
    def add_macro_node(self, r):
        n = self._n("ForLoop"); n.find_execute_pin()
        for p in ("LoopBody", "Index", "Completed"): n.find_output_pin(p)
        return n
    def add_get_member_variable_node(self, v, c=""): return self._n("Get " + v)
    def add_set_member_variable_node(self, v, c=""):
        n = self._n("Set " + v); n.find_execute_pin(); n.find_then_pin(); return n
    def add_member_variable(self, n, t, v=""): return True
    def remove_nodes(self, ns):
        for n in ns:
            for p in list(n.pins_in.values()) + list(n.pins_out.values()):
                for o in p.enlaces: o.enlaces.remove(p)
            self.nodos.remove(n)
    def list_nodes_with_errors(self): return []
    def list_all_nodes(self): return list(self.nodos)
    def remove_member_variable(self, n): return True


EVENTOS = {}


def marcar_sano(*rutas):
    for r in rutas:
        REGISTRY[r] = {"GeneratedClass": r + "." + r.rsplit("/", 1)[-1] + "_C",
                       "ParentClass": "/Script/Engine.Actor"}


def marcar_sin_generated(*rutas):
    for r in rutas:
        REGISTRY[r] = {"ParentClass": "/Script/Engine.Actor"}   # existe, pero sin GeneratedClass


class AssetData:
    def __init__(self, tags=None, cls="Blueprint", valid=True):
        self.tags, self.asset_class, self.asset_class_path, self._valid = tags or {}, cls, cls, valid
    def is_valid(self):
        return self._valid
    def get_tag_value(self, n):
        return self.tags[n] if n in self.tags else None


class AR:
    def scan_paths_synchronous(self, p, f=False):
        pass
    def wait_for_completion(self):
        pass
    def _dato(self, ruta):
        pkg = str(ruta).split(".")[0]
        if pkg not in REGISTRY:
            return AssetData(valid=False)
        tags = REGISTRY[pkg]
        if tags is None:
            return AssetData(valid=False)
        return AssetData(tags=tags, valid=True)
    def get_asset_by_object_path(self, object_path, include_only_on_disk_assets=False):
        return self._dato(object_path)
    def k2_get_asset_by_object_path(self, object_path, include_only_on_disk_assets=False, skip_ar_filtered_assets=True):
        return self._dato(object_path)
    def get_assets_by_package_name(self, package_name, include_only_on_disk_assets=False, skip_ar_filtered_assets=True):
        d = self._dato(package_name)
        return [d] if d.is_valid() else []


class ARH:
    @staticmethod
    def get_asset_registry():
        return AR()
    @staticmethod
    def get_tag_value(dato, n):
        return dato.get_tag_value(n)
    @staticmethod
    def get_asset(dato):
        raise AssertionError("AssetRegistryHelpers.get_asset carga el paquete: no usarlo al comprobar salud")


def hacer_unreal(falla_en=None):
    BPS.clear(); REGISTRY.clear(); MODO_LIT[0] = "libre"; B.ESTRATEGIA_LIT[0] = "directo"; B.ESTRATEGIA_ARRAY[0] = "fn"
    B.RUTA_SONDA = B.RUTA_SONDA_TEMP
    u = types.SimpleNamespace()
    editores = {}
    class BGE:
        add_call_function_node = add_branch_node = add_macro_node = add_member_variable = True
        add_get_member_variable_node = add_set_member_variable_node = get_graph_editor = True
        list_nodes_with_errors = remove_nodes = list_all_nodes = remove_member_variable = True
        create_node_from_name = True
        @staticmethod
        def get_graph_editor(g): return editores.setdefault(id(g), Editor())
    class BEL:
        @staticmethod
        def create_blueprint_asset_with_parent(ruta, padre):
            bp = types.SimpleNamespace(ruta=ruta, nombre=ruta.rsplit("/", 1)[-1]); BPS[ruta] = bp; return bp
        @staticmethod
        def find_event_graph(bp): return bp
        @staticmethod
        def add_event_override(bp, nombre, pos):
            ed = editores.setdefault(id(bp), Editor())
            n = Nodo(nombre, (), ("then", "OtherActor")); ed.nodos.append(n); EVENTOS[nombre] = n; return n
        compile_blueprint = staticmethod(lambda bp: True)
        get_basic_type_by_name = staticmethod(lambda n: n)
        get_array_type = staticmethod(lambda t: "arr_" + str(t))
        get_object_reference_type = staticmethod(lambda c: "obj")
        get_struct_type = staticmethod(lambda s: "struct")
        set_blueprint_variable_instance_editable = staticmethod(lambda *a: None)
        generated_class = staticmethod(lambda bp: "clase")
    u.BlueprintGraphEditor, u.BlueprintEditorLibrary = BGE, BEL
    class BGP:
        try_create_connection = set_pin_value = is_valid = True
    class K2:
        find_execute_pin = find_then_pin = find_input_pin = find_output_pin = True
        list_input_pins = list_output_pins = True
    class RS:
        @staticmethod
        def static_struct(): return "s"
    class Act:
        @staticmethod
        def static_class(): return "c"
    u.BlueprintGraphPin, u.K2Node, u.RandomStream, u.Actor, u.StaticMeshActor = BGP, K2, RS, Act, Act
    u.Vector2D = lambda x, y: (x, y)
    u.IntPoint = lambda x, y: (x, y)
    u.SoftObjectPath = lambda p: p
    u.AssetRegistryHelpers = ARH
    u._editores = editores
    return u


class Assets:
    def __init__(self): self.existe = set(); self.borrados = []; self.cargas = []
    def does_asset_exist(self, r): return r in self.existe or r in BPS
    def delete_asset(self, r): self.borrados.append(r); self.existe.discard(r); return True
    def save_loaded_asset(self, a): self.existe.add(a.ruta); return True
    def load_asset(self, r):
        self.cargas.append(r)
        return BPS.setdefault(r, types.SimpleNamespace(ruta=r, nombre=r.rsplit("/", 1)[-1]))


class Pruebas(unittest.TestCase):
    def test_construye_y_enlaza(self):
        u = hacer_unreal(); av = []
        ok, motivo = B.construir(u, Assets(), lambda m: None, av.append)
        self.assertTrue(ok, motivo)
        self.assertEqual(av, [])
        for ed in u._editores.values():
            for n in ed.nodos:
                if n.pins_in.get("execute") is not None:
                    self.assertTrue(n.pins_in["execute"].enlaces, "exec sin conectar en %s" % n.titulo)
        # arboles de datos: ningun pin de entrada con enlace de datos a mas de una fuente
        for ed in u._editores.values():
            for n in ed.nodos:
                for p in n.pins_in.values():
                    self.assertLessEqual(len([e for e in p.enlaces if e.nombre.lower() not in EXEC_OUT]), 1
                                         if p.nombre.lower() != "execute" else 99)

    def test_hud_bp_tiene_baldosa_hex_y_sala_x_de_5(self):
        """El grafo del plan A pinta «SALA ACTUAL: … (sala X de 5)» y «BALDOSA: color #hex»."""
        u = hacer_unreal(); av = []
        ok, motivo = B.construir(u, Assets(), lambda m: None, av.append)
        self.assertTrue(ok, motivo)
        vals = []
        claves = []
        colores = []
        for ed in u._editores.values():
            for n in ed.nodos:
                for nombre, pin in n.pins_in.items():
                    if pin.valor is None:
                        continue
                    v = str(pin.valor)
                    vals.append(v)
                    if nombre.lower() in ("key",):
                        claves.append(v)
                    if nombre.lower().replace(" ", "") in ("textcolor",):
                        colores.append(v)
        texto = " | ".join(vals)
        self.assertIn("SALA ACTUAL: ", texto)
        self.assertIn(" (sala ", texto)
        self.assertIn(" de 5)", texto)
        self.assertIn("BALDOSA: ", texto)
        self.assertIn("S20EVT hud baldosa=", texto)
        self.assertIn("Salas20Sala", claves)
        self.assertIn("Salas20Color", claves)
        self.assertTrue(any("0.850000" in c for c in colores), colores)  # amarillo BALDOSA
        # variables nuevas
        self.assertIn("Hexes", B.VARS_GESTOR)
        self.assertIn("HexDestino", B.VARS_PORTAL)
        self.assertIn("PosicionDestino", B.VARS_PORTAL)

    def test_api_ausente_devuelve_motivo(self):
        u = hacer_unreal(); del u.BlueprintGraphEditor
        ok, motivo = B.construir(u, Assets(), lambda m: None, lambda m: None)
        self.assertFalse(ok); self.assertIn("BlueprintGraphEditor", motivo)

    def test_conexion_rechazada_borra_assets(self):
        u = hacer_unreal(); a = Assets()
        orig = Pin.try_create_connection
        Pin.try_create_connection = lambda self, o: False
        try:
            ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        finally:
            Pin.try_create_connection = orig
        self.assertFalse(ok); self.assertIn("conectar", motivo)

    def test_bloque_opcional_se_deshace(self):
        u = hacer_unreal(); av = []
        orig = B.Grafo.fn
        def fn(self, rutas, ajustes=None, sobre=None):
            if rutas == "/Script/Engine.KismetSystemLibrary.Delay":
                raise B.PlanANoDisponible("sin Delay")
            return orig(self, rutas, ajustes, sobre)
        B.Grafo.fn = fn
        try:
            ok, motivo = B.construir(u, Assets(), lambda m: None, av.append)
        finally:
            B.Grafo.fn = orig
        self.assertTrue(ok, motivo)
        self.assertTrue(any("cooldown" in m for m in av))


class PruebasPrevia(unittest.TestCase):
    def test_todas_las_rutas_usadas_estan_en_la_lista_previa(self):
        u = hacer_unreal(); usadas = set()
        orig = Editor.add_call_function_node
        def espia(self, r):
            usadas.add(r); return orig(self, r)
        Editor.add_call_function_node = espia
        try:
            ok, motivo = B.construir(u, Assets(), lambda m: None, lambda m: None)
        finally:
            Editor.add_call_function_node = orig
        self.assertTrue(ok, motivo)
        self.assertEqual(usadas - set(B.FUNCIONES) - set(B.FUNCIONES_ARRAY), set())
        self.assertNotIn(B.MAT + "Equal_IntInt", usadas)
        self.assertIn(B.MAT + "EqualEqual_IntInt", usadas)

    def test_lista_todas_las_que_faltan_y_no_crea_bp(self):
        u = hacer_unreal(); a = Assets(); creados = []
        malas = {B.MAT + "EqualEqual_IntInt", B.STR + "JoinStringArray"}
        orig = Editor.add_call_function_node
        Editor.add_call_function_node = lambda self, r: None if r in malas else orig(self, r)
        crear = u.BlueprintEditorLibrary.create_blueprint_asset_with_parent
        u.BlueprintEditorLibrary.create_blueprint_asset_with_parent = staticmethod(
            lambda r, p: creados.append(r) or a.existe.add(r) or crear(r, p))
        avisos = []
        try:
            ok, motivo = B.construir(u, a, lambda m: None, avisos.append)
        finally:
            Editor.add_call_function_node = orig
        self.assertFalse(ok)
        for m in malas:
            self.assertIn(m, motivo)
        self.assertEqual(len(creados), 1)
        self.assertTrue("Sonda" in creados[0] and "BP_Portal" not in creados[0].split("Sonda")[0])
        self.assertFalse(any(c.endswith("/BP_Portal") or c.endswith("/BP_GestorSalas") for c in creados))
        self.assertEqual(a.borrados, [])
        self.assertNotIn(B.RUTA_SONDA_VIEJA, a.cargas)
        self.assertGreaterEqual(len([x for x in avisos if "falta" in x]), 2)
        for m in malas:
            self.assertTrue(any(m in x for x in avisos), m)

    def test_arrays_por_accion_si_call_function_no_compila(self):
        u = hacer_unreal()
        orig = Editor.list_nodes_with_errors
        Editor.list_nodes_with_errors = lambda self: [n for n in self.nodos
                                                      if n.titulo.startswith(B.ARR)]
        try:
            ok, motivo = B.construir(u, Assets(), lambda m: None, lambda m: None)
        finally:
            Editor.list_nodes_with_errors = orig
        self.assertTrue(ok, motivo)
        self.assertEqual(B.ESTRATEGIA_ARRAY[0], "accion")
        B.ESTRATEGIA_ARRAY[0] = "fn"


class PruebasReejecucion(unittest.TestCase):
    def test_reutiliza_assets_sin_borrar(self):
        u = hacer_unreal(); a = Assets(); a.existe = {B.RUTA_PORTAL, B.RUTA_GESTOR}
        marcar_sano(B.RUTA_PORTAL, B.RUTA_GESTOR)
        ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        self.assertTrue(ok, motivo)
        self.assertEqual(a.borrados, [])
        self.assertIn(B.RUTA_PORTAL, a.cargas)
        self.assertIn(B.RUTA_GESTOR, a.cargas)
        self.assertEqual(B.rutas_usadas(), {"portal": B.RUTA_PORTAL, "gestor": B.RUTA_GESTOR})

    def test_sin_api_de_vaciado_cae_a_plan_b_sin_borrar(self):
        u = hacer_unreal(); a = Assets(); a.existe = {B.RUTA_PORTAL, B.RUTA_GESTOR}
        del u.BlueprintGraphEditor.remove_member_variable
        ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        self.assertFalse(ok)
        self.assertEqual(a.borrados, [])                                # jamás delete_asset (ensure de ForceDelete)


class PruebasLiterales(unittest.TestCase):
    """(a) literal en pines comodín de operadores matemáticos."""
    def test_literal_directo_tras_conectar(self):
        u = hacer_unreal(); MODO_LIT[0] = "conectar"
        ok, motivo = B.construir(u, Assets(), lambda m: None, lambda m: None)
        self.assertTrue(ok, motivo)
        self.assertEqual(B.ESTRATEGIA_LIT[0], "directo")
        # el orden importa: ningún operador recibe un literal antes de tener un pin conectado (el fake lo rechazaría)

    def test_literal_con_nodo_si_el_operador_nunca_acepta_literal(self):
        u = hacer_unreal(); MODO_LIT[0] = "nunca"
        ok, motivo = B.construir(u, Assets(), lambda m: None, lambda m: None)
        self.assertTrue(ok, motivo)
        self.assertEqual(B.ESTRATEGIA_LIT[0], "nodo")
        usadas = [n for ed in u._editores.values() for n in ed.nodos if n.titulo.endswith("MakeLiteralInt")]
        self.assertTrue(usadas)

    def test_sonda_falla_antes_de_crear_assets_si_no_hay_forma(self):
        u = hacer_unreal(); MODO_LIT[0] = "nunca"; a = Assets(); creados = []
        orig = B.Grafo.fn
        def fn(self, rutas, ajustes=None, sobre=None):
            if rutas == B.SYS + "MakeLiteralInt":
                raise B.PlanANoDisponible("sin MakeLiteralInt")
            return orig(self, rutas, ajustes, sobre)
        B.Grafo.fn = fn
        crear = u.BlueprintEditorLibrary.create_blueprint_asset_with_parent
        u.BlueprintEditorLibrary.create_blueprint_asset_with_parent = staticmethod(
            lambda r, p: creados.append(r) or crear(r, p))
        try:
            ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        finally:
            B.Grafo.fn = orig
        self.assertFalse(ok); self.assertIn("literales", motivo)
        self.assertEqual(len(creados), 1)
        self.assertIn("Sonda", creados[0])
        self.assertFalse(any(c.endswith("/BP_Portal") or c.endswith("/BP_GestorSalas") for c in creados))
        self.assertEqual(a.borrados, [])


class PruebasSondaNueva(unittest.TestCase):
    """La sonda se crea siempre nueva y NUNCA se carga de disco."""

    def test_sonda_nueva_en_temp_y_nunca_se_carga(self):
        u = hacer_unreal(); a = Assets()
        ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        self.assertTrue(ok, motivo)
        sonda1 = B.RUTA_SONDA_USADA
        self.assertTrue(sonda1.startswith("/Temp/"), sonda1)
        self.assertNotIn(sonda1, a.cargas)                 # se creó, no se cargó
        self.assertNotIn(B.RUTA_SONDA_VIEJA, a.cargas)
        self.assertNotIn(sonda1, B.paquetes_para_guardar())  # no se guarda a propósito
        self.assertTrue({B.RUTA_PORTAL, B.RUTA_GESTOR} <= B.paquetes_para_guardar())
        ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        self.assertTrue(ok, motivo)
        sonda2 = B.RUTA_SONDA_USADA
        self.assertNotEqual(sonda1, sonda2)                # nombre nuevo por ejecución
        self.assertNotIn(sonda1, a.cargas)
        self.assertNotIn(sonda2, a.cargas)
        self.assertEqual(a.borrados, [])

    def test_sonda_existente_en_disco_no_se_carga_ni_sano_ni_roto(self):
        u = hacer_unreal(); a = Assets()
        a.existe = {B.RUTA_SONDA_VIEJA, B.RUTA_SONDA_TEMP}
        marcar_sano(B.RUTA_SONDA_VIEJA, B.RUTA_SONDA_TEMP)  # aunque el registro diga que está sana: NO cargar
        ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        self.assertTrue(ok, motivo)
        self.assertNotIn(B.RUTA_SONDA_VIEJA, a.cargas)
        self.assertNotIn(B.RUTA_SONDA_TEMP, a.cargas)
        self.assertTrue(any("Sonda" in r for r in a.cargas) is False)
        self.assertNotEqual(B.RUTA_SONDA_USADA, B.RUTA_SONDA_VIEJA)
        self.assertNotEqual(B.RUTA_SONDA_USADA, B.RUTA_SONDA_TEMP)
        self.assertEqual(a.borrados, [])

    def test_fallo_vacia_los_bp_en_vez_de_borrarlos(self):
        u = hacer_unreal(); a = Assets(); avisos = []
        orig = Pin.try_create_connection
        estado = {"n": 0}
        def cuenta(self, o):
            estado["n"] += 1
            return orig(self, o)
        Pin.try_create_connection = cuenta
        try:
            B.construir(hacer_unreal(), Assets(), lambda m: None, lambda m: None)
        finally:
            Pin.try_create_connection = orig
        total = estado["n"]; estado["n"] = 0; BPS.clear(); REGISTRY.clear()
        def rara(self, o):
            estado["n"] += 1
            if estado["n"] > total - 20:
                return False
            return orig(self, o)
        Pin.try_create_connection = rara
        try:
            ok, motivo = B.construir(u, a, lambda m: None, avisos.append)
        finally:
            Pin.try_create_connection = orig
        self.assertFalse(ok)
        self.assertEqual(a.borrados, [])
        # el gestor a medias no se guarda; el portal, si ya había compilado, sí puede quedar
        self.assertNotIn(B.RUTA_GESTOR, B.paquetes_para_guardar())
        if B.RUTA_GESTOR in BPS:
            self.assertEqual(u._editores[id(BPS[B.RUTA_GESTOR])].nodos, [])


class PruebasSaludBP(unittest.TestCase):
    """(1) Un BP existente sin GeneratedClass no se carga; se usa un nombre nuevo."""

    def test_portal_sin_generatedclass_no_se_carga(self):
        u = hacer_unreal(); a = Assets(); a.existe = {B.RUTA_PORTAL, B.RUTA_GESTOR}
        marcar_sin_generated(B.RUTA_PORTAL, B.RUTA_GESTOR)
        avisos = []
        ok, motivo = B.construir(u, a, lambda m: None, avisos.append)
        self.assertTrue(ok, motivo)
        self.assertNotIn(B.RUTA_PORTAL, a.cargas)
        self.assertNotIn(B.RUTA_GESTOR, a.cargas)
        r = B.rutas_usadas()
        self.assertEqual(r["portal"], B.RUTA_PORTAL + "_v31")
        self.assertEqual(r["gestor"], B.RUTA_GESTOR + "_v31")
        self.assertTrue({r["portal"], r["gestor"]} <= B.paquetes_para_guardar())
        self.assertTrue(any("se deja intacto" in m or "nombre nuevo" in m or "_v31" in m for m in avisos), avisos)
        self.assertEqual(a.borrados, [])

    def test_sin_registro_no_se_carga_el_existente(self):
        u = hacer_unreal(); a = Assets(); a.existe = {B.RUTA_PORTAL}
        del u.AssetRegistryHelpers
        ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        self.assertTrue(ok, motivo)
        self.assertNotIn(B.RUTA_PORTAL, a.cargas)
        self.assertEqual(B.rutas_usadas()["portal"], B.RUTA_PORTAL + "_v31")

    def test_comprobacion_no_llama_get_asset(self):
        # get_asset del helper lanza si se usa; construir con un asset dudoso no debe llamarlo
        u = hacer_unreal(); a = Assets(); a.existe = {B.RUTA_PORTAL}
        marcar_sin_generated(B.RUTA_PORTAL)
        ok, motivo = B.construir(u, a, lambda m: None, lambda m: None)
        self.assertTrue(ok, motivo)


if __name__ == "__main__":
    unittest.main(verbosity=2)

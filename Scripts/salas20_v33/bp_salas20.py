# -*- coding: utf-8 -*-
"""
bp_salas20.py  -  PLAN A de KO-18: construye BP_Portal y BP_GestorSalas con unreal.BlueprintGraphEditor
+ unreal.BlueprintEditorLibrary (API EXPERIMENTAL en UE 5.8; no probada en un UE 5.8 real).
Lo importa/ejecuta crear_salas20.py. No genera geometría ni toca el nivel: solo crea los 2 assets.

Garantías de diseño (porque no se ha podido probar contra un editor real):
  * Todo se hace «de golpe»: si falta una API (hasattr), un nodo no se puede crear, un pin no se
    encuentra, una conexión devuelve False o el Blueprint compila con errores -> se BORRAN los dos
    assets y construir() devuelve (False, motivo). crear_salas20.py entonces usa el PLAN B
    (salas20_runtime.py, Python solo-PIE) y escribe «SALAS20 MODO=PY».
  * Mensaje de pines no encontrados: lista los pines que sí existen (para corregir nombres).
Lógica del BP_GestorSalas (BeginPlay), siguiendo partes/itachi/BLUEPRINT_PSEUDO.md:
  semilla (0 = aleatoria) -> Make Random Stream (guardado en variable) -> Salas=[0..19] ->
  Fisher-Yates con el flujo (For Loop, i = N-Index, tirada guardada en variable, Swap Array Elements)
  -> Elegidas = 5 primeras -> por cada sala elegida: Ks=[0..4], Fisher-Yates, IdxBueno = 1 tirada
  (0..2), 3 portales Ks[0..2]; el N==IdxBueno va a Elegidas[(pos+1)%5], los otros 2 a la propia sala
  -> Print String (Print to Log = true) de INICIO/ELEGIDAS/PORTAL/FIN -> teletransporta al jugador a
  PE de Elegidas[0].
  Referencias (no por tag en runtime): el manager lleva 3 arrays «Instance Editable» que rellena
  crear_salas20.py en la instancia del nivel: Entradas[20] (PE_i), Portales[100] (BP_Portal en
  PP_i_k, índice i*5+k), Nombres[20] (nombre del color) y Hexes[20] (#hex de la paleta). Los tags del contrato siguen en los actores.
"""
import re

CARPETA = "/Game/Salas20/Blueprints"
RUTA_PORTAL = CARPETA + "/BP_Portal"
RUTA_GESTOR = CARPETA + "/BP_GestorSalas"
# La sonda de la v3 (y anteriores) NUNCA se carga: LoadAsset de un BP a medias provoca
# «Assertion failed: nullptr != GeneratedClass» y un crash nativo que Python no captura.
RUTA_SONDA_VIEJA = CARPETA + "/BP_SondaSalas20"
RUTA_SONDA_TEMP = "/Temp/Salas20Sonda/BP_SondaSalas20_v31"
RUTA_SONDA_CONT = CARPETA + "/BP_SondaSalas20_v31"
RUTA_SONDA = RUTA_SONDA_TEMP          # solo un valor inicial; cada ejecución elige un nombre NUEVO
CLASE_PORTAL = RUTA_PORTAL + ".BP_Portal_C"

# Rutas realmente usadas en ESTA ejecución (pueden llevar sufijo _v31 si las preferidas no están sanas).
RUTA_PORTAL_USADA = RUTA_PORTAL
RUTA_GESTOR_USADA = RUTA_GESTOR
RUTA_SONDA_USADA = None
BP_SESION = {}          # ruta -> Blueprint creado o reutilizado en esta ejecución (ya en memoria)
BP_PARA_GUARDAR = set() # solo los que han compilado bien; el integrador no guarda ningún otro BP
CARGAS = []             # rutas pasadas a load_asset (para tests y para auditar que no se carga nada dudoso)

MAT = "/Script/Engine.KismetMathLibrary."
ARR = "/Script/Engine.KismetArrayLibrary."
STR = "/Script/Engine.KismetStringLibrary."
SYS = "/Script/Engine.KismetSystemLibrary."
ACT = "/Script/Engine.Actor."
GP = "/Script/Engine.GameplayStatics."
FORLOOP = "/Engine/EditorBlueprintResources/StandardMacros.StandardMacros:ForLoop"
# Funciones que usa el plan A (la comprobación previa las resuelve TODAS en el motor antes de construir).
FUNCIONES = [MAT + f for f in ("EqualEqual_IntInt", "Subtract_IntInt", "Add_IntInt", "Multiply_IntInt",
                               "Percent_IntInt", "RandomIntegerInRange", "RandomIntegerInRangeFromStream",
                               "SetRandomStreamSeed", "Conv_BoolToInt", "EqualEqual_ObjectObject")] + \
            [STR + f for f in ("Concat_StrStr", "Conv_IntToString", "BuildString_Int", "JoinStringArray")] + \
            [SYS + "PrintString", SYS + "Delay", SYS + "MakeLiteralInt", GP + "GetPlayerPawn"] + \
            [ACT + f for f in ("K2_GetActorLocation", "K2_GetActorRotation", "K2_TeleportTo",
                               "SetActorHiddenInGame")] + \
            ["/Script/Engine.PrimitiveComponent.SetMaterial"]
FUNCIONES_ARRAY = [ARR + f for f in ("Array_Clear", "Array_Add", "Array_Get", "Array_Swap")]
ACCIONES_ARRAY = {"Array_Clear": ("Utilities|Array|Clear",), "Array_Add": ("Utilities|Array|Add",),
                  "Array_Get": ("Utilities|Array|Get (a copy)", "Utilities|Array|Get"),
                  "Array_Swap": ("Utilities|Array|Swap Array Elements", "Utilities|Array|Swap")}
OPERADORES = set(MAT + f for f in ("EqualEqual_IntInt", "Subtract_IntInt", "Add_IntInt", "Multiply_IntInt",
                                   "Percent_IntInt"))
# Los operadores matemáticos creados por add_call_function_node pueden salir con pines comodín (wildcard) que
# NO aceptan un literal hasta tener tipo («Failed to set default value 20 on A»). Estrategia de literales:
#   "directo": primero se conectan los pines con nodo y DESPUÉS se pone el literal (el pin ya tiene tipo);
#   "nodo":    el literal se produce con un nodo Make Literal Integer conectado al pin.
# La comprobación previa elige la que compila.
ESTRATEGIA_LIT = ["directo"]
ESTRATEGIA_ARRAY = ["fn"]          # "fn" (add_call_function_node) o "accion" (create_node_from_name)
MI_BUENO = "/Game/Salas20/Materiales/MI_PortalBueno.MI_PortalBueno"


class PlanANoDisponible(Exception):
    pass


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _es_pin(v):
    return hasattr(v, "try_create_connection")


class Grafo(object):
    """Envoltorio mínimo sobre un BlueprintGraphEditor. Cualquier fallo lanza PlanANoDisponible."""

    def __init__(self, unreal, editor, nombre):
        self.u = unreal
        self.ed = editor
        self.nombre = nombre
        self.creados = []        # nodos creados (para poder deshacer bloques opcionales)
        self._n = 0

    # ---- utilidades -------------------------------------------------------------------------
    def _pos(self, nodo):
        try:
            nodo.set_node_pos(self.u.IntPoint(260 * (self._n % 14), 170 * (self._n // 14)))
        except Exception:  # noqa: BLE001
            pass
        self._n += 1

    def _reg(self, nodo, que):
        if nodo is None:
            raise PlanANoDisponible("%s: no se pudo crear el nodo %s" % (self.nombre, que))
        self.creados.append(nodo)
        self._pos(nodo)
        return nodo

    def _titulo(self, nodo):
        try:
            return nodo.get_node_title()
        except Exception:  # noqa: BLE001
            return type(nodo).__name__

    def pin(self, nodo, nombres, salida=False):
        """Busca un pin por nombre (acepta varios alias, ignora mayúsculas y signos)."""
        if isinstance(nombres, str):
            nombres = (nombres,)
        buscar = nodo.find_output_pin if salida else nodo.find_input_pin
        for n in nombres:
            try:
                p = buscar(n)
                if p is not None and p.is_valid():
                    return p
            except Exception:  # noqa: BLE001
                pass
        todos = nodo.list_output_pins() if salida else nodo.list_input_pins()
        quiero = set(_norm(n) for n in nombres)
        for p in todos:
            if _norm(p.get_pin_name()) in quiero:
                return p
        raise PlanANoDisponible("%s: el nodo «%s» no tiene el pin %s (%s). Pines: %s" % (
            self.nombre, self._titulo(nodo), "/".join(nombres), "salida" if salida else "entrada",
            ", ".join(str(p.get_pin_name()) for p in todos)))

    def unir(self, origen, destino, que=""):
        if origen is None or destino is None or not origen.try_create_connection(destino):
            raise PlanANoDisponible("%s: no se pudo conectar %s" % (self.nombre, que or "dos pines"))

    def valor(self, pin, v):
        if isinstance(v, bool):
            v = "true" if v else "false"
        if not pin.set_pin_value(str(v)):
            raise PlanANoDisponible("%s: valor %r no aceptado por el pin %s" % (
                self.nombre, v, pin.get_pin_name()))

    def _rellenar(self, nodo, ajustes, operador=False):
        """1.ª pasada: conexiones (los pines comodín cogen tipo). 2.ª: literales."""
        literales = []
        for clave, v in (ajustes or {}).items():
            p = self.pin(nodo, clave)
            if _es_pin(v):
                self.unir(v, p, "%s -> %s" % (v.get_pin_name(), clave))
            else:
                literales.append((p, v, clave))
        for p, v, clave in literales:
            if operador and ESTRATEGIA_LIT[0] == "nodo" and isinstance(v, int) and not isinstance(v, bool):
                lit = self.fn(SYS + "MakeLiteralInt", {"Value": v})
                self.unir(self.salida(lit), p, "literal %s -> %s" % (v, clave))
            else:
                self.valor(p, v)

    # ---- nodos --------------------------------------------------------------------------------
    def fn(self, rutas, ajustes=None, sobre=None):
        """Nodo «call function». rutas: una ruta o varias alternativas. sobre: pin (self)."""
        if isinstance(rutas, str):
            rutas = (rutas,)
        nodo, ultimo = None, None
        for r in rutas:
            try:
                nodo = (self._nodo_array(r) if r.startswith(ARR)
                        else self.ed.add_call_function_node(r))
            except Exception as exc:  # noqa: BLE001
                ultimo, nodo = exc, None
            if nodo is not None:
                break
        if nodo is None:
            raise PlanANoDisponible("%s: no existe la función %s (%r)" % (self.nombre, rutas[0], ultimo))
        self._reg(nodo, rutas[0])
        if sobre is not None:
            self.unir(sobre, self.pin(nodo, ("self", "Target")), "self de " + rutas[0])
        self._rellenar(nodo, ajustes, operador=rutas[0] in OPERADORES)
        return nodo

    def _nodo_array(self, ruta):
        """Array_* son CustomThunk con wildcard: según la comprobación previa se crean como «call function»
        o como acción del menú (UK2Node_CallArrayFunction) con create_node_from_name."""
        if ESTRATEGIA_ARRAY[0] == "accion":
            for nombre in ACCIONES_ARRAY[ruta.rsplit(".", 1)[-1]]:
                for pos in (self.u.Vector2D(0, 0), self.u.IntPoint(0, 0)):
                    try:
                        n = self.ed.create_node_from_name(nombre, pos, [])
                    except Exception:  # noqa: BLE001
                        n = None
                    if n is not None:
                        return n
            return None
        return self.ed.add_call_function_node(ruta)

    def salida(self, nodo, nombres="ReturnValue"):
        try:
            return self.pin(nodo, nombres, salida=True)
        except PlanANoDisponible:
            p = nodo.find_result_pin()
            if p is not None and p.is_valid():
                return p
            raise

    def leer(self, var, clase=""):
        n = self._reg(self.ed.add_get_member_variable_node(var, clase) if clase
                      else self.ed.add_get_member_variable_node(var), "Get " + var)
        try:
            return self.pin(n, var, salida=True)
        except PlanANoDisponible:
            return n.find_result_pin()

    def poner(self, var, valor, previo, clase=""):
        """Set <var> = valor (pin o literal), encadenado tras el pin exec «previo». Devuelve su then."""
        n = self._reg(self.ed.add_set_member_variable_node(var, clase) if clase
                      else self.ed.add_set_member_variable_node(var), "Set " + var)
        self._rellenar(n, {var: valor})
        return n, self.enlazar(previo, n)

    def enlazar(self, previo, nodo):
        if previo is not None:
            self.unir(previo, self.pin_exec(nodo), "exec -> " + self._titulo(nodo))
        return nodo.find_then_pin()

    def pin_exec(self, nodo):
        p = nodo.find_execute_pin()
        if p is None or not p.is_valid():
            raise PlanANoDisponible("%s: «%s» sin pin execute" % (self.nombre, self._titulo(nodo)))
        return p

    def bucle(self, previo, primero, ultimo):
        """For Loop (macro estándar). Devuelve (cuerpo_exec, indice, completado_exec)."""
        n = self._reg(self.ed.add_macro_node(FORLOOP), "ForLoop")
        self.unir(previo, self.pin_exec(n), "exec -> ForLoop")
        for nombre, v in ((("FirstIndex", "First Index"), primero), (("LastIndex", "Last Index"), ultimo)):
            pin = self.pin(n, nombre)
            if _es_pin(v):
                self.unir(v, pin, nombre[0])
            else:
                self.valor(pin, v)
        return (self.pin(n, ("LoopBody", "Loop Body"), True), self.pin(n, "Index", True),
                self.pin(n, "Completed", True))

    def si(self, previo, condicion):
        """Branch. Devuelve (then_true, then_false)."""
        n = self._reg(self.ed.add_branch_node(), "Branch")
        self.unir(previo, self.pin_exec(n), "exec -> Branch")
        self.unir(condicion, self.pin(n, "Condition"), "Condition")
        return self.pin(n, "then", True), self.pin(n, "else", True)

    def imprimir(self, previo, texto, log=True, pantalla=False, clave=None, duracion=2.0, color=None):
        aj = {"InString": texto, "bPrintToScreen": pantalla, "bPrintToLog": log, "Duration": duracion}
        n = self.fn(SYS + "PrintString", aj)
        if clave:
            try:
                self.valor(self.pin(n, "Key"), clave)
            except PlanANoDisponible:
                pass
        if color:
            try:
                self.valor(self.pin(n, ("TextColor", "Text Color")), color)
            except PlanANoDisponible:
                pass
        # PrintString en la API Python 5.8 no tiene escala; si el nodo del editor la expusiera, se usaría.
        try:
            self.valor(self.pin(n, ("TextScale", "Text Scale")), 1.5)
        except PlanANoDisponible:
            pass
        return self.enlazar(previo, n)

    # ---- bloques opcionales con marcha atrás ---------------------------------------------------
    def opcional(self, nombre, previo, construir, aviso):
        antes = len(self.creados)
        try:
            return construir(previo)
        except PlanANoDisponible as exc:
            aviso("Parte opcional «%s» omitida: %s" % (nombre, exc))
        except Exception as exc:  # noqa: BLE001
            aviso("Parte opcional «%s» omitida: %r" % (nombre, exc))
        nuevos = self.creados[antes:]
        del self.creados[antes:]
        try:
            self.ed.remove_nodes(nuevos)
        except Exception as exc:  # noqa: BLE001
            raise PlanANoDisponible("no se pudo deshacer «%s»: %r" % (nombre, exc))
        return previo


# ======================================================================================================
# Funciones auxiliares de grafo (reutilizables)
# ======================================================================================================
def concat(g, *partes):
    """Concat_StrStr encadenado; cada parte es un literal str o un pin de salida."""
    acc = partes[0]
    for p in partes[1:]:
        n = g.fn(STR + "Concat_StrStr", {"A": acc, "B": p})
        acc = g.salida(n)
    return acc


def texto_int(g, pin_int):
    return g.salida(g.fn(STR + "Conv_IntToString", {("InInt", "Int"): pin_int}))


def construir_string_int(g, anexar, valor_int, sufijo=""):
    n = g.fn(STR + "BuildString_Int", {"AppendTo": anexar, "Prefix": "", ("InInt", "Int"): valor_int, "Suffix": sufijo})
    return g.salida(n)


PIN_INDEX = ("Index", "Dimension 1")   # Array_Get (call function) usa «Index»; el nodo «Get (a copy)» (acción) puede usar «Dimension 1»


def get_item(g, nombre_array, indice):
    n = g.fn(ARR + "Array_Get", {"TargetArray": g.leer(nombre_array), PIN_INDEX: indice})
    return g.salida(n, ("Item", "Output", "ReturnValue"))


def op_int(g, nombre, a, b):
    return g.salida(g.fn(MAT + nombre, {"A": a, "B": b}))


def barajar(g, previo, array, n):
    """Fisher-Yates (BLUEPRINT_PSEUDO.md): i de N-1 a 1, j = RandRange(0,i) del flujo, Swap(i,j).
    Cada tirada se guarda en la variable J antes de usarla (un pin puro consume una tirada por conexión)."""
    cuerpo, idx, hecho = g.bucle(previo, 1, n - 1)
    i = op_int(g, "Subtract_IntInt", n, idx)                      # i = N - Index  (N-1 .. 1)
    tirada = g.fn(MAT + "RandomIntegerInRangeFromStream",
                  {"Stream": g.leer("Flujo"), "Min": 0, "Max": i})
    _, then = g.poner("J", g.salida(tirada), cuerpo)
    sw = g.fn(ARR + "Array_Swap", {"TargetArray": g.leer(array), "FirstIndex": i,
                                    "SecondIndex": g.leer("J")})
    g.enlazar(then, sw)
    return hecho


# ======================================================================================================
# Construcción
# ======================================================================================================
def _tipos(unreal, BEL):
    t = {}
    t["int"] = BEL.get_basic_type_by_name("int")
    t["bool"] = BEL.get_basic_type_by_name("bool")
    t["string"] = BEL.get_basic_type_by_name("string")
    t["arr_int"] = BEL.get_array_type(t["int"])
    t["arr_string"] = BEL.get_array_type(t["string"])
    t["actor"] = BEL.get_object_reference_type(unreal.Actor.static_class())
    t["arr_actor"] = BEL.get_array_type(t["actor"])
    t["flujo"] = BEL.get_struct_type(unreal.RandomStream.static_struct())
    return t


def _reutilizable(unreal):
    BGE = unreal.BlueprintGraphEditor
    return hasattr(BGE, "list_all_nodes") and hasattr(BGE, "remove_member_variable")


def _texto_tag(v):
    if v is None:
        return ""
    if isinstance(v, (tuple, list)):
        for x in v:
            t = _texto_tag(x)
            if t:
                return t
        return ""
    t = str(v).strip()
    return "" if t.lower() in ("none", "null", "nil", "") else t


def _registro(unreal):
    try:
        return unreal.AssetRegistryHelpers.get_asset_registry()
    except Exception:  # noqa: BLE001
        return None


def _dato_sin_cargar(unreal, ruta):
    """AssetData del Asset Registry SIN cargar el paquete. None si no hay dato o no hay registro.
    Usa include_only_on_disk_assets=True para no forzar la carga en memoria."""
    registro = _registro(unreal)
    if registro is None:
        return None
    carpeta, nombre = ruta.rsplit("/", 1)
    objeto = ruta + "." + nombre
    try:
        if hasattr(registro, "scan_paths_synchronous"):
            registro.scan_paths_synchronous([carpeta], False)
        if hasattr(registro, "wait_for_completion"):
            registro.wait_for_completion()
    except Exception:  # noqa: BLE001
        pass
    intentos = []
    if hasattr(registro, "k2_get_asset_by_object_path"):
        def _k2():
            sof = unreal.SoftObjectPath(objeto) if hasattr(unreal, "SoftObjectPath") else objeto
            return registro.k2_get_asset_by_object_path(sof, True)
        intentos.append(_k2)
    if hasattr(registro, "get_asset_by_object_path"):
        intentos.append(lambda: registro.get_asset_by_object_path(objeto, True))
    if hasattr(registro, "get_assets_by_package_name"):
        def _pkg():
            arr = registro.get_assets_by_package_name(ruta, True)
            return arr[0] if arr else None
        intentos.append(_pkg)
    for fn in intentos:
        try:
            d = fn()
        except Exception:  # noqa: BLE001
            d = None
        if d is None:
            continue
        try:
            if hasattr(d, "is_valid") and not d.is_valid():
                continue
        except Exception:  # noqa: BLE001
            continue
        return d
    return None


def _tag(unreal, dato, nombres):
    helpers = getattr(unreal, "AssetRegistryHelpers", None)
    for n in nombres:
        for getter in (
                (lambda n=n: dato.get_tag_value(n)) if hasattr(dato, "get_tag_value") else None,
                (lambda n=n: helpers.get_tag_value(dato, n)) if helpers and hasattr(helpers, "get_tag_value") else None,
        ):
            if getter is None:
                continue
            try:
                t = _texto_tag(getter())
            except Exception:  # noqa: BLE001
                t = ""
            if t:
                return t
    return ""


def bp_sano_sin_cargar(unreal, ruta):
    """True SOLO si el Asset Registry (sin cargar el asset) muestra un Blueprint con tags
    GeneratedClass y ParentClass no vacíos. Cualquier duda (sin registro, sin dato, tags
    ausentes, clase que no es Blueprint) -> False: NO se debe llamar a load_asset."""
    dato = _dato_sin_cargar(unreal, ruta)
    if dato is None:
        return False
    clase = ""
    for attr in ("asset_class", "asset_class_path"):
        try:
            clase = _texto_tag(getattr(dato, attr, ""))
        except Exception:  # noqa: BLE001
            clase = ""
        if clase:
            break
    if clase and "blueprint" not in clase.lower():
        return False
    if not _tag(unreal, dato, ("GeneratedClass",)):
        return False
    if not _tag(unreal, dato, ("ParentClass", "NativeParentClass")):
        return False
    return True


def ruta_libre(ASSETS, base):
    if not ASSETS.does_asset_exist(base):
        return base
    # Sufijo estable: _v31, _v31_2, …  (si 'base' ya termina en _v31, seguir con _v31_2).
    if re.search(r"_v31(_\d+)?$", base):
        raiz = re.sub(r"_v31(_\d+)?$", "", base)
        candidatos = ["%s_v31_%d" % (raiz, i) for i in range(2, 100)]
    else:
        candidatos = [base + "_v31"] + ["%s_v31_%d" % (base, i) for i in range(2, 100)]
    for r in candidatos:
        if not ASSETS.does_asset_exist(r):
            return r
    raise PlanANoDisponible("no queda un nombre libre a partir de " + base)


def _elegir_ruta(unreal, ASSETS, preferida, aviso):
    """Si preferida no existe -> se crea ahí. Si existe y está sana (sin cargarla) -> se reutiliza.
    Si existe y hay duda -> se deja intacta y se elige un nombre nuevo (_v31, _v31_2, …)."""
    if not ASSETS.does_asset_exist(preferida):
        return preferida, False
    if bp_sano_sin_cargar(unreal, preferida):
        return preferida, True
    nueva = ruta_libre(ASSETS, preferida)
    aviso("El asset %s existe pero no se puede comprobar que esté sano (o le falta GeneratedClass/"
          "ParentClass en el registro): se deja intacto y se usará %s. No se carga el viejo." % (
              preferida, nueva))
    return nueva, False


def _clase_de(ruta):
    return ruta + "." + ruta.rsplit("/", 1)[-1] + "_C"


def rutas_usadas():
    """Rutas de BP_Portal y BP_GestorSalas de ESTA ejecución (para colocarlas en el nivel)."""
    return {"portal": RUTA_PORTAL_USADA, "gestor": RUTA_GESTOR_USADA}


def paquetes_para_guardar():
    """Solo los BP que han compilado bien en esta ejecución (nunca la sonda ni un grafo a medias)."""
    return set(BP_PARA_GUARDAR)


def _cargar_solo_sano(unreal, ASSETS, ruta, aviso):
    """Único sitio que llama a load_asset sobre un Blueprint. Requiere bp_sano_sin_cargar."""
    if not bp_sano_sin_cargar(unreal, ruta):
        raise PlanANoDisponible("se evitó LoadAsset de %s: no está sano según el Asset Registry" % ruta)
    CARGAS.append(ruta)
    bp = ASSETS.load_asset(ruta)
    if bp is None:
        raise PlanANoDisponible("load_asset devolvió None para el asset que parecía sano " + ruta)
    return bp


def _vaciar_bp(unreal, BEL, bp, variables=()):
    """Deja el Blueprint VACÍO (sin nodos ni las variables dadas) y lo compila. Nunca se borra un asset."""
    ed = unreal.BlueprintGraphEditor.get_graph_editor(unreal.BlueprintEditorLibrary.find_event_graph(bp))
    nodos = list(ed.list_all_nodes())
    if nodos:
        ed.remove_nodes(nodos)
    for v in variables:
        try:
            ed.remove_member_variable(v)
        except Exception:  # noqa: BLE001
            pass
    BEL.compile_blueprint(bp)


def _no_guardar_paquete(bp, aviso):
    """Intenta dejar el paquete como no modificado para que un save_directory no lo escriba."""
    for fn in ("get_package", "get_outer"):
        try:
            pkg = getattr(bp, fn)()
        except Exception:  # noqa: BLE001
            pkg = None
        if pkg is None:
            continue
        for flag in ("set_dirty_flag", "mark_package_dirty"):
            if hasattr(pkg, flag):
                try:
                    if flag == "set_dirty_flag":
                        pkg.set_dirty_flag(False)
                    else:
                        pkg.mark_package_dirty(False)
                    return
                except Exception as exc:  # noqa: BLE001
                    aviso("no se pudo marcar el paquete como no modificado: %r" % (exc,))
                    return


def _guardar_si_compila(ASSETS, bp, ruta, aviso):
    """Guarda SOLO un BP que ya ha pasado _compilar (grafo sano)."""
    if ASSETS.save_loaded_asset(bp) is False:
        raise PlanANoDisponible("save_loaded_asset devolvió False para " + ruta)
    BP_PARA_GUARDAR.add(ruta)


def _crear_bp(unreal, BEL, ASSETS, preferida, padre, variables=(), aviso=lambda m: None):
    """Si el preferido existe y está sano (comprobado SIN cargarlo) se reutiliza vaciándolo.
    Si no existe, se crea. Si existe y hay duda, se crea con un nombre nuevo y el viejo no se toca.
    NUNCA se llama a delete_asset ni a load_asset sobre un BP dudoso."""
    global RUTA_PORTAL_USADA, RUTA_GESTOR_USADA, CLASE_PORTAL
    ruta, reutilizar = _elegir_ruta(unreal, ASSETS, preferida, aviso)
    if preferida == RUTA_PORTAL or preferida.startswith(RUTA_PORTAL + "_"):
        RUTA_PORTAL_USADA, CLASE_PORTAL = ruta, _clase_de(ruta)
    if preferida == RUTA_GESTOR or preferida.startswith(RUTA_GESTOR + "_"):
        RUTA_GESTOR_USADA = ruta
    if reutilizar:
        bp = _cargar_solo_sano(unreal, ASSETS, ruta, aviso)
        try:
            _vaciar_bp(unreal, BEL, bp, variables)
        except Exception as exc:  # noqa: BLE001
            raise PlanANoDisponible("no se pudo vaciar el asset sano %s: %r" % (ruta, exc))
        BP_SESION[ruta] = bp
        return bp
    bp = BEL.create_blueprint_asset_with_parent(ruta, padre)
    if bp is None:
        raise PlanANoDisponible("create_blueprint_asset_with_parent devolvió None: " + ruta)
    BP_SESION[ruta] = bp
    return bp


def _dejar_incompletos(unreal, BEL, aviso):
    """Tras un fallo: se vacían (en memoria) SOLO los BP de esta sesión que no han compilado bien,
    para que un guardado accidental no deje un grafo a medias. Nunca se carga nada de disco."""
    for ruta, bp in list(BP_SESION.items()):
        if ruta in BP_PARA_GUARDAR:
            continue
        try:
            if _reutilizable(unreal):
                _vaciar_bp(unreal, BEL, bp, ())
            _no_guardar_paquete(bp, aviso)
        except Exception as exc:  # noqa: BLE001
            aviso("no se pudo dejar sano/sin guardar %s tras el fallo: %r" % (ruta, exc))


VARS_PORTAL = ("Destino", "Activo", "EsBueno", "SalaDestino", "NombreDestino",
               "HexDestino", "PosicionDestino")
VARS_GESTOR = ("Semilla", "Flujo", "J", "IdxBueno", "Salas", "Elegidas", "Ks", "Entradas", "Portales",
               "Nombres", "Hexes", "LineasPortal", "TextosEl")


def _editor_evento(unreal, BGE, BEL, bp):
    grafo = BEL.find_event_graph(bp)
    if grafo is None:
        raise PlanANoDisponible("el Blueprint no tiene EventGraph")
    return BGE.get_graph_editor(grafo)


def _evento(unreal, BEL, bp, nombre):
    for pos in (unreal.Vector2D(0, 0), unreal.IntPoint(0, 0)):
        try:
            ev = BEL.add_event_override(bp, nombre, pos)
            if ev is not None:
                return ev
        except Exception:  # noqa: BLE001
            continue
    raise PlanANoDisponible("add_event_override(%s) falló" % nombre)


def _variables(g, defs):
    for nombre, tipo, valor in defs:
        try:
            ok = g.ed.add_member_variable(nombre, tipo, valor)
        except Exception as exc:  # noqa: BLE001
            raise PlanANoDisponible("variable %s: %r" % (nombre, exc))
        if ok is False:
            raise PlanANoDisponible("add_member_variable(%s) devolvió False" % nombre)


def _editable(unreal, BEL, bp, nombres):
    for n in nombres:
        try:
            BEL.set_blueprint_variable_instance_editable(bp, n, True)
        except Exception as exc:  # noqa: BLE001
            raise PlanANoDisponible("instance editable %s: %r" % (n, exc))


def _compilar(unreal, BEL, bp, grafos):
    ok = BEL.compile_blueprint(bp)
    if ok is False:
        raise PlanANoDisponible("compile_blueprint devolvió False")
    errores = []
    for g in grafos:
        try:
            errores += [(g.nombre, g._titulo(n)) for n in g.ed.list_nodes_with_errors()]
        except Exception as exc:  # noqa: BLE001
            raise PlanANoDisponible("list_nodes_with_errors: %r" % (exc,))
    if errores:
        raise PlanANoDisponible("el Blueprint compila con errores en: %s" % errores[:6])


# Igual que salas20_runtime.py: blanco / amarillo (1, 0.85, 0.1). Formato LinearColor de pin UE.
BLANCO_HUD = "(R=1.000000,G=1.000000,B=1.000000,A=1.000000)"
AMARILLO_HUD = "(R=1.000000,G=0.850000,B=0.100000,A=1.000000)"


def _texto_sala(g, pin_sala, pin_nombre, pin_pos):
    """«SALA ACTUAL: N - color (sala X de 5)»."""
    return concat(g, construir_string_int(g, "SALA ACTUAL: ", pin_sala, " - "), pin_nombre,
                  construir_string_int(g, " (sala ", pin_pos, " de 5)"))


def _texto_baldosa(g, pin_nombre, pin_hex):
    """«BALDOSA: terracota #C1675C» (nombre de la paleta y #hex), como el runtime PY / Kaguya."""
    return concat(g, "BALDOSA: ", pin_nombre, " ", pin_hex)


def _hud_sala(g, previo, pin_sala, pin_nombre, pin_hex, pin_pos, log_inicio=False):
    """Pinta SALA ACTUAL (blanco) y BALDOSA (amarillo). Si log_inicio, deja S20EVT hud en el log
    (no usa el prefijo SALAS20: comprobar_log rechazaría una línea con formato desconocido)."""
    r = g.imprimir(previo, _texto_sala(g, pin_sala, pin_nombre, pin_pos),
                   log=False, pantalla=True, clave="Salas20Sala", duracion=3600.0, color=BLANCO_HUD)
    r = g.imprimir(r, _texto_baldosa(g, pin_nombre, pin_hex),
                   log=False, pantalla=True, clave="Salas20Color", duracion=3600.0, color=AMARILLO_HUD)
    if log_inicio:
        linea = concat(g, "S20EVT hud baldosa=", pin_nombre, " ", pin_hex, " sala=")
        linea = construir_string_int(g, linea, pin_sala, " (sala ")
        linea = construir_string_int(g, linea, pin_pos, " de 5)")
        r = g.imprimir(r, linea, log=True, pantalla=False)
    return r


def construir_portal(unreal, BGE, BEL, ASSETS, aviso):
    bp = _crear_bp(unreal, BEL, ASSETS, RUTA_PORTAL, unreal.StaticMeshActor, VARS_PORTAL, aviso)
    t = _tipos(unreal, BEL)
    g = Grafo(unreal, _editor_evento(unreal, BGE, BEL, bp), "BP_Portal")
    _variables(g, [("Destino", t["actor"], ""), ("Activo", t["bool"], "false"),
                   ("EsBueno", t["bool"], "false"), ("SalaDestino", t["int"], "0"),
                   ("NombreDestino", t["string"], ""), ("HexDestino", t["string"], ""),
                   ("PosicionDestino", t["int"], "1")])
    _editable(unreal, BEL, bp, ("Destino", "Activo", "EsBueno", "SalaDestino", "NombreDestino",
                                "HexDestino", "PosicionDestino"))
    BEL.compile_blueprint(bp)          # refresca la clase para poder leer/poner variables

    ev = _evento(unreal, BEL, bp, "ReceiveActorBeginOverlap")
    otro = g.pin(ev, ("OtherActor", "Other Actor"), salida=True)
    # Si Activo y OtherActor == jugador -> teletransporta a Destino.
    t1, _ = g.si(ev.find_then_pin(), g.leer("Activo"))
    peon = g.salida(g.fn(GP + "GetPlayerPawn", {"PlayerIndex": 0}))
    igual = g.salida(g.fn(MAT + "EqualEqual_ObjectObject", {"A": otro, "B": peon}))
    t2, _ = g.si(t1, igual)
    destino = g.leer("Destino")
    loc = g.salida(g.fn(ACT + "K2_GetActorLocation", sobre=destino))
    rot = g.salida(g.fn(ACT + "K2_GetActorRotation", sobre=destino))
    tp = g.fn(ACT + "K2_TeleportTo", {"DestLocation": loc, "DestRotation": rot}, sobre=otro)
    sig = g.enlazar(t2, tp)
    sig = g.imprimir(sig, construir_string_int(g, "S20EVT teleport destino=", g.leer("SalaDestino")),
                     log=True, pantalla=False)
    sig = _hud_sala(g, sig, g.leer("SalaDestino"), g.leer("NombreDestino"),
                    g.leer("HexDestino"), g.leer("PosicionDestino"))

    def cooldown(previo):               # Activo=false, Delay 1 s, Activo=true (atómico; si falla se omite)
        _, a = g.poner("Activo", False, previo)
        d = g.fn(SYS + "Delay", {"Duration": 1.0})
        a = g.enlazar(a, d)
        _, a = g.poner("Activo", True, a)
        return a
    g.opcional("cooldown 1 s del portal", sig, cooldown, aviso)
    _compilar(unreal, BEL, bp, [g])
    _guardar_si_compila(ASSETS, bp, RUTA_PORTAL_USADA, aviso)
    return bp


def construir_gestor(unreal, BGE, BEL, ASSETS, aviso):
    bp = _crear_bp(unreal, BEL, ASSETS, RUTA_GESTOR, unreal.Actor, VARS_GESTOR, aviso)
    t = _tipos(unreal, BEL)
    clase_portal = BEL.generated_class(BP_SESION.get(RUTA_PORTAL_USADA) or _cargar_solo_sano(unreal, ASSETS, RUTA_PORTAL_USADA, aviso))
    t["portal"] = BEL.get_object_reference_type(clase_portal)
    t["arr_portal"] = BEL.get_array_type(t["portal"])
    g = Grafo(unreal, _editor_evento(unreal, BGE, BEL, bp), "BP_GestorSalas")
    _variables(g, [("Semilla", t["int"], "0"), ("Flujo", t["flujo"], ""), ("J", t["int"], "0"),
                   ("IdxBueno", t["int"], "0"), ("Salas", t["arr_int"], ""),
                   ("Elegidas", t["arr_int"], ""), ("Ks", t["arr_int"], ""),
                   ("Entradas", t["arr_actor"], ""), ("Portales", t["arr_portal"], ""),
                   ("Nombres", t["arr_string"], ""), ("Hexes", t["arr_string"], ""),
                   ("LineasPortal", t["arr_string"], ""),
                   ("TextosEl", t["arr_string"], "")])
    _editable(unreal, BEL, bp, ("Semilla", "Entradas", "Portales", "Nombres", "Hexes"))
    BEL.compile_blueprint(bp)

    ev = _evento(unreal, BEL, bp, "ReceiveBeginPlay")
    # 1) semilla: 0 -> aleatoria (una sola tirada, guardada)
    sig_si, sig_no = g.si(ev.find_then_pin(),
                          g.salida(g.fn(MAT + "EqualEqual_IntInt", {"A": g.leer("Semilla"), "B": 0})))
    rnd = g.fn(MAT + "RandomIntegerInRange", {"Min": 1, "Max": 2147483647})
    n_sem, then_sem = g.poner("Semilla", g.salida(rnd), sig_si)
    # 2) Flujo = Make Random Stream(Semilla)   (guardado: no se vuelve a evaluar el nodo puro)
    # Set Random Stream Seed(Flujo, Semilla): nodo exec con el flujo por referencia (pseudocódigo de Itachi)
    n_flujo = g.fn(MAT + "SetRandomStreamSeed", {"Stream": g.leer("Flujo"), "NewSeed": g.leer("Semilla")})
    then = n_flujo.find_then_pin()
    g.unir(then_sem, g.pin_exec(n_flujo), "semilla -> flujo")
    g.unir(sig_no, g.pin_exec(n_flujo), "semilla(no) -> flujo")
    # 3) Salas = [0..19]
    then = g.imprimir(then, "SALAS20 MODO=BP", log=True)
    then = g.enlazar(then, g.fn(ARR + "Array_Clear", {"TargetArray": g.leer("Salas")}))
    cuerpo, idx, hecho = g.bucle(then, 0, 19)
    g.enlazar(cuerpo, g.fn(ARR + "Array_Add", {"TargetArray": g.leer("Salas"), "NewItem": idx}))
    # 4) barajar y elegir 5
    hecho = barajar(g, hecho, "Salas", 20)
    hecho = g.enlazar(hecho, g.fn(ARR + "Array_Clear", {"TargetArray": g.leer("Elegidas")}))
    cuerpo, idx, hecho = g.bucle(hecho, 0, 4)
    g.enlazar(cuerpo, g.fn(ARR + "Array_Add", {
        "TargetArray": g.leer("Elegidas"), "NewItem": get_item(g, "Salas", idx)}))
    hecho = g.enlazar(hecho, g.fn(ARR + "Array_Clear", {"TargetArray": g.leer("LineasPortal")}))
    # 5) por cada sala elegida (Pos 0..4)
    cuerpo, pos, hecho = g.bucle(hecho, 0, 4)
    S = get_item(g, "Elegidas", pos)
    pos1 = op_int(g, "Percent_IntInt", op_int(g, "Add_IntInt", pos, 1), 5)
    SIG = get_item(g, "Elegidas", pos1)
    c = g.enlazar(cuerpo, g.fn(ARR + "Array_Clear", {"TargetArray": g.leer("Ks")}))
    for k in range(5):
        c = g.enlazar(c, g.fn(ARR + "Array_Add", {"TargetArray": g.leer("Ks"), "NewItem": k}))
    c = barajar(g, c, "Ks", 5)
    tir = g.fn(MAT + "RandomIntegerInRangeFromStream", {"Stream": g.leer("Flujo"), "Min": 0, "Max": 2})
    _, c = g.poner("IdxBueno", g.salida(tir), c)
    cuerpo2, N, hecho2 = g.bucle(c, 0, 2)
    K = get_item(g, "Ks", N)
    es_bueno = g.salida(g.fn(MAT + "EqualEqual_IntInt", {"A": N, "B": g.leer("IdxBueno")}))
    b2i = g.salida(g.fn(MAT + "Conv_BoolToInt", {("InBool", "Bool"): es_bueno}))
    D = op_int(g, "Add_IntInt", S, op_int(g, "Multiply_IntInt", b2i, op_int(g, "Subtract_IntInt", SIG, S)))
    idx_pp = op_int(g, "Add_IntInt", op_int(g, "Multiply_IntInt", S, 5), K)
    portal = g.salida(g.fn(ARR + "Array_Get", {"TargetArray": g.leer("Portales"), PIN_INDEX: idx_pp}),
                      ("Item", "Output", "ReturnValue"))
    destino = get_item(g, "Entradas", D)
    # PosicionDestino = ((pos + es_bueno) % 5) + 1  → «sala X de 5» tras el teletransporte
    pos_dest = op_int(g, "Add_IntInt",
                      op_int(g, "Percent_IntInt", op_int(g, "Add_IntInt", pos, b2i), 5), 1)
    p = cuerpo2
    for var, val in (("Destino", destino), ("Activo", True), ("EsBueno", es_bueno), ("SalaDestino", D),
                     ("NombreDestino", get_item(g, "Nombres", D)),
                     ("HexDestino", get_item(g, "Hexes", D)),
                     ("PosicionDestino", pos_dest)):
        nodo = g._reg(g.ed.add_set_member_variable_node(var, CLASE_PORTAL), "Set portal." + var)
        g.unir(portal, g.pin(nodo, ("self", "Target")), "self de Set " + var)
        g._rellenar(nodo, {var: val})
        p = g.enlazar(p, nodo)
    p = g.enlazar(p, g.fn(ACT + "SetActorHiddenInGame", {"bNewHidden": False}, sobre=portal))

    # línea de log del portal (se guarda en LineasPortal; se imprime tras los bucles)
    linea = construir_string_int(g, "SALAS20 PORTAL sala=", S, " pp=")
    linea = construir_string_int(g, linea, K, " destino=")
    linea = construir_string_int(g, linea, D, "")
    p = g.enlazar(p, g.fn(ARR + "Array_Add", {"TargetArray": g.leer("LineasPortal"), "NewItem": linea}))

    def pintar_bueno(previo):           # solo debug: el portal bueno en naranja (termina el cuerpo)
        si_t, _ = g.si(previo, es_bueno)
        # GetStaticMeshComponent no es UFUNCTION: se lee la propiedad StaticMeshComponent del portal
        get = g._reg(g.ed.add_get_member_variable_node("StaticMeshComponent", "/Script/Engine.StaticMeshActor"),
                     "Get StaticMeshComponent")
        g.unir(portal, g.pin(get, ("self", "Target")), "self de Get StaticMeshComponent")
        comp = g.pin(get, "StaticMeshComponent", salida=True)
        m = g.fn("/Script/Engine.PrimitiveComponent.SetMaterial",
                 {"ElementIndex": 0, "Material": MI_BUENO}, sobre=comp)
        g.enlazar(si_t, m)
        return previo
    g.opcional("portal bueno naranja (debug)", p, pintar_bueno, aviso)
    # 6) log: INICIO, ELEGIDAS, PORTAL x15, FIN (tras el bucle de salas)
    r = g.imprimir(hecho, "SALAS20 INICIO", log=True)
    r = g.enlazar(r, g.fn(ARR + "Array_Clear", {"TargetArray": g.leer("TextosEl")}))
    c3, i3, h3 = g.bucle(r, 0, 4)
    g.enlazar(c3, g.fn(ARR + "Array_Add", {"TargetArray": g.leer("TextosEl"),
                                           "NewItem": texto_int(g, get_item(g, "Elegidas", i3))}))
    union = g.salida(g.fn(STR + "JoinStringArray", {"SourceArray": g.leer("TextosEl"), "Separator": ","}))
    texto_el = concat(g, "SALAS20 ELEGIDAS=", union)
    r = g.imprimir(h3, texto_el, log=True)
    r = g.imprimir(r, concat(g, "ORDEN DE SALAS: ", union), log=False, pantalla=True,
                   clave="Salas20Orden", duracion=3600.0, color=BLANCO_HUD)
    c4, i4, h4 = g.bucle(r, 0, 14)
    g.imprimir(c4, g.salida(g.fn(ARR + "Array_Get", {"TargetArray": g.leer("LineasPortal"), PIN_INDEX: i4}),
                            ("Item", "Output", "ReturnValue")), log=True)
    r = g.imprimir(h4, "SALAS20 FIN", log=True)
    # 7) teletransporta al jugador a PE de Elegidas[0]
    pe = get_item(g, "Entradas", get_item(g, "Elegidas", 0))
    loc = g.salida(g.fn(ACT + "K2_GetActorLocation", sobre=pe))
    rot = g.salida(g.fn(ACT + "K2_GetActorRotation", sobre=pe))
    peon = g.salida(g.fn(GP + "GetPlayerPawn", {"PlayerIndex": 0}))
    r = g.enlazar(r, g.fn(ACT + "K2_TeleportTo", {"DestLocation": loc, "DestRotation": rot}, sobre=peon))
    s0 = get_item(g, "Elegidas", 0)
    # Primera sala elegida: posición 1 de 5. MakeLiteralInt (no un operador comodín con dos literales).
    pos0 = g.salida(g.fn(SYS + "MakeLiteralInt", {"Value": 1}))
    _hud_sala(g, r, s0, get_item(g, "Nombres", s0), get_item(g, "Hexes", s0), pos0, log_inicio=True)
    _compilar(unreal, BEL, bp, [g])
    _guardar_si_compila(ASSETS, bp, RUTA_GESTOR_USADA, aviso)
    return bp


def api_disponible(unreal):
    """hasattr de todo lo que usa el plan A. Devuelve (ok, faltan)."""
    quiero = [
        ("BlueprintGraphEditor", ("add_call_function_node", "add_branch_node", "add_macro_node",
                                  "list_all_nodes", "create_node_from_name",
                                  "add_member_variable", "add_get_member_variable_node",
                                  "add_set_member_variable_node", "get_graph_editor",
                                  "list_nodes_with_errors", "remove_nodes")),
        ("BlueprintEditorLibrary", ("create_blueprint_asset_with_parent", "add_event_override",
                                    "compile_blueprint", "find_event_graph", "get_basic_type_by_name",
                                    "get_array_type", "get_object_reference_type", "get_struct_type",
                                    "set_blueprint_variable_instance_editable", "generated_class")),
        ("BlueprintGraphPin", ("try_create_connection", "set_pin_value", "is_valid")),
        ("K2Node", ("find_execute_pin", "find_then_pin", "find_input_pin", "find_output_pin",
                    "list_input_pins", "list_output_pins")),
        ("RandomStream", ("static_struct",)),
    ]
    faltan = []
    for clase, metodos in quiero:
        c = getattr(unreal, clase, None)
        if c is None:
            faltan.append(clase)
            continue
        for m in metodos:
            if not hasattr(c, m):
                faltan.append("%s.%s" % (clase, m))
    return (not faltan), faltan


VARS_SONDA = ("Prueba", "PruebaS", "PruebaA", "PruebaI", "J", "Flujo")


def _preparar_sonda(unreal, BGE, BEL, ASSETS, info, aviso):
    """Crea SIEMPRE un Blueprint sonda NUEVO (nombre con sufijo libre). Nunca se carga uno de disco
    (lección del crash: LoadAsset de un BP a medias tira el editor). Se intenta primero un paquete
    transitorio (/Temp/...), que el guardado de /Game/Salas20 no alcanza; si el motor no lo permite,
    se crea bajo /Game/Salas20/Blueprints con nombre nuevo, se deja compilado (vacío y sano) al acabar
    y NO se añade a paquetes_para_guardar."""
    global RUTA_SONDA, RUTA_SONDA_USADA
    ultimo = None
    for base in (RUTA_SONDA_TEMP, RUTA_SONDA_CONT):
        try:
            ruta = ruta_libre(ASSETS, base)
        except PlanANoDisponible as exc:
            ultimo, ruta = exc, None
        if not ruta:
            continue
        # no usar un nombre que ya exista, aunque creamos con ruta_libre; por si acaso:
        if ASSETS.does_asset_exist(ruta):
            continue
        try:
            bp = BEL.create_blueprint_asset_with_parent(ruta, unreal.Actor)
        except Exception as exc:  # noqa: BLE001
            ultimo, bp = exc, None
        if bp is None:
            ultimo = ultimo or ("create_blueprint_asset_with_parent None: " + ruta)
            continue
        RUTA_SONDA = RUTA_SONDA_USADA = ruta
        BP_SESION[ruta] = bp
        info("Sonda nueva en %s (no se carga ninguna sonda previa)." % ruta)
        return bp
    raise PlanANoDisponible("no se pudo crear una sonda nueva (%r)" % (ultimo,))


def _probar_grafo(unreal, BEL, bp, ed, arrays, literales):
    """Grafo de la sonda con lo MISMO que usa el gestor: arrays int/string/Actor, literales en operadores
    (p. ej. Subtract_IntInt.A = 20), Set Random Stream Seed, tirada del flujo, For Loop y el Fisher-Yates
    completo (barajar) sobre un array. Compila y mira errores."""
    ESTRATEGIA_ARRAY[0], ESTRATEGIA_LIT[0] = arrays, literales
    g = Grafo(unreal, ed, "Sonda[arrays=%s,literales=%s]" % (arrays, literales))
    try:
        nodos = list(ed.list_all_nodes())
        if nodos:
            ed.remove_nodes(nodos)
        ev = _evento(unreal, BEL, bp, "ReceiveBeginPlay")
        t = g.enlazar(ev.find_then_pin(), g.fn(ARR + "Array_Clear", {"TargetArray": g.leer("Prueba")}))
        for v in range(3):
            t = g.enlazar(t, g.fn(ARR + "Array_Add", {"TargetArray": g.leer("Prueba"), "NewItem": v}))
        t = g.enlazar(t, g.fn(ARR + "Array_Swap", {"TargetArray": g.leer("Prueba"), "FirstIndex": 0,
                                                    "SecondIndex": 1}))
        t = g.imprimir(t, texto_int(g, get_item(g, "Prueba", 0)), log=False)
        # literales en operadores (el caso que falló en el PC: «Failed to set default value 20 on A»)
        idx = g.leer("PruebaI")
        suma = op_int(g, "Add_IntInt", op_int(g, "Subtract_IntInt", 20, idx),
                      op_int(g, "Multiply_IntInt", op_int(g, "Percent_IntInt", op_int(g, "Add_IntInt", idx, 1), 5), 5))
        igual = g.salida(g.fn(MAT + "EqualEqual_IntInt", {"A": idx, "B": 0}))
        _, t = g.poner("PruebaI", suma, t)
        si_t, _ = g.si(t, igual)
        t = g.imprimir(si_t, construir_string_int(g, "sonda ", g.leer("PruebaI"), ""), log=False)
        # arrays no enteros: string y objeto (Actor)
        t = g.enlazar(t, g.fn(ARR + "Array_Clear", {"TargetArray": g.leer("PruebaS")}))
        t = g.enlazar(t, g.fn(ARR + "Array_Add", {"TargetArray": g.leer("PruebaS"), "NewItem": "x"}))
        t = g.imprimir(t, get_item(g, "PruebaS", 0), log=False)
        t = g.enlazar(t, g.fn(ARR + "Array_Clear", {"TargetArray": g.leer("PruebaA")}))
        peon = g.salida(g.fn(GP + "GetPlayerPawn", {"PlayerIndex": 0}))
        t = g.enlazar(t, g.fn(ARR + "Array_Add", {"TargetArray": g.leer("PruebaA"), "NewItem": peon}))
        t = g.enlazar(t, g.fn(ACT + "SetActorHiddenInGame", {"bNewHidden": False}, sobre=get_item(g, "PruebaA", 0)))
        # flujo aleatorio + Fisher-Yates completo, igual que BP_GestorSalas
        sem = g.fn(MAT + "SetRandomStreamSeed", {"Stream": g.leer("Flujo"), "NewSeed": g.leer("PruebaI")})
        t = g.enlazar(t, sem)
        barajar(g, t, "Prueba", 20)
        BEL.compile_blueprint(bp)
        errores = list(ed.list_nodes_with_errors())
        return (not errores), ("%d nodos con error" % len(errores) if errores else "")
    except PlanANoDisponible as exc:
        return False, str(exc)
    except Exception as exc:  # noqa: BLE001
        return False, repr(exc)


def comprobacion_previa(unreal, ASSETS, info):
    """Resuelve en el motor TODO lo que usa el plan A, en un Blueprint sonda reutilizable (nunca se borra).
    Devuelve la lista COMPLETA de lo que falta (vacía = se puede construir)."""
    ok, faltan = api_disponible(unreal)
    if not ok:
        return ["API (hasattr): " + f for f in faltan]
    if not _reutilizable(unreal):
        return ["API para vaciar Blueprints (list_all_nodes / remove_member_variable)"]
    BGE, BEL = unreal.BlueprintGraphEditor, unreal.BlueprintEditorLibrary
    faltan = []
    for nombre, fn in (("struct RandomStream", lambda: unreal.RandomStream.static_struct()),
                       ("clase Actor", lambda: unreal.Actor.static_class()),
                       ("clase StaticMeshActor", lambda: unreal.StaticMeshActor.static_class())):
        try:
            if fn() is None:
                faltan.append(nombre)
        except Exception as exc:  # noqa: BLE001
            faltan.append("%s (%r)" % (nombre, exc))
    try:
        bp = _preparar_sonda(unreal, BGE, BEL, ASSETS, info, lambda m: None)
        ed = BGE.get_graph_editor(BEL.find_event_graph(bp))
        for ruta in FUNCIONES:
            try:
                n = ed.add_call_function_node(ruta)
            except Exception:  # noqa: BLE001
                n = None
            if n is None:
                faltan.append("función " + ruta)
            else:
                ed.remove_nodes([n])
        try:
            m = ed.add_macro_node(FORLOOP)
        except Exception:  # noqa: BLE001
            m = None
        if m is None:
            faltan.append("macro " + FORLOOP)
        else:
            ed.remove_nodes([m])
        tipo_int = BEL.get_basic_type_by_name("int")
        ok_v = True
        for nombre, tipo in (("Prueba", BEL.get_array_type(tipo_int)),
                             ("PruebaS", BEL.get_array_type(BEL.get_basic_type_by_name("string"))),
                             ("PruebaA", BEL.get_array_type(BEL.get_object_reference_type(unreal.Actor.static_class()))),
                             ("PruebaI", tipo_int), ("J", tipo_int),
                             ("Flujo", BEL.get_struct_type(unreal.RandomStream.static_struct()))):
            ok_v = bool(ed.add_member_variable(nombre, tipo, "")) and ok_v
        BEL.compile_blueprint(bp)      # refresca la clase antes de leer las variables
        if not ok_v:
            faltan.append("variables de la sonda (Array<int>/<string>/<Actor>, int, RandomStream)")
        else:
            elegida, motivos = None, []
            for arrays in ("fn", "accion"):
                for literales in ("directo", "nodo"):
                    bien, motivo = _probar_grafo(unreal, BEL, bp, ed, arrays, literales)
                    if bien:
                        elegida = (arrays, literales)
                        break
                    motivos.append("arrays=%s literales=%s: %s" % (arrays, literales, motivo))
                if elegida:
                    break
            if elegida is None:
                faltan.append("grafo de prueba (arrays Array_*, literales en operadores, flujo, Fisher-Yates) "
                              "no compila: " + " | ".join(motivos))
            else:
                ESTRATEGIA_ARRAY[0], ESTRATEGIA_LIT[0] = elegida
                info("Comprobación previa: arrays con «%s», literales «%s»." % (
                    "add_call_function_node" if elegida[0] == "fn" else "create_node_from_name",
                    "tras conectar" if elegida[1] == "directo" else "con Make Literal Integer"))
        try:
            _vaciar_bp(unreal, BEL, bp, VARS_SONDA)      # queda compilada y vacía (sana si se llegara a guardar)
            _no_guardar_paquete(bp, lambda m: info(m))
        except Exception as exc:  # noqa: BLE001
            info("La sonda no se pudo dejar vacía/sin guardar (%r); no afecta al plan A." % (exc,))
    except Exception as exc:  # noqa: BLE001
        faltan.append("sonda: %r" % (exc,))
    return faltan


def construir(unreal, ASSETS, info, aviso):
    """Crea BP_Portal y BP_GestorSalas. Devuelve (True, '') o (False, motivo).
    Antes, comprobacion_previa(): si falta algo, NO se toca ningún BP del plan A. Si falla después, los BP
    se VACÍAN (no se borran, para no provocar ensure de ForceDelete)."""
    BP_SESION.clear(); BP_PARA_GUARDAR.clear(); CARGAS[:] = []
    global RUTA_PORTAL_USADA, RUTA_GESTOR_USADA, RUTA_SONDA_USADA, CLASE_PORTAL
    RUTA_PORTAL_USADA, RUTA_GESTOR_USADA, RUTA_SONDA_USADA = RUTA_PORTAL, RUTA_GESTOR, None
    CLASE_PORTAL = _clase_de(RUTA_PORTAL)
    faltan = comprobacion_previa(unreal, ASSETS, info)
    if faltan:
        for f in faltan:
            aviso("Plan A, falta: " + f)
        return False, "comprobación previa: faltan %d elementos: %s" % (len(faltan), "; ".join(faltan))
    info("Comprobación previa del plan A: OK (%d funciones, macro ForLoop, arrays, literales, RandomStream)." % (
        len(FUNCIONES) + len(FUNCIONES_ARRAY)))
    BGE, BEL = unreal.BlueprintGraphEditor, unreal.BlueprintEditorLibrary
    try:
        info("Plan A: construyendo BP_Portal ...")
        construir_portal(unreal, BGE, BEL, ASSETS, aviso)
        info("Plan A: construyendo BP_GestorSalas ...")
        construir_gestor(unreal, BGE, BEL, ASSETS, aviso)
        return True, ""
    except PlanANoDisponible as exc:
        motivo = str(exc)
    except Exception as exc:  # noqa: BLE001
        motivo = "excepción %r" % (exc,)
    _dejar_incompletos(unreal, BEL, aviso)
    return False, motivo

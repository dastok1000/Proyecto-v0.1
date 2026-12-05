# -*- coding: utf-8 -*-
"""
crear_salas20.py  -  INTEGRADOR de «L_Salas20» (KO-18). Se ejecuta DENTRO del editor de UE 5.8.4.

    Tools > Execute Python Script...  ->  crear_salas20.py
    (ANTES: guarda o descarta los cambios del mapa abierto; si no, load_level/new_level pueden
     abrir un diálogo modal.  La carpeta con todos los ficheros debe estar completa, ver README.)

Qué hace, en este orden:
  1. Ejecuta, tal cual, la geometría de Deidara (generar_salas20.py, junto a este fichero): mapa
     /Game/Salas20/L_Salas20, 20 salas 800x800x400, baldosas con la paleta de Tobi (paleta.json),
     PE_i, PP_i_k (tags del contrato), 1 luz por sala y PlayerStart en la sala 0. Este script NO
     genera geometría propia: así no pisa el tag Salas20Gen del generador.
  2. Encima, con el mismo tag Salas20Gen (se limpian solos al reejecutar):
       a) PostProcessVolume infinito con EXPOSICIÓN MANUAL fija (colores de baldosa fieles).
          v3.2: bias +0,5 EV (antes 0,0); ISO 800 y 1/60 s sin cambio.
       b) Refuerzo de la PointLight de cada sala (Deidara deja 8000 lm / radio 700 cm;
          aquí se pasa a 16000 lm / radio 900 cm) para distinguir las paredes sin quemar
          la baldosa ni el HUD. generar_salas20.py no se modifica.
       c) Visuales de portal de respaldo en cada PP_i_k (anillo + marco, cian #00E5FF emisivo),
          ocultos en juego; solo los usa salas20_runtime.py (respaldo en Python).
       d) Plan A: construye y coloca BP_Portal y BP_GestorSalas. El solape se activa con
          set_editor_property('generate_overlap_events', True) (en la API Python 5.8 no
          existe un setter con ese nombre). Si el plan A funciona, se quita el bloque
          de init_unreal.py y el json.
       e) GameMode del nivel = BP_ThirdPersonGameMode (si existe).
  3. Guarda el nivel. NO cambia el mapa de inicio del proyecto y NO toca /Game/Sala/L_Sala
     (el mapa de inicio es un paso aparte, poner_mapa_inicio.ps1, solo tras la QA).
Filtrar el Output Log por «CrearSalas20».
"""

import json
import math
import os
import runpy
import sys
import unreal

PREFIJO_LOG = "CrearSalas20"
NIVEL = "/Game/Salas20/L_Salas20"
CARPETA_MATERIALES = "/Game/Salas20/Materiales"
CARPETA_OUTLINER = "Salas20"
ETIQUETA = "Salas20Gen"
BP_GESTOR = "/Game/Salas20/Blueprints/BP_GestorSalas"
USAR_BLUEPRINT = True            # False = no intentar el plan A (Blueprints); va directo al plan B (Python)
MODO_FORZADO = os.environ.get("SALAS20_MODO", "").upper()   # "BP" | "PY" | "" (auto); solo para pruebas
RUTA_PORTAL_BP = "/Game/Salas20/Blueprints/BP_Portal"

# --- visuales de portal (respaldo) ---
PORTAL_LINEAL = (0.0000, 0.7835, 1.0000)          # cian #00E5FF (paleta de Tobi, campo «lineal»)
PORTAL_BUENO_LINEAL = (1.0000, 0.2623, 0.0000)    # naranja: solo el portal bueno, en modo debug
EMISIVO_PORTAL = 3.0                              # >1: no depende solo del tono (daltonismo)

# --- exposición manual fija (PostProcessVolume) e iluminación por sala (v3.2) ---
# EV100 manual = log2(f^2 / t * 100 / ISO) con f/4 y 1/60 s: ISO 100 -> 9,9; ISO 800 -> 6,9.
# Antes (v3.1, QA en PY): LUZ_LUMENES=8000, LUZ_RADIO=700, ISO=800, obturador=60, bias=0.0.
# Las salas se veían oscuras (paredes poco distinguibles). Después: 16000 lm, radio 900 cm,
# mismo ISO/obturador, bias +0,5 EV. +1 EV por la luz y +0,5 EV de bias: paredes más legibles;
# no se sube el ISO para no quemar la baldosa; el HUD es Print String (no se ilumina con la escena).
# generar_salas20.py no se toca; reforzar_luz() ajusta las PointLight ya colocadas.
EXPOSICION_ISO = 800.0
EXPOSICION_OBTURADOR = 60.0       # 1/s
EXPOSICION_BIAS = 0.5             # EV extra: +1 más claro, -1 más oscuro
LUZ_LUMENES_ANTES = 8000.0
LUZ_RADIO_ANTES = 700.0
LUZ_LUMENES = 16000.0
LUZ_RADIO = 900.0

_avisos, _errores = [], []


def info(msg):
    unreal.log("[%s] %s" % (PREFIJO_LOG, msg))


def aviso(msg):
    _avisos.append(msg)
    unreal.log_warning("[%s] AVISO: %s" % (PREFIJO_LOG, msg))


def error(msg):
    _errores.append(msg)
    unreal.log_error("[%s] ERROR: %s" % (PREFIJO_LOG, msg))


def paso(nombre, fn, *args):
    try:
        info("== %s ==" % nombre)
        return fn(*args)
    except Exception as exc:  # noqa: BLE001
        error("%s falló: %r" % (nombre, exc))
        return None


def subsistema(nombre):
    cls = getattr(unreal, nombre, None)
    try:
        return unreal.get_editor_subsystem(cls) if cls else None
    except Exception as exc:  # noqa: BLE001
        aviso("subsistema %s: %r" % (nombre, exc))
        return None


ACTORES = subsistema("EditorActorSubsystem")
NIVELES = subsistema("LevelEditorSubsystem")
EDITOR = subsistema("UnrealEditorSubsystem")
ASSETS = subsistema("EditorAssetSubsystem") or getattr(unreal, "EditorAssetLibrary", None)
MEL = unreal.MaterialEditingLibrary


# ----------------------------------------------------------------------------
# 1. Geometría de Deidara
# ----------------------------------------------------------------------------
def carpeta_scripts():
    """Carpeta de esta versión (v3.3: Scripts/salas20_v33). Prioriza este fichero y salas20_v33,
    no una copia antigua (salas20, salas20_v31, …) que el archivado puede haber movido."""
    cand = []
    if os.environ.get("SALAS20_DIR"):
        cand.append(os.environ["SALAS20_DIR"])
    try:
        cand.append(os.path.dirname(os.path.abspath(__file__)))
    except NameError:
        pass
    try:
        proj = unreal.Paths.project_dir()
        cand.append(os.path.join(proj, "Scripts", "salas20_v33"))
        cand.append(os.path.join(proj, "Scripts", "salas20"))
    except Exception:  # noqa: BLE001
        pass
    for c in cand:
        if os.path.isfile(os.path.join(c, "generar_salas20.py")):
            return c
    raise RuntimeError("no encuentro generar_salas20.py; probé: %s. Pon SALAS20_DIR o copia la carpeta a "
                       "<Proyecto>/Scripts/salas20_v33" % cand)


def geometria():
    ruta = os.path.join(carpeta_scripts(), "generar_salas20.py")
    info("Geometría de Deidara: " + ruta)
    os.environ["SALAS20_SOLO_IMPORTAR"] = "1"       # que no se auto-ejecute al cargarlo
    try:
        g = runpy.run_path(ruta, run_name="generar_salas20")
    finally:
        os.environ.pop("SALAS20_SOLO_IMPORTAR", None)
    ok = g["principal"]()
    if not ok:
        raise RuntimeError("generar_salas20.principal() devolvió False (ver líneas GenerarSalas20)")
    return g


# ----------------------------------------------------------------------------
# 2. Extras
# ----------------------------------------------------------------------------
def tags_de(actor):
    try:
        return [str(t) for t in actor.tags]
    except Exception:  # noqa: BLE001
        return [str(t) for t in actor.get_editor_property("tags")]


def indice(tags, prefijo):
    for t in tags:
        if t.startswith(prefijo):
            try:
                return int(t[len(prefijo):])
            except ValueError:
                pass
    return None


def poner(clase, ubicacion, etiqueta, extra=(), yaw=0.0):
    actor = ACTORES.spawn_actor_from_class(
        clase, unreal.Vector(*ubicacion), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
    if actor is None:
        raise RuntimeError("spawn_actor_from_class devolvió None (%s)" % etiqueta)
    for fn, arg in ((actor.set_actor_label, etiqueta), (actor.set_folder_path, CARPETA_OUTLINER)):
        try:
            fn(arg)
        except Exception:  # noqa: BLE001
            pass
    deseadas = [ETIQUETA] + [t for t in extra if t != ETIQUETA]
    try:
        actor.set_editor_property("tags", [unreal.Name(t) for t in deseadas])
    except Exception as exc:  # noqa: BLE001
        error("tags de %s: %r" % (etiqueta, exc))
    return actor


_base_emisivo = None


def base_emisivo():
    """M_Salas20Emisivo (propio de este script; no toca M_Salas20Base de Deidara)."""
    global _base_emisivo
    ruta = CARPETA_MATERIALES + "/M_Salas20Emisivo"
    if ASSETS.does_asset_exist(ruta):
        _base_emisivo = ASSETS.load_asset(ruta)
        if _base_emisivo:
            return _base_emisivo
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        "M_Salas20Emisivo", CARPETA_MATERIALES, unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError("create_asset devolvió None para M_Salas20Emisivo")
    col = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -500, -150)
    col.set_editor_property("parameter_name", "ColorBase")
    col.set_editor_property("default_value", unreal.LinearColor(0.0, 0.78, 1.0, 1.0))
    MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    emi = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -500, 100)
    emi.set_editor_property("parameter_name", "Emisivo")
    emi.set_editor_property("default_value", unreal.LinearColor(0.0, 2.3, 3.0, 1.0))
    MEL.connect_material_property(emi, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(mat)
    ASSETS.save_loaded_asset(mat)
    _base_emisivo = mat
    return mat


def material_portal(nombre, rgb):
    try:
        base = base_emisivo()
        ruta = "%s/MI_%s" % (CARPETA_MATERIALES, nombre)
        if ASSETS.does_asset_exist(ruta):
            inst = ASSETS.load_asset(ruta)
        else:
            inst = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
                "MI_" + nombre, CARPETA_MATERIALES, unreal.MaterialInstanceConstant,
                unreal.MaterialInstanceConstantFactoryNew())
        if inst is None:
            raise RuntimeError("no se pudo crear/cargar " + ruta)
        inst.set_editor_property("parent", base)
        MEL.set_material_instance_vector_parameter_value(
            inst, "ColorBase", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
        MEL.set_material_instance_vector_parameter_value(
            inst, "Emisivo", unreal.LinearColor(rgb[0] * EMISIVO_PORTAL, rgb[1] * EMISIVO_PORTAL,
                                                rgb[2] * EMISIVO_PORTAL, 1.0))
        MEL.update_material_instance(inst)
        ASSETS.save_loaded_asset(inst)
        return inst
    except Exception as exc:  # noqa: BLE001
        aviso("Material %s no disponible (%r): se usará el material por defecto." % (nombre, exc))
        return None


def malla(nombre, cache={}):
    if nombre not in cache:
        m = ASSETS.load_asset("/Engine/BasicShapes/%s.%s" % (nombre, nombre))
        if m is None:
            raise RuntimeError("falta /Engine/BasicShapes/" + nombre)
        cache[nombre] = m
    return cache[nombre]


# Setters de componente/actor usados al colocar, verificados contra la API Python de UE 5.8:
#   Actor: get_component_by_class, set_actor_scale3d, set_actor_hidden_in_game,
#          set_editor_property, get_editor_property, get_actor_location, tags
#   StaticMeshComponent: set_static_mesh (si)
#   PrimitiveComponent: set_material, set_collision_profile_name, set_collision_enabled (si)
#   SceneComponent: set_mobility, set_hidden_in_game (si)
#   generate_overlap_events es PROPIEDAD; no hay un metodo setter con ese nombre en 5.8.
# Si un setter no esta, se usa set_editor_property(nombre, valor) y, si hace falta, setattr.


def asignar(obj, propiedad, valor, setter=None):
    """Asigna una propiedad de un objeto Unreal sin asumir un setter que no exista en 5.x.
    Orden: setter (si se indica y hasattr lo encuentra) -> set_editor_property -> setattr."""
    if setter and hasattr(obj, setter) and callable(getattr(obj, setter, None)):
        getattr(obj, setter)(valor)
        return "setter"
    if hasattr(obj, "set_editor_property") and callable(getattr(obj, "set_editor_property", None)):
        try:
            obj.set_editor_property(propiedad, valor)
            return "editor"
        except Exception:  # noqa: BLE001
            pass
    try:
        setattr(obj, propiedad, valor)
        return "attr"
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("no se pudo asignar %s=%r en %s (%r)" % (
            propiedad, valor, type(obj).__name__, exc))


def asignar_material(comp, indice, mat):
    if hasattr(comp, "set_material") and callable(getattr(comp, "set_material", None)):
        comp.set_material(indice, mat)
        return "setter"
    mats = [None] * (indice + 1)
    if hasattr(comp, "get_editor_property"):
        try:
            prev = list(comp.get_editor_property("override_materials") or [])
            if prev:
                mats = list(prev)
                while len(mats) <= indice:
                    mats.append(None)
        except Exception:  # noqa: BLE001
            pass
    mats[indice] = mat
    asignar(comp, "override_materials", mats)
    return "editor"


def parte_visual(etiqueta, forma, centro, tam, mat, yaw, extra):
    actor = poner(unreal.StaticMeshActor, centro, etiqueta, extra, yaw=yaw)
    comp = actor.get_component_by_class(unreal.StaticMeshComponent)
    try:
        asignar(actor.root_component, "mobility", unreal.ComponentMobility.STATIC, setter="set_mobility")
    except Exception:  # noqa: BLE001
        pass
    asignar(comp, "static_mesh", malla(forma), setter="set_static_mesh")
    asignar(actor, "actor_scale3d", unreal.Vector(tam[0] / 100.0, tam[1] / 100.0, tam[2] / 100.0),
            setter="set_actor_scale3d")
    if mat is not None:
        asignar_material(comp, 0, mat)
    try:
        asignar(comp, "collision_enabled", unreal.CollisionEnabled.NO_COLLISION, setter="set_collision_enabled")
    except Exception as exc:  # noqa: BLE001
        aviso("sin colisión %s: %r" % (etiqueta, exc))
    try:
        asignar(actor, "actor_hidden_in_game", True, setter="set_actor_hidden_in_game")
    except Exception as exc:  # noqa: BLE001
        aviso("ocultar %s: %r" % (etiqueta, exc))
    return actor


def visuales_portal():
    """Anillo (disco de 140 cm) + marco de puerta (130 x 230 cm) cian emisivo en cada PP_i_k."""
    mat = material_portal("Portal", PORTAL_LINEAL)
    material_portal("PortalBueno", PORTAL_BUENO_LINEAL)     # lo usa el respaldo en modo debug
    pps = []
    for a in ACTORES.get_all_level_actors():
        t = tags_de(a)
        if "PuntoPortal" in t:
            i, k = indice(t, "Sala_"), indice(t, "K_")
            if i is not None and k is not None:
                pps.append((i, k, a.get_actor_location()))
    if len(pps) != 100:
        raise RuntimeError("se esperaban 100 PP con tags PuntoPortal/Sala_i/K_k y hay %d" % len(pps))
    n = 0
    for i, k, loc in pps:
        x, y = loc.x, loc.y
        cx, cy = (i % 5) * 2000.0, (i // 5) * 2000.0
        ux, uy = cx - x, cy - y
        norma = math.hypot(ux, uy) or 1.0
        ux, uy = ux / norma, uy / norma
        tx, ty = -uy, ux
        yaw = math.degrees(math.atan2(ty, tx))
        extra = ("PortalVisual", "VSala_%d" % i, "VK_%d" % k)
        for nombre, forma, centro, tam, ang in (
                ("Anillo", "Cylinder", (x, y, 2.0), (140.0, 140.0, 4.0), 0.0),
                ("PosteA", "Cube", (x + tx * 65.0, y + ty * 65.0, 115.0), (12.0, 12.0, 230.0), yaw),
                ("PosteB", "Cube", (x - tx * 65.0, y - ty * 65.0, 115.0), (12.0, 12.0, 230.0), yaw),
                ("Dintel", "Cube", (x, y, 224.0), (142.0, 12.0, 12.0), yaw)):
            parte_visual("PV_%d_%d_%s" % (i, k, nombre), forma, centro, tam, mat, ang, extra)
            n += 1
    info("Visuales de portal: %d partes (4 por PP, 100 PP), ocultas en juego." % n)


def _pp(ajustes, nombre, valor):
    try:
        ajustes.set_editor_property("override_" + nombre, True)
        ajustes.set_editor_property(nombre, valor)
    except Exception as exc:  # noqa: BLE001
        aviso("PostProcess «%s»: %r" % (nombre, exc))


def postproceso():
    ppv = poner(unreal.PostProcessVolume, (0.0, 0.0, 200.0), "PostProcess_Salas20", ("PostProceso",))
    ppv.set_editor_property("unbound", True)
    ajustes = ppv.get_editor_property("settings")
    _pp(ajustes, "auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL)
    _pp(ajustes, "camera_iso", float(EXPOSICION_ISO))
    _pp(ajustes, "camera_shutter_speed", float(EXPOSICION_OBTURADOR))
    _pp(ajustes, "auto_exposure_bias", float(EXPOSICION_BIAS))
    _pp(ajustes, "bloom_intensity", 0.0)             # sin halo: no altera el color de las baldosas
    _pp(ajustes, "vignette_intensity", 0.0)
    ppv.set_editor_property("settings", ajustes)
    info("PostProcessVolume infinito, exposición MANUAL fija (ISO %d, 1/%d s, bias %+.1f EV; antes bias +0.0)." % (
        EXPOSICION_ISO, EXPOSICION_OBTURADOR, EXPOSICION_BIAS))


def reforzar_luz():
    """Sube intensidad y radio de las PointLight que dejó Deidara, sin tocar generar_salas20.py."""
    n = 0
    for a in ACTORES.get_all_level_actors():
        if "Luz" not in tags_de(a):
            continue
        comp = a.get_component_by_class(unreal.LocalLightComponent)
        if comp is None:
            aviso("luz sin LocalLightComponent: no se refuerza.")
            continue
        asignar(comp, "intensity_units", unreal.LightUnits.LUMENS)
        asignar(comp, "intensity", float(LUZ_LUMENES))
        asignar(comp, "attenuation_radius", float(LUZ_RADIO))
        n += 1
    if n == 0:
        aviso("no se encontró ninguna PointLight (tag Luz) para reforzar.")
    info("Luz por sala reforzada: %d luces, %.0f→%.0f lm, radio %.0f→%.0f cm; "
         "PPV bias +0.0→%+.1f EV (ISO %.0f, 1/%.0f s sin cambio)." % (
             n, LUZ_LUMENES_ANTES, LUZ_LUMENES, LUZ_RADIO_ANTES, LUZ_RADIO,
             EXPOSICION_BIAS, EXPOSICION_ISO, EXPOSICION_OBTURADOR))


def _importar_bp():
    d = carpeta_scripts()
    if d not in sys.path:
        sys.path.insert(0, d)
    import importlib
    import bp_salas20
    return importlib.reload(bp_salas20)


def _nombres_colores():
    return _colores_hud()[0]


def _colores_hud():
    """Nombres y #hex de la paleta de Tobi, índice 0..19 (HUD BP y línea BALDOSA)."""
    ruta = os.path.join(carpeta_scripts(), "paleta.json")
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    nombres, hexes = {}, {}
    for c in datos["colores"]:
        i = int(c["indice_sala"])
        nombres[i] = str(c["nombre"])
        h = str(c.get("hex") or "").strip()
        if h and not h.startswith("#"):
            h = "#" + h
        hexes[i] = h.upper()
    return [nombres[i] for i in range(20)], [hexes[i] for i in range(20)]


def colocar_bp():
    """Coloca 100 BP_Portal (uno por PP_i_k, ocultos) y el BP_GestorSalas con sus arrays de referencias."""
    rutas = {}
    try:
        import bp_salas20 as _bp
        rutas = _bp.rutas_usadas()
    except Exception as exc:  # noqa: BLE001
        aviso("no se pudieron leer las rutas usadas del plan A (%r); se prueban las preferidas." % (exc,))
    ruta_portal = rutas.get("portal") or RUTA_PORTAL_BP
    ruta_gestor = rutas.get("gestor") or BP_GESTOR
    clase_portal = ASSETS.load_blueprint_class(ruta_portal)
    clase_gestor = ASSETS.load_blueprint_class(ruta_gestor)
    if clase_portal is None or clase_gestor is None:
        raise RuntimeError("no se pudieron cargar las clases de %s / %s" % (ruta_portal, ruta_gestor))
    info("El nivel referenciará %s y %s." % (ruta_portal, ruta_gestor))
    mat = material_portal("Portal", PORTAL_LINEAL)
    material_portal("PortalBueno", PORTAL_BUENO_LINEAL)
    pps, entradas = {}, {}
    for a in ACTORES.get_all_level_actors():
        t = tags_de(a)
        if "PuntoPortal" in t:
            i, k = indice(t, "Sala_"), indice(t, "K_")
            if i is not None and k is not None:
                pps[(i, k)] = a.get_actor_location()
        elif indice(t, "Entrada_") is not None:
            entradas[indice(t, "Entrada_")] = a
    faltan_pp = ["PP_%d_%d" % (i, k) for i in range(20) for k in range(5) if (i, k) not in pps]
    if faltan_pp:
        error("Faltan puntos de portal para el plan A: %s. Se aborta el plan A." % ", ".join(faltan_pp[:20]))
        raise RuntimeError("faltan PP_i_k")
    portales = []
    for i in range(20):
        for k in range(5):
            loc = pps[(i, k)]
            actor = poner(clase_portal, (loc.x, loc.y, 15.0), "BP_Portal_%d_%d" % (i, k),
                          ("PortalBP", "BPSala_%d" % i, "BPK_%d" % k))
            comp = actor.get_component_by_class(unreal.StaticMeshComponent)
            # API 5.8: set_static_mesh, set_material, set_collision_profile_name y
            # set_collision_enabled existen; generate_overlap_events se asigna por propiedad.
            asignar(comp, "static_mesh", malla("Cylinder"), setter="set_static_mesh")
            asignar(actor, "actor_scale3d", unreal.Vector(1.7, 1.7, 0.3), setter="set_actor_scale3d")
            if mat is not None:
                asignar_material(comp, 0, mat)
            asignar(comp, "collision_profile_name", "OverlapAllDynamic",
                    setter="set_collision_profile_name")
            asignar(comp, "generate_overlap_events", True)   # set_editor_property; no hay setter
            try:
                asignar(comp, "collision_enabled", unreal.CollisionEnabled.QUERY_ONLY,
                        setter="set_collision_enabled")
            except Exception as exc:  # noqa: BLE001
                aviso("colisión QUERY_ONLY en BP_Portal_%d_%d: %r" % (i, k, exc))
            asignar(actor, "actor_hidden_in_game", True, setter="set_actor_hidden_in_game")
            portales.append(actor)
    lista_entradas = [entradas.get(i) for i in range(20)]
    nombres, hexes = _colores_hud()
    faltan = (["Entradas[%d]" % i for i, a in enumerate(lista_entradas) if a is None]
              + ["Portales[%d]" % i for i, a in enumerate(portales) if a is None]
              + ["Nombres[%d]" % i for i, a in enumerate(nombres) if not a]
              + ["Hexes[%d]" % i for i, a in enumerate(hexes) if not a or not str(a).startswith("#")])
    if faltan or len(portales) != 100:
        error("Arrays del gestor incompletos (%d portales); faltan: %s. Se aborta el plan A para no dejar "
              "«Accessed None» en juego." % (len(portales), ", ".join(faltan[:20]) or "-"))
        raise RuntimeError("arrays del gestor con entradas None")
    gestor = poner(clase_gestor, (0.0, 0.0, 300.0), "BP_GestorSalas", ("GestorSalas",))
    gestor.set_editor_property("entradas", lista_entradas)
    gestor.set_editor_property("portales", portales)
    gestor.set_editor_property("nombres", nombres)
    gestor.set_editor_property("hexes", hexes)
    n = (len(gestor.get_editor_property("entradas")), len(gestor.get_editor_property("portales")),
         len(gestor.get_editor_property("nombres")), len(gestor.get_editor_property("hexes")))
    if n != (20, 100, 20, 20):
        raise RuntimeError("arrays del gestor con tamaños %r (esperado 20, 100, 20, 20)" % (n,))
    info("Plan A colocado: 100 BP_Portal + BP_GestorSalas (tag GestorSalas, arrays 20/100/20).")


def borrar_bp_colocados():
    sobran = [a for a in ACTORES.get_all_level_actors()
              if "PortalBP" in tags_de(a) or "GestorSalas" in tags_de(a)]
    if sobran:
        ACTORES.destroy_actors(sobran)


def plan_a():
    """Intenta construir y colocar los Blueprints. Devuelve True si el modo es BP."""
    if MODO_FORZADO == "PY" or not USAR_BLUEPRINT:
        info("Plan A desactivado (%s)." % ("SALAS20_MODO=PY" if MODO_FORZADO == "PY" else "USAR_BLUEPRINT=False"))
        return False
    try:
        bp = _importar_bp()
        ok, motivo = bp.construir(unreal, ASSETS, info, aviso)
    except Exception as exc:  # noqa: BLE001
        ok, motivo = False, "excepción al importar/ejecutar bp_salas20: %r" % (exc,)
    if not ok:
        aviso("Plan A (Blueprints) NO disponible: %s" % motivo)
        return False
    try:
        colocar_bp()
        return True
    except Exception as exc:  # noqa: BLE001
        aviso("Plan A construido pero no se pudo colocar (%r): se deshace y se usa el plan B." % (exc,))
        try:
            borrar_bp_colocados()
        except Exception as exc2:  # noqa: BLE001
            error("no se pudo deshacer la colocación del plan A: %r" % (exc2,))
        return False


# ---------------------------------------------------------------------------------------------------
# Arranque automático del plan B (modo PY): <Proyecto>/Content/Python/init_unreal.py (mecanismo oficial de UE:
# el editor ejecuta init_unreal.py de Content/Python del proyecto al arrancar). Solo un BLOQUE MARCADO; nunca
# se pisa el resto del fichero. Si el plan A funciona, el bloque se quita.
# ---------------------------------------------------------------------------------------------------
MARCA_INI = "# >>> SALAS20 AUTOARRANQUE (lo gestiona crear_salas20.py; no editar dentro del bloque) >>>"
MARCA_FIN = "# <<< SALAS20 AUTOARRANQUE <<<"
BLOQUE_ARRANQUE = MARCA_INI + '''
try:
    import json as _s20_json, os as _s20_os, runpy as _s20_runpy, unreal as _s20_unreal
    _s20_dir = _s20_os.path.join(_s20_unreal.Paths.convert_relative_path_to_full(
        _s20_unreal.Paths.project_content_dir()), "Python")
    _s20_cfg = _s20_os.path.join(_s20_dir, "salas20_modo.json")
    if _s20_os.path.isfile(_s20_cfg) and _s20_os.path.isdir(_s20_os.path.join(_s20_dir, "..", "Salas20")):
        with open(_s20_cfg, encoding="utf-8") as _s20_f:
            _s20_datos = _s20_json.load(_s20_f)
        if _s20_datos.get("modo") == "PY" and _s20_os.path.isfile(_s20_datos.get("runtime", "")):
            _s20_runpy.run_path(_s20_datos["runtime"], run_name="salas20_runtime_auto")
except Exception as _s20_exc:  # solo aviso: nunca un error
    try:
        import unreal as _s20_u
        _s20_u.log_warning("[Salas20] arranque automático no disponible: %r" % (_s20_exc,))
    except Exception:
        pass
''' + MARCA_FIN + "\n"


def _content_python():
    paths = getattr(unreal, "Paths", None)
    if paths is None:
        raise RuntimeError("unreal.Paths no disponible")
    base = paths.project_content_dir()
    try:
        base = paths.convert_relative_path_to_full(base)
    except Exception:  # noqa: BLE001
        pass
    return os.path.join(base, "Python")


def _quitar_bloque(texto):
    """(texto_sin_bloque, hubo_bloque). Lanza ValueError si las marcas están desbalanceadas."""
    i, f = texto.find(MARCA_INI), texto.find(MARCA_FIN)
    if i < 0 and f < 0:
        return texto, False
    if i < 0 or f < 0 or f < i or texto.count(MARCA_INI) != 1 or texto.count(MARCA_FIN) != 1:
        raise ValueError("marcas del bloque SALAS20 desbalanceadas")
    fin = f + len(MARCA_FIN)
    if texto[fin:fin + 1] == "\n":
        fin += 1
    return texto[:i] + texto[fin:], True


def instalar_arranque(runtime):
    """Modo PY: bloque marcado en init_unreal.py + salas20_modo.json con la ruta del runtime. Idempotente."""
    carpeta = _content_python()
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, "init_unreal.py")
    previo = ""
    if os.path.isfile(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                previo = f.read()
            previo, _ = _quitar_bloque(previo)
        except (UnicodeDecodeError, ValueError) as exc:
            aviso("init_unreal.py existente no se toca (%r): no se instala el arranque automático; "
                  "ejecuta salas20_runtime.py a mano antes de cada sesión." % (exc,))
            return False
    nuevo = previo.rstrip() + ("\n\n" if previo.strip() else "") + BLOQUE_ARRANQUE
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(nuevo)
    with open(os.path.join(carpeta, "salas20_modo.json"), "w", encoding="utf-8") as f:
        json.dump({"modo": "PY", "runtime": runtime}, f, ensure_ascii=False)
    info("Arranque automático instalado en %s (bloque marcado SALAS20): el runtime de respaldo se carga solo "
         "al abrir el editor." % ruta)
    return True


def quitar_arranque():
    """Modo BP: quita el bloque de init_unreal.py (y salas20_modo.json) si lo puso una ejecución anterior."""
    carpeta = _content_python()
    ruta = os.path.join(carpeta, "init_unreal.py")
    cfg = os.path.join(carpeta, "salas20_modo.json")
    if os.path.isfile(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                texto = f.read()
            resto, hubo = _quitar_bloque(texto)
        except (UnicodeDecodeError, ValueError) as exc:
            aviso("init_unreal.py no se toca (%r)." % (exc,))
            hubo = False
        if hubo:
            if resto.strip():
                with open(ruta, "w", encoding="utf-8", newline="\n") as f:
                    f.write(resto)
            else:
                os.remove(ruta)
            info("Bloque de arranque automático SALAS20 quitado de init_unreal.py (el plan A no lo necesita).")
    if os.path.isfile(cfg):
        os.remove(cfg)


def cargar_runtime_ahora(runtime):
    """Instala el runtime en ESTA sesión del editor (no hace falta ejecutarlo a mano ahora)."""
    if not hasattr(unreal, "register_slate_post_tick_callback"):
        return
    if not os.path.isfile(runtime):
        aviso("No se encuentra salas20_runtime.py junto a este script (%s)." % runtime)
        return
    os.environ.pop("SALAS20_SOLO_IMPORTAR", None)
    runpy.run_path(runtime, run_name="salas20_runtime_ahora")


def gestionar_arranque(modo_bp):
    runtime = os.path.join(carpeta_scripts(), "salas20_runtime.py")
    if modo_bp:
        quitar_arranque()
    else:
        instalar_arranque(runtime)
        cargar_runtime_ahora(runtime)


def gamemode():
    clase, ruta_ok = None, None
    for ruta in ("/Game/ThirdPerson/Blueprints/BP_ThirdPersonGameMode",
                 "/Game/ThirdPersonBP/Blueprints/ThirdPersonGameMode"):
        try:
            if ASSETS.does_asset_exist(ruta):
                clase = ASSETS.load_blueprint_class(ruta)
                if clase:
                    ruta_ok = ruta
                    break
        except Exception as exc:  # noqa: BLE001
            aviso("probando %s: %r" % (ruta, exc))
    if clase is None:
        try:
            registro = unreal.AssetRegistryHelpers.get_asset_registry()
            for dato in registro.get_assets_by_path("/Game", recursive=True):
                if "ThirdPersonGameMode" in str(dato.asset_name):
                    clase = ASSETS.load_blueprint_class(str(dato.package_name))
                    if clase:
                        ruta_ok = str(dato.package_name)
                        break
        except Exception as exc:  # noqa: BLE001
            aviso("Asset Registry: %r" % (exc,))
    if clase is None:
        aviso("No se encontró BP_ThirdPersonGameMode: se usa el GameMode del proyecto.")
        return
    mundo = EDITOR.get_editor_world() if EDITOR else unreal.EditorLevelLibrary.get_editor_world()
    mundo.get_world_settings().set_editor_property("default_game_mode", clase)
    info("GameMode del nivel = " + ruta_ok)


def _guardar_uno(ruta):
    try:
        return bool(ASSETS.save_asset(ruta, False))
    except Exception as exc:  # noqa: BLE001
        aviso("save_asset(%s): %r" % (ruta, exc))
        return False


def guardar():
    """Guarda SOLO L_Salas20, los materiales de /Game/Salas20/Materiales y los Blueprints que han
    compilado bien en esta ejecución. Nunca un save_directory de /Game/Salas20 entero (eso
    escribiría la sonda o un BP a medias)."""
    ok_nivel = NIVELES.save_current_level()
    if not ok_nivel:
        ok_nivel = _guardar_uno(NIVEL)
    if not ok_nivel:
        error("No se pudo guardar el nivel %s (guárdalo a mano: File > Save Current Level)." % NIVEL)
    try:
        ok_mat = ASSETS.save_directory("/Game/Salas20/Materiales", True, True)
    except Exception as exc:  # noqa: BLE001
        ok_mat = False
        aviso("save_directory(/Game/Salas20/Materiales): %r" % (exc,))
    if not ok_mat:
        aviso("No se pudieron guardar todos los materiales de /Game/Salas20/Materiales.")
    bps = []
    try:
        import bp_salas20 as _bp
        bps = sorted(_bp.paquetes_para_guardar())
    except Exception as exc:  # noqa: BLE001
        aviso("no se pudo consultar la lista de BP compilados: %r" % (exc,))
    ok_bp = True
    for ruta in bps:
        if not _guardar_uno(ruta):
            ok_bp = False
            aviso("No se pudo guardar el Blueprint compilado " + ruta)
    if ok_nivel:
        extra = []
        if not ok_mat:
            extra.append("materiales con aviso")
        if bps:
            extra.append("BP compilados: " + ", ".join(bps))
        info("Nivel guardado: " + NIVEL + ((" (" + "; ".join(extra) + ")") if extra else ""))


def principal():
    info("Integrador de L_Salas20 (UE %s). No se toca /Game/Sala/L_Sala ni el mapa de inicio." % (
        unreal.SystemLibrary.get_engine_version() if hasattr(unreal, "SystemLibrary") else "?"))
    if ACTORES is None or NIVELES is None or ASSETS is None:
        error("Faltan subsistemas del editor. ¿Python Editor Script Plugin activo?")
        return
    if paso("Geometría (Deidara)", geometria) is None:
        error("Sin geometría no se sigue (el nivel NO se ha guardado con extras).")
        return
    paso("PostProcess manual", postproceso)
    paso("Refuerzo de luz por sala", reforzar_luz)
    modo_bp = paso("Plan A: Blueprints", plan_a)
    if modo_bp:
        unreal.log("SALAS20 MODO=BP")
        info("MODO=BP: la lógica de juego son BP_GestorSalas y BP_Portal (valen en PIE, -game y empaquetado).")
    else:
        paso("Visuales de portal (plan B)", visuales_portal)
        unreal.log("SALAS20 MODO=PY")
        info("MODO=PY: plan B. La lógica es salas20_runtime.py (solo con el editor y Play in Editor); "
             "ver README.")
    paso("Arranque automático del respaldo", gestionar_arranque, bool(modo_bp))
    paso("GameMode", gamemode)
    paso("Guardar", guardar)
    info("Resumen: %d avisos, %d errores." % (len(_avisos), len(_errores)))
    if _errores:
        unreal.log_error("[%s] TERMINÓ CON ERRORES (ver arriba)." % PREFIJO_LOG)
    else:
        info("LISTO (MODO=%s). Abre L_Salas20 y pulsa Play. %s" % (
            "BP" if modo_bp else "PY",
            "" if modo_bp else "El respaldo ya está cargado en esta sesión y se cargará solo al abrir el editor."))


if not os.environ.get("SALAS20_SOLO_IMPORTAR"):
    principal()

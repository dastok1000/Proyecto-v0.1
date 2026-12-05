# -*- coding: utf-8 -*-
"""
generar_salas20.py - KO-18 · Generador de las 20 salas de «L_Salas20» (Deidara).

Python de EDITOR de Unreal Engine 5.8.4 (sin C++, sin Visual Studio).
Ejecutar dentro del editor:  Tools > Execute Python Script...  ->  este fichero.
Filtrar el Output Log por «GenerarSalas20».

Sigue partes/../CONTRATO.md (SHA-256 9f8430b2...bf295 (v2, con el anexo de las 23:17)). Donde el contrato y el encargo
difieren, manda el contrato (ver NOTAS.md).

Qué hace (cm; 1 uu = 1 cm):
  * Mapa /Game/Salas20/L_Salas20: se carga si existe, se crea si no. NUNCA toca L_Sala.
  * Sala i (0..19): centro X=(i%5)*2000, Y=(i//5)*2000, Z=0. Interior 800x800x400, con
    suelo, 4 paredes y techo (sin puertas).
  * Baldosa 200x200 en el centro del suelo, con material de color único (tabla de 20).
  * PE_i: TargetPoint en el centro, Z=100, tag Entrada_i.
  * PP_i_k (k=0..4): 5 TargetPoint junto a paredes/esquinas, tags PuntoPortal, Sala_i y K_k (anexo 23:17).
  * TODO actor generado lleva el tag Salas20Gen.
  * Extras (desactivables con las constantes de abajo): 1 PointLight por sala y 1 PlayerStart.
Idempotente: al empezar borra SOLO los actores con tag Salas20Gen del mapa L_Salas20 y regenera.

Colores de baldosas: lee partes/tobi/paleta.json (u otra ruta, ver buscar_paleta); si no existe o
no es válida, usa la tabla provisional (paleta_provisional.json o la copia embebida PALETA_PROVISIONAL).

Llamadas a la API de UE marcadas [NO VERIFICADO]: no se han podido probar, en la caja no hay Unreal.
"""

import json
import math
import os
import unicodedata

import unreal

# ----------------------------------------------------------------------------
# Parámetros (según CONTRATO.md)
# ----------------------------------------------------------------------------
NIVEL = "/Game/Salas20/L_Salas20"
CARPETA = "/Game/Salas20"
CARPETA_MATERIALES = "/Game/Salas20/Materiales"
NIVEL_PROHIBIDO = "L_Sala"          # nombre del mapa que NO se toca (/Game/Sala/L_Sala)
ETIQUETA = "Salas20Gen"
TAG_PUNTO_PORTAL = "PuntoPortal"
CARPETA_OUTLINER = "Salas20"
PREFIJO_LOG = "GenerarSalas20"

N_SALAS = 20
COLUMNAS = 5
PASO = 2000.0            # distancia entre centros (X=(i%5)*2000, Y=(i//5)*2000)
INTERIOR = 800.0         # lado interior
ALTO = 400.0             # alto interior
GROSOR = 20.0            # grosor de suelo, paredes y techo (hacia fuera del interior)
BALDOSA = 200.0          # lado de la baldosa
BALDOSA_ALTO = 2.0
PE_Z = 100.0
N_PP = 5
PP_OFFSET = 320.0        # a 80 cm de cada pared
# 4 esquinas + 1 punto a mitad de la pared norte (+Y). Ninguno cerca del centro (PE) ni de la baldosa.
PP_LOCALES = [(-PP_OFFSET, -PP_OFFSET), (PP_OFFSET, -PP_OFFSET),
              (-PP_OFFSET, PP_OFFSET), (PP_OFFSET, PP_OFFSET), (0.0, PP_OFFSET)]
PP_Z = 100.0

CON_LUZ = True           # extra: una PointLight por sala (sin ella la sala cerrada queda a oscuras)
CON_PLAYER_START = True  # extra: PlayerStart en el PE de la sala 0
LUZ_LUMENES = 8000.0
LUZ_RADIO = 700.0
COMPROBAR_MAPA_ACTIVO = True   # aborta si el mapa abierto no es L_Salas20 antes de borrar/crear nada

# Tabla provisional embebida (copia de paleta_provisional.json; el test comprueba que coinciden).
# PROVISIONAL: no es la paleta definitiva de Tobi.
NEUTROS_PROVISIONALES = {"paredes": "#9A968E", "suelo": "#5C5853", "techo": "#C9C6BF"}
PALETA_PROVISIONAL = [
    ("Rojo", "#e6194b"), ("Verde", "#3cb44b"), ("Amarillo", "#ffe119"), ("Azul", "#4363d8"),
    ("Naranja", "#f58231"), ("Morado", "#911eb4"), ("Cian", "#42d4f4"), ("Magenta", "#f032e6"),
    ("Lima", "#bfef45"), ("Rosa", "#fabed4"), ("Turquesa", "#469990"), ("Lavanda", "#dcbeff"),
    ("Marrón", "#9a6324"), ("Granate", "#800000"), ("Menta", "#aaffc3"), ("Oliva", "#808000"),
    ("Albaricoque", "#ffd8b1"), ("Azul marino", "#000075"), ("Gris", "#808080"), ("Negro", "#1a1a1a"),
]

# ----------------------------------------------------------------------------
# Log
# ----------------------------------------------------------------------------
_avisos, _errores = [], []


def info(msg):
    unreal.log("[%s] %s" % (PREFIJO_LOG, msg))


def aviso(msg):
    _avisos.append(msg)
    unreal.log_warning("[%s] AVISO: %s" % (PREFIJO_LOG, msg))


def error(msg):
    _errores.append(msg)
    unreal.log_error("[%s] ERROR: %s" % (PREFIJO_LOG, msg))


# ----------------------------------------------------------------------------
# Geometría pura (sin API de UE; la usa también el test)
# ----------------------------------------------------------------------------
def centro_sala(i):
    return ((i % COLUMNAS) * PASO, (i // COLUMNAS) * PASO)


def nombre_pe(i):
    return "PE_%d" % i


def nombre_pp(i, k):
    return "PP_%d_%d" % (i, k)


def tag_entrada(i):
    return "Entrada_%d" % i


def tag_sala(i):
    return "Sala_%d" % i


def piezas_sala(i):
    """Lista de (nombre, centro(x,y,z), tamaño(x,y,z)) de suelo, 4 paredes y techo (interior intacto)."""
    cx, cy = centro_sala(i)
    g, lado, h = GROSOR, INTERIOR, ALTO
    total = lado + 2 * g
    return [
        ("Sala%02d_Suelo" % i, (cx, cy, -g / 2), (total, total, g)),
        ("Sala%02d_Techo" % i, (cx, cy, h + g / 2), (total, total, g)),
        ("Sala%02d_ParedN" % i, (cx, cy + lado / 2 + g / 2, h / 2), (total, g, h)),
        ("Sala%02d_ParedS" % i, (cx, cy - lado / 2 - g / 2, h / 2), (total, g, h)),
        ("Sala%02d_ParedE" % i, (cx + lado / 2 + g / 2, cy, h / 2), (g, lado, h)),
        ("Sala%02d_ParedO" % i, (cx - lado / 2 - g / 2, cy, h / 2), (g, lado, h)),
    ]


# ----------------------------------------------------------------------------
# Paleta
# ----------------------------------------------------------------------------
def _hex_valido(h):
    if not isinstance(h, str) or len(h) != 7 or h[0] != "#":
        return False
    try:
        int(h[1:], 16)
    except ValueError:
        return False
    return True


def _hex_de(v):
    """«#RRGGBB» o {"hex": "#RRGGBB", ...} (formato de los neutros de Tobi)."""
    return v.get("hex") if isinstance(v, dict) else v


def _normalizar_paleta(datos):
    """Acepta el formato de Tobi y el provisional:
        {"colores":[{"nombre","hex", ["indice_sala"]} | ["nombre","#hex"], ...],
         "neutros":{"paredes","suelo","techo"}  (cada uno "#RRGGBB" o {"hex": "#RRGGBB"})}
    o una lista suelta de colores. Si las entradas traen «indice_sala» (0..19), se ordenan por él;
    si no, el orden de la lista es el índice de sala. Devuelve (lista[(nombre, hex)], neutros|None).
    Lanza ValueError si no es válida."""
    neutros = None
    if isinstance(datos, dict):
        neutros = datos.get("neutros")
        datos = datos.get("colores")
    if not isinstance(datos, list) or len(datos) != N_SALAS:
        raise ValueError("se esperaban %d colores" % N_SALAS)
    if all(isinstance(e, dict) and "indice_sala" in e for e in datos):
        if sorted(e["indice_sala"] for e in datos) != list(range(N_SALAS)):
            raise ValueError("indice_sala debe ser 0..%d sin repetir" % (N_SALAS - 1))
        datos = sorted(datos, key=lambda e: e["indice_sala"])
    res = []
    for n, e in enumerate(datos):
        if isinstance(e, dict):
            nombre, hx = e.get("nombre"), e.get("hex")
        elif isinstance(e, (list, tuple)) and len(e) == 2:
            nombre, hx = e
        else:
            raise ValueError("entrada %d con formato desconocido" % n)
        if not isinstance(nombre, str) or not nombre.strip():
            raise ValueError("entrada %d sin nombre" % n)
        if not _hex_valido(hx):
            raise ValueError("entrada %d: hex inválido %r" % (n, hx))
        res.append((nombre.strip(), hx.lower()))
    if len({h for _, h in res}) != N_SALAS:
        raise ValueError("hay colores repetidos")
    if len({n.lower() for n, _ in res}) != N_SALAS:
        raise ValueError("hay nombres repetidos")
    if neutros is not None:
        if not isinstance(neutros, dict):
            raise ValueError("«neutros» debe ser un objeto")
        norm = {}
        for c in ("paredes", "suelo", "techo"):
            h = _hex_de(neutros.get(c))
            if not _hex_valido(h):
                raise ValueError("neutros.%s sin hex #RRGGBB válido" % c)
            norm[c] = h
        neutros = norm
    return res, neutros


def _carpeta_script():
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except NameError:
        return os.getcwd()


def candidatos_paleta():
    """Rutas donde se busca la paleta de Tobi, por orden. SALAS20_PALETA manda si está definida."""
    aqui = _carpeta_script()
    c = []
    if os.environ.get("SALAS20_PALETA"):
        c.append(os.environ["SALAS20_PALETA"])
    c.append(os.path.join(aqui, "..", "tobi", "paleta.json"))   # partes/deidara/../tobi
    c.append(os.path.join(aqui, "paleta.json"))                 # copiada junto al script
    return [os.path.normpath(p) for p in c]


def cargar_paleta():
    """Devuelve (colores, neutros, origen). Nunca falla: cae a la provisional."""
    for ruta in candidatos_paleta():
        if os.path.isfile(ruta):
            try:
                with open(ruta, "r", encoding="utf-8") as f:
                    colores, neutros = _normalizar_paleta(json.load(f))
                return colores, (neutros or NEUTROS_PROVISIONALES), "Tobi: " + ruta
            except Exception as exc:  # noqa: BLE001
                aviso("Paleta %s no válida (%r); se sigue buscando." % (ruta, exc))
    ruta_prov = os.path.join(_carpeta_script(), "paleta_provisional.json")
    if os.path.isfile(ruta_prov):
        try:
            with open(ruta_prov, "r", encoding="utf-8") as f:
                colores, neutros = _normalizar_paleta(json.load(f))
            aviso("USANDO PALETA PROVISIONAL (%s). Falta la de Tobi." % ruta_prov)
            return colores, (neutros or NEUTROS_PROVISIONALES), "provisional: " + ruta_prov
        except Exception as exc:  # noqa: BLE001
            aviso("paleta_provisional.json no válida (%r)." % (exc,))
    aviso("USANDO PALETA PROVISIONAL EMBEBIDA en el script. Falta la de Tobi.")
    return list(PALETA_PROVISIONAL), dict(NEUTROS_PROVISIONALES), "provisional: embebida"


# ----------------------------------------------------------------------------
# Utilidades de UE
# ----------------------------------------------------------------------------
def hex_a_lineal(hex_color):
    h = hex_color.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return unreal.LinearColor(lin(c[0]), lin(c[1]), lin(c[2]), 1.0)


def subsistema(nombre):
    cls = getattr(unreal, nombre, None)
    if cls is None:
        return None
    try:
        return unreal.get_editor_subsystem(cls)
    except Exception as exc:  # noqa: BLE001
        aviso("subsistema %s: %r" % (nombre, exc))
        return None


ACTORES = NIVELES = EDITOR = ASSETS = None
_estado = {"mallas": {}, "base": None, "cont": {}}


def iniciar_subsistemas():
    global ACTORES, NIVELES, EDITOR, ASSETS
    ACTORES = subsistema("EditorActorSubsystem")
    NIVELES = subsistema("LevelEditorSubsystem")
    EDITOR = subsistema("UnrealEditorSubsystem")
    ASSETS = subsistema("EditorAssetSubsystem") or getattr(unreal, "EditorAssetLibrary", None)
    return None not in (ACTORES, NIVELES, ASSETS)


def _es_prohibido(ruta):
    ult = str(ruta).replace("\\", "/").rstrip("/").split("/")[-1].split(".")[0]
    return ult == NIVEL_PROHIBIDO


def tags_de(actor):
    try:
        return [str(t) for t in actor.tags]
    except Exception:  # noqa: BLE001
        try:
            return [str(t) for t in actor.get_editor_property("tags")]
        except Exception:  # noqa: BLE001
            return []


def tiene_etiqueta(actor):
    return ETIQUETA in tags_de(actor)


def mapa_activo():
    """Ruta del paquete del mapa abierto (p. ej. /Game/Salas20/L_Salas20) o None. [NO VERIFICADO]"""
    candidatos = []
    try:
        candidatos.append(EDITOR.get_editor_world())
    except Exception:  # noqa: BLE001
        pass
    for mundo in candidatos:
        try:
            return str(mundo.get_path_name()).split(".")[0].split(":")[0]
        except Exception:  # noqa: BLE001
            pass
    return None


# ----------------------------------------------------------------------------
# Materiales (propios de Salas20, en /Game/Salas20/Materiales)
# ----------------------------------------------------------------------------
def material_base():
    if _estado["base"] is not None:
        return _estado["base"]
    ruta = CARPETA_MATERIALES + "/M_Salas20Base"
    if ASSETS.does_asset_exist(ruta):
        mat = ASSETS.load_asset(ruta)
        if mat:
            _estado["base"] = mat
            return mat
    mel = unreal.MaterialEditingLibrary
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        "M_Salas20Base", CARPETA_MATERIALES, unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError("create_asset devolvió None para M_Salas20Base")
    col = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -500, -150)
    col.set_editor_property("parameter_name", "ColorBase")
    col.set_editor_property("default_value", unreal.LinearColor(0.8, 0.8, 0.8, 1.0))
    mel.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rug = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -500, 50)
    rug.set_editor_property("parameter_name", "Rugosidad")
    rug.set_editor_property("default_value", 0.8)
    mel.connect_material_property(rug, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    ASSETS.save_loaded_asset(mat)
    _estado["base"] = mat
    info("Material base creado: " + ruta)
    return mat


def instancia(nombre, hex_color, rugosidad=0.8):
    """MI_<nombre>: se reutiliza si existe y se actualiza el color (así la paleta nueva de Tobi se aplica)."""
    try:
        base = material_base()
        mel = unreal.MaterialEditingLibrary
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
        mel.set_material_instance_vector_parameter_value(inst, "ColorBase", hex_a_lineal(hex_color))
        mel.set_material_instance_scalar_parameter_value(inst, "Rugosidad", float(rugosidad))
        mel.update_material_instance(inst)
        ASSETS.save_loaded_asset(inst)
        return inst
    except Exception as exc:  # noqa: BLE001
        aviso("Material %s no disponible (%r): se usará el material por defecto." % (nombre, exc))
        return None


def crear_materiales(colores, neutros):
    m = {
        "pared": instancia("Pared", neutros["paredes"], 0.95),
        "suelo": instancia("Suelo", neutros["suelo"], 0.7),
        "techo": instancia("Techo", neutros["techo"], 0.95),
        "baldosas": [instancia("Baldosa_%02d" % i, hx, 0.55) for i, (_n, hx) in enumerate(colores)],
    }
    info("Materiales listos: pared, suelo, techo y %d baldosas." % len(colores))
    return m


# ----------------------------------------------------------------------------
# Nivel
# ----------------------------------------------------------------------------
def preparar_nivel():
    """Carga L_Salas20 si existe (y borra los actores con Salas20Gen) o la crea. Devuelve nº borrados."""
    if _es_prohibido(NIVEL) or not NIVEL.startswith(CARPETA + "/"):
        raise RuntimeError("ruta de nivel no permitida: %s" % NIVEL)
    for carpeta in (CARPETA, CARPETA_MATERIALES):
        if not ASSETS.does_directory_exist(carpeta):
            ASSETS.make_directory(carpeta)
    if ASSETS.does_asset_exist(NIVEL):
        info("L_Salas20 ya existe: se carga.")
        if not NIVELES.load_level(NIVEL):
            raise RuntimeError("load_level(%s) devolvió False" % NIVEL)
    else:
        if not NIVELES.new_level(NIVEL):
            raise RuntimeError("new_level(%s) devolvió False" % NIVEL)
        info("Mapa nuevo creado: " + NIVEL)
    # Guardia: no borrar ni crear nada si el mapa abierto no es el nuestro (p. ej. sigue abierto L_Sala).
    if COMPROBAR_MAPA_ACTIVO:
        activo = mapa_activo()
        if activo is None:
            raise RuntimeError("no se pudo comprobar el mapa abierto; se aborta sin tocar nada")
        if _es_prohibido(activo) or activo != NIVEL:
            raise RuntimeError("el mapa abierto es %s y no %s; se aborta sin tocar nada" % (activo, NIVEL))
    previos = [a for a in ACTORES.get_all_level_actors() if tiene_etiqueta(a)]
    if previos:
        ACTORES.destroy_actors(previos)
    info("Actores Salas20Gen anteriores borrados: %d" % len(previos))
    return len(previos)


# ----------------------------------------------------------------------------
# Actores
# ----------------------------------------------------------------------------
def poner(clase, ubicacion, etiqueta, tags_extra=(), yaw=0.0):
    actor = ACTORES.spawn_actor_from_class(
        clase, unreal.Vector(*ubicacion), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
    if actor is None:
        raise RuntimeError("spawn_actor_from_class devolvió None (%s)" % etiqueta)
    for fn, arg in ((actor.set_actor_label, etiqueta), (actor.set_folder_path, CARPETA_OUTLINER)):
        try:
            fn(arg)
        except Exception as exc:  # noqa: BLE001
            aviso("%s: %r" % (etiqueta, exc))
    deseadas = [ETIQUETA] + [t for t in tags_extra if t != ETIQUETA]
    try:
        actor.set_editor_property("tags", [unreal.Name(t) for t in deseadas])
    except Exception as exc:  # noqa: BLE001
        error("No se pudieron poner los tags a %s (%r)" % (etiqueta, exc))
    if tags_de(actor) != deseadas:
        # Sin el tag Salas20Gen el actor no se podría borrar al regenerar: es un error grave.
        error("Tags de %s = %r, esperados %r" % (etiqueta, tags_de(actor), deseadas))
    _estado["cont"][etiqueta] = True
    return actor


def malla(nombre):
    if nombre not in _estado["mallas"]:
        m = ASSETS.load_asset("/Engine/BasicShapes/%s.%s" % (nombre, nombre))
        if m is None:
            raise RuntimeError("falta /Engine/BasicShapes/" + nombre)
        _estado["mallas"][nombre] = m
    return _estado["mallas"][nombre]


def bloque(etiqueta, centro, tam, mat, colision=True, tags_extra=()):
    """Cubo de /Engine/BasicShapes (100 cm) escalado a tam=(X,Y,Z) cm."""
    actor = poner(unreal.StaticMeshActor, centro, etiqueta, tags_extra)
    comp = actor.get_component_by_class(unreal.StaticMeshComponent)
    try:
        actor.root_component.set_mobility(unreal.ComponentMobility.STATIC)
    except Exception as exc:  # noqa: BLE001
        aviso("mobility %s: %r" % (etiqueta, exc))
    comp.set_static_mesh(malla("Cube"))
    actor.set_actor_scale3d(unreal.Vector(tam[0] / 100.0, tam[1] / 100.0, tam[2] / 100.0))
    if mat is not None:
        comp.set_material(0, mat)
    if not colision:
        try:
            comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        except Exception as exc:  # noqa: BLE001
            aviso("Sin colisión no aplicado a %s: %r" % (etiqueta, exc))
    return actor


def etiqueta_color(nombre):
    """«Azul marino» -> «Azulmarino»; «rosa pálido» -> «rosapalido» (etiquetas de actor solo ASCII)."""
    sin_tildes = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii")
    return "".join(ch for ch in sin_tildes if ch.isalnum())


def construir_sala(i, nombre_color, m):
    cx, cy = centro_sala(i)
    clave = {"suelo": "suelo", "techo": "techo"}
    for nombre, centro, tam in piezas_sala(i):
        tipo = nombre.rsplit("_", 1)[1].lower()
        mat = m[clave.get(tipo, "pared")]
        bloque(nombre, centro, tam, mat, tags_extra=("Geometria",))
    # Baldosa 200x200 (sin colisión) en el centro del suelo (cara superior del suelo en Z=0).
    bloque("Sala%02d_Baldosa_%s" % (i, etiqueta_color(nombre_color)), (cx, cy, BALDOSA_ALTO / 2.0),
           (BALDOSA, BALDOSA, BALDOSA_ALTO), m["baldosas"][i], colision=False,
           tags_extra=("Baldosa", "Baldosa_%d" % i))
    # PE_i
    poner(unreal.TargetPoint, (cx, cy, PE_Z), nombre_pe(i), (tag_entrada(i),))
    # PP_i_k
    for k, (dx, dy) in enumerate(PP_LOCALES):
        yaw = math.degrees(math.atan2(-dy, -dx))   # mirando al centro de la sala
        poner(unreal.TargetPoint, (cx + dx, cy + dy, PP_Z), nombre_pp(i, k),
              (TAG_PUNTO_PORTAL, tag_sala(i), "K_%d" % k), yaw=yaw)
    if CON_LUZ:
        luz = poner(unreal.PointLight, (cx, cy, ALTO - 70.0), "Sala%02d_Luz" % i, ("Luz",))
        try:
            comp = luz.get_component_by_class(unreal.LocalLightComponent)
            comp.set_mobility(unreal.ComponentMobility.MOVABLE)
            comp.set_editor_property("intensity_units", unreal.LightUnits.LUMENS)
            comp.set_editor_property("intensity", LUZ_LUMENES)
            comp.set_editor_property("attenuation_radius", LUZ_RADIO)
            comp.set_editor_property("cast_shadows", False)
        except Exception as exc:  # noqa: BLE001
            aviso("Luz de la sala %d no configurada del todo: %r" % (i, exc))


def contar_esperados():
    por_sala = 6 + 1 + 1 + N_PP + (1 if CON_LUZ else 0)
    return por_sala * N_SALAS + (1 if CON_PLAYER_START else 0)


def principal():
    info("Generando %s (UE %s). No se toca L_Sala." % (NIVEL, _version()))
    if not iniciar_subsistemas():
        error("Faltan subsistemas del editor (EditorActorSubsystem/LevelEditorSubsystem/EditorAssetSubsystem). "
              "¿Está activo el plugin Python Editor Script?")
        return False
    colores, neutros, origen = cargar_paleta()
    info("Paleta: " + origen)
    try:
        preparar_nivel()
        m = crear_materiales(colores, neutros)
        for i in range(N_SALAS):
            construir_sala(i, colores[i][0], m)
        if CON_PLAYER_START:
            cx, cy = centro_sala(0)
            poner(unreal.PlayerStart, (cx, cy, PE_Z), "PlayerStart_Sala0", yaw=90.0)
    except Exception as exc:  # noqa: BLE001
        error("La generación falló: %r" % (exc,))
    generados = [a for a in ACTORES.get_all_level_actors() if tiene_etiqueta(a)] if ACTORES else []
    esperados = contar_esperados()
    info("Actores con tag %s: %d (esperados %d)" % (ETIQUETA, len(generados), esperados))
    if _errores or len(generados) != esperados:
        if len(generados) != esperados and not _errores:
            error("Recuento distinto del esperado.")
        unreal.log_error("[%s] TERMINÓ CON ERRORES: el mapa NO se guarda (revisa el log y reejecuta)." % PREFIJO_LOG)
        return False
    if not NIVELES.save_current_level():
        aviso("save_current_level devolvió False: guarda el mapa a mano (Ctrl+S).")
    else:
        info("Mapa guardado: " + NIVEL)
    info("LISTO (%d avisos). Paleta: %s" % (len(_avisos), origen))
    return True


def _version():
    try:
        return unreal.SystemLibrary.get_engine_version()
    except Exception:  # noqa: BLE001
        return "?"


if not os.environ.get("SALAS20_SOLO_IMPORTAR"):
    principal()

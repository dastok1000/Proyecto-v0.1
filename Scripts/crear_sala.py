# -*- coding: utf-8 -*-
"""
crear_sala.py  -  Genera la sala interior «L_Sala» en el proyecto Unreal «Proyecto».

Se ejecuta DENTRO del editor de Unreal Engine 5 (probado en papel contra la API
Python publicada de UE 5.6-5.8; no necesita C++ ni Visual Studio):

    Tools > Execute Python Script...  ->  elegir este fichero

Qué hace (todo en centímetros, 1 uu = 1 cm):
  * Nivel nuevo  /Game/Sala/L_Sala   (si ya existe, se abre y se borran SOLO los
    actores que este script creó antes: llevan la etiqueta «SalaGen»).
  * Suelo 40 m x 30 m (interior 4000 x 3000), paredes de 6 m, techo a 6 m.
  * Dos aberturas (puerta de 4 m x 4,2 m) al sur y al este que dan a dos
    hornacinas de 8 m x 6 m; 4 columnas; 2 mesas, cajas, esferas y una escalera.
  * Iluminación: 6 Rect Lights de techo, 6 Point Lights, SkyLight y un
    PostProcessVolume global con exposición automática suave.
  * Materiales sencillos (instancias de un material padre) con la paleta Pliego.
  * PlayerStart en el centro y GameMode del nivel = BP_ThirdPersonGameMode.

El script es defensivo: cada paso va dentro de try/except y avisa en el Output
Log (filtrar por «CrearSala»). Se puede ejecutar varias veces sin duplicar nada.
"""

import math
import unreal

# ----------------------------------------------------------------------------
# Parámetros (todo ajustable aquí arriba)
# ----------------------------------------------------------------------------
PROYECTO = "Proyecto"                     # solo informativo (nombre del proyecto)
CARPETA_SALA = "/Game/Sala"
CARPETA_MATERIALES = "/Game/Sala/Materiales"
NIVEL = "/Game/Sala/L_Sala"
ETIQUETA = "SalaGen"                      # tag de los actores generados
CARPETA_OUTLINER = "Sala"                 # carpeta en el World Outliner
PREFIJO_LOG = "CrearSala"

MEDIO_X = 2000.0     # medio ancho  (suelo interior 40 m)
MEDIO_Y = 1500.0     # medio fondo  (suelo interior 30 m)
ALTO = 600.0         # altura de las paredes (6 m)
GROSOR = 40.0        # grosor de muros, suelo y techo
PUERTA_ANCHO = 400.0
PUERTA_ALTO = 420.0
HORNACINA_ANCHO = 800.0
HORNACINA_FONDO = 600.0

# Luces: unidades en lúmenes (más fácil de razonar que candelas)
LUZ_TECHO_LUMENES = 9000.0
LUZ_PUNTUAL_LUMENES = 2500.0
LUZ_HORNACINA_LUMENES = 3000.0
EXPOSICION_BIAS = 0.5   # EV de compensación (+ más claro). Sube/baja si sale oscuro/quemado.

# Paleta del STYLE-GUIDE.md de estilo-arte (Pliego)
PALETA = {
    "crema": "#efe6d6",
    "hueso": "#e6ddcf",
    "kraft": "#d2ab78",
    "kraft_oscuro": "#a97c4a",
    "metal": "#c9d0d6",
    "mesa": "#f5f1ea",
    "naranja": "#c4572e",
    "azul_oficina": "#8fb3d9",
    "rojo_grapa": "#e1483b",
    "amarillo_posit": "#ffe14f",
    "rosa_chicle": "#ff4fa3",
    "verde_hoja": "#7fb069",
    "sol_dia": "#fff4d6",
    "lampara": "#ffd98a",
}

# ----------------------------------------------------------------------------
# Utilidades de log y de seguridad
# ----------------------------------------------------------------------------
_avisos = []
_errores = []


def info(msg):
    unreal.log("[%s] %s" % (PREFIJO_LOG, msg))


def aviso(msg):
    _avisos.append(msg)
    unreal.log_warning("[%s] AVISO: %s" % (PREFIJO_LOG, msg))


def error(msg):
    _errores.append(msg)
    unreal.log_error("[%s] ERROR: %s" % (PREFIJO_LOG, msg))


def paso(nombre, fn, *args, **kwargs):
    """Ejecuta fn dentro de try/except. Devuelve su resultado o None si falla."""
    try:
        info("== %s ==" % nombre)
        return fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001  (queremos capturar todo y seguir)
        error("%s falló: %r" % (nombre, exc))
        return None


def hex_a_lineal(hex_color, mezcla_con=None, t=0.0):
    """'#rrggbb' sRGB -> unreal.LinearColor (lineal). Si mezcla_con, mezcla en sRGB."""
    def parse(h):
        h = h.lstrip("#")
        return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    c = parse(hex_color)
    if mezcla_con:
        d = parse(mezcla_con)
        c = [c[i] * (1 - t) + d[i] * t for i in range(3)]

    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return unreal.LinearColor(lin(c[0]), lin(c[1]), lin(c[2]), 1.0)


def hex_a_color8(hex_color):
    """'#rrggbb' -> unreal.Color (8 bits, sRGB) para light_color."""
    h = hex_color.lstrip("#")
    return unreal.Color(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)


def obtener_subsistema(nombre_clase):
    cls = getattr(unreal, nombre_clase, None)
    if cls is None:
        return None
    try:
        return unreal.get_editor_subsystem(cls)
    except Exception as exc:  # noqa: BLE001
        aviso("No se pudo obtener el subsistema %s: %r" % (nombre_clase, exc))
        return None


# Subsistemas (UE 5.x). EditorLevelLibrary / EditorAssetLibrary están obsoletos.
ACTORES = obtener_subsistema("EditorActorSubsystem")
NIVELES = obtener_subsistema("LevelEditorSubsystem")
UNREAL_EDITOR = obtener_subsistema("UnrealEditorSubsystem")
# EditorAssetSubsystem; si no existiera, caemos a EditorAssetLibrary (métodos de clase).
ASSETS = obtener_subsistema("EditorAssetSubsystem") or getattr(unreal, "EditorAssetLibrary", None)
MEL = unreal.MaterialEditingLibrary


def mundo_editor():
    if UNREAL_EDITOR is not None:
        return UNREAL_EDITOR.get_editor_world()
    return unreal.EditorLevelLibrary.get_editor_world()  # solo respaldo (obsoleto)


# ----------------------------------------------------------------------------
# Materiales
# ----------------------------------------------------------------------------
_material_base = None
_instancias = {}


def asegurar_material_base():
    """M_SalaBase: parámetros ColorBase, Rugosidad y Emisivo. Se reutiliza si existe."""
    global _material_base
    ruta = CARPETA_MATERIALES + "/M_SalaBase"
    if ASSETS.does_asset_exist(ruta):
        _material_base = ASSETS.load_asset(ruta)
        if _material_base:
            info("Material base existente reutilizado: %s" % ruta)
            return _material_base
    herramientas = unreal.AssetToolsHelpers.get_asset_tools()
    mat = herramientas.create_asset("M_SalaBase", CARPETA_MATERIALES,
                                    unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError("create_asset devolvió None para M_SalaBase")

    color = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -500, -150)
    color.set_editor_property("parameter_name", "ColorBase")
    color.set_editor_property("default_value", unreal.LinearColor(0.8, 0.75, 0.65, 1.0))
    MEL.connect_material_property(color, "", unreal.MaterialProperty.MP_BASE_COLOR)

    rugo = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -500, 50)
    rugo.set_editor_property("parameter_name", "Rugosidad")
    rugo.set_editor_property("default_value", 0.85)
    MEL.connect_material_property(rugo, "", unreal.MaterialProperty.MP_ROUGHNESS)

    emi = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -500, 250)
    emi.set_editor_property("parameter_name", "Emisivo")
    emi.set_editor_property("default_value", unreal.LinearColor(0.0, 0.0, 0.0, 1.0))
    MEL.connect_material_property(emi, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    MEL.recompile_material(mat)
    ASSETS.save_loaded_asset(mat)
    _material_base = mat
    info("Material base creado: %s" % ruta)
    return mat


def material(nombre, hex_color, rugosidad=0.85, emisivo=None, mezcla_con=None, t=0.0):
    """Instancia MI_<nombre> del material base. Devuelve el asset o None si falla."""
    if nombre in _instancias:
        return _instancias[nombre]
    inst = None
    try:
        if _material_base is None:
            raise RuntimeError("no hay material base")
        ruta = "%s/MI_%s" % (CARPETA_MATERIALES, nombre)
        if ASSETS.does_asset_exist(ruta):
            inst = ASSETS.load_asset(ruta)
        else:
            herramientas = unreal.AssetToolsHelpers.get_asset_tools()
            inst = herramientas.create_asset("MI_" + nombre, CARPETA_MATERIALES,
                                             unreal.MaterialInstanceConstant,
                                             unreal.MaterialInstanceConstantFactoryNew())
        if inst is None:
            raise RuntimeError("no se pudo crear/cargar " + ruta)
        inst.set_editor_property("parent", _material_base)
        MEL.set_material_instance_vector_parameter_value(
            inst, "ColorBase", hex_a_lineal(hex_color, mezcla_con, t))
        MEL.set_material_instance_scalar_parameter_value(inst, "Rugosidad", float(rugosidad))
        if emisivo is not None:
            MEL.set_material_instance_vector_parameter_value(
                inst, "Emisivo", hex_a_lineal(emisivo))
        else:
            MEL.set_material_instance_vector_parameter_value(
                inst, "Emisivo", unreal.LinearColor(0.0, 0.0, 0.0, 1.0))
        MEL.update_material_instance(inst)
        ASSETS.save_loaded_asset(inst)
    except Exception as exc:  # noqa: BLE001
        aviso("Material %s no disponible (%r); se usará el material por defecto." % (nombre, exc))
        inst = None
    _instancias[nombre] = inst
    return inst


def crear_materiales():
    asegurar_material_base()
    P = PALETA
    m = {}
    m["suelo"] = material("Suelo", P["hueso"], 0.7)
    m["tira"] = material("SueloTira", P["kraft"], 0.8, mezcla_con=P["hueso"], t=0.55)
    m["pared"] = material("Pared", P["crema"], 0.95)
    m["pared_azul"] = material("ParedAzul", P["azul_oficina"], 0.95, mezcla_con=P["crema"], t=0.55)
    m["techo"] = material("Techo", P["mesa"], 0.95)
    m["panel_luz"] = material("PanelLuz", P["sol_dia"], 0.5, emisivo=P["sol_dia"])
    m["kraft"] = material("Kraft", P["kraft"], 0.9)
    m["kraft_oscuro"] = material("KraftOscuro", P["kraft_oscuro"], 0.9)
    m["metal"] = material("Metal", P["metal"], 0.45)
    m["naranja"] = material("Naranja", P["naranja"], 0.9)
    m["azul"] = material("AzulOficina", P["azul_oficina"], 0.85)
    m["rojo"] = material("RojoGrapa", P["rojo_grapa"], 0.85)
    m["amarillo"] = material("AmarilloPosit", P["amarillo_posit"], 0.85)
    m["rosa"] = material("RosaChicle", P["rosa_chicle"], 0.85)
    m["verde"] = material("VerdeHoja", P["verde_hoja"], 0.9)
    m["farol"] = material("Farolillo", P["lampara"], 0.5, emisivo=P["lampara"])
    return m


# ----------------------------------------------------------------------------
# Nivel
# ----------------------------------------------------------------------------
def tiene_etiqueta(actor):
    try:
        return actor.actor_has_tag(unreal.Name(ETIQUETA))
    except Exception:  # noqa: BLE001
        try:
            return unreal.Name(ETIQUETA) in actor.get_editor_property("tags")
        except Exception:  # noqa: BLE001
            return False


def borrar_actores_previos():
    previos = [a for a in ACTORES.get_all_level_actors() if tiene_etiqueta(a)]
    if previos:
        ACTORES.destroy_actors(previos)
    info("Actores de ejecuciones anteriores borrados: %d" % len(previos))


def preparar_nivel():
    if not ASSETS.does_directory_exist(CARPETA_SALA):
        ASSETS.make_directory(CARPETA_SALA)
    if not ASSETS.does_directory_exist(CARPETA_MATERIALES):
        ASSETS.make_directory(CARPETA_MATERIALES)

    if ASSETS.does_asset_exist(NIVEL):
        info("L_Sala ya existe: se abre y se limpian los actores anteriores.")
        if NIVELES.load_level(NIVEL):
            borrar_actores_previos()
            return True
        aviso("No se pudo abrir L_Sala existente; se borra y se recrea.")
        ASSETS.delete_asset(NIVEL)
    if not NIVELES.new_level(NIVEL):
        raise RuntimeError("new_level(%s) devolvió False" % NIVEL)
    info("Nivel nuevo creado: %s" % NIVEL)
    return True


def poner(clase, ubicacion, etiqueta, pitch=0.0, yaw=0.0, roll=0.0):
    """Crea un actor, lo etiqueta y lo mete en la carpeta del Outliner."""
    actor = ACTORES.spawn_actor_from_class(
        clase, unreal.Vector(*ubicacion), unreal.Rotator(roll=roll, pitch=pitch, yaw=yaw))
    if actor is None:
        raise RuntimeError("spawn_actor_from_class devolvió None (%s)" % etiqueta)
    try:
        actor.set_actor_label(etiqueta)
    except Exception:  # noqa: BLE001
        pass
    try:
        actor.set_folder_path(CARPETA_OUTLINER)
    except Exception:  # noqa: BLE001
        pass
    try:
        actor.set_editor_property("tags", [unreal.Name(ETIQUETA)])
    except Exception as exc:  # noqa: BLE001
        aviso("No se pudo poner la etiqueta a %s (%r): re-ejecutar podría duplicarlo." % (etiqueta, exc))
    return actor


_mallas = {}


def malla(nombre):
    if nombre not in _mallas:
        m = ASSETS.load_asset("/Engine/BasicShapes/%s.%s" % (nombre, nombre))
        if m is None:
            raise RuntimeError("falta /Engine/BasicShapes/%s" % nombre)
        _mallas[nombre] = m
    return _mallas[nombre]


_contador = {"bloques": 0, "luces": 0}


def bloque(etiqueta, forma, centro, tam, mat, yaw=0.0, colision=True):
    """
    Pieza hecha con una malla de /Engine/BasicShapes (Cube, Cylinder o Sphere,
    todas de 100 cm). centro = (x, y, z) en cm; tam = (largo X, largo Y, alto Z) en cm.
    """
    actor = poner(unreal.StaticMeshActor, centro, etiqueta, yaw=yaw)
    comp = actor.get_component_by_class(unreal.StaticMeshComponent)
    try:
        actor.root_component.set_mobility(unreal.ComponentMobility.STATIC)
    except Exception:  # noqa: BLE001
        pass
    comp.set_static_mesh(malla(forma))
    actor.set_actor_scale3d(unreal.Vector(tam[0] / 100.0, tam[1] / 100.0, tam[2] / 100.0))
    if mat is not None:
        comp.set_material(0, mat)
    if not colision:
        try:
            comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        except Exception as exc:  # noqa: BLE001
            aviso("No se pudo quitar la colisión a %s: %r" % (etiqueta, exc))
    _contador["bloques"] += 1
    return actor


def caja(etiqueta, centro, tam, mat, yaw=0.0, colision=True):
    return bloque(etiqueta, "Cube", centro, tam, mat, yaw, colision)


# ----------------------------------------------------------------------------
# Geometría
# ----------------------------------------------------------------------------
def construir_suelo_y_techo(m):
    ancho = 2 * MEDIO_X + 2 * GROSOR
    fondo = 2 * MEDIO_Y + 2 * GROSOR
    caja("Suelo", (0, 0, -GROSOR / 2), (ancho, fondo, GROSOR), m["suelo"])
    caja("Techo", (0, 0, ALTO + GROSOR / 2), (ancho, fondo, GROSOR), m["techo"])

    # Tiras decorativas en el suelo (sin colisión) para notar el movimiento.
    z = 0.6
    n = 0
    for i in range(-3, 4):                      # tiras paralelas a Y, cada 5 m
        x = i * 500.0
        if abs(x) < MEDIO_X:
            caja("SueloTiraX_%d" % i, (x, 0, z), (16, 2 * MEDIO_Y, 1.2), m["tira"], colision=False)
            n += 1
    for j in range(-2, 3):                      # tiras paralelas a X, cada 5 m
        y = j * 500.0
        if abs(y) < MEDIO_Y:
            caja("SueloTiraY_%d" % j, (0, y, z), (2 * MEDIO_X, 16, 1.2), m["tira"], colision=False)
            n += 1
    info("Suelo 40x30 m, techo a 6 m y %d tiras de suelo." % n)


def muro(nombre, eje, fijo, a, b, huecos, mat):
    """
    Pared recta de grosor GROSOR y altura ALTO.
    eje 'x': la pared corre a lo largo de X en y=fijo; eje 'y': a lo largo de Y en x=fijo.
    a..b = tramo; huecos = lista de (centro, ancho, alto) con dintel encima.
    """
    def segmento(sufijo, s0, s1, z0, z1):
        largo = s1 - s0
        alto = z1 - z0
        if largo <= 0.5 or alto <= 0.5:
            return
        c = (s0 + s1) / 2.0
        zc = (z0 + z1) / 2.0
        if eje == "x":
            caja("%s_%s" % (nombre, sufijo), (c, fijo, zc), (largo, GROSOR, alto), mat)
        else:
            caja("%s_%s" % (nombre, sufijo), (fijo, c, zc), (GROSOR, largo, alto), mat)

    cursor = a
    for k, (centro, ancho, alto) in enumerate(sorted(huecos)):
        ini, fin = centro - ancho / 2.0, centro + ancho / 2.0
        segmento("tramo%d" % k, cursor, ini, 0.0, ALTO)
        segmento("dintel%d" % k, ini, fin, alto, ALTO)
        cursor = fin
    segmento("tramoFinal", cursor, b, 0.0, ALTO)


def construir_paredes(m):
    ex, ey, g = MEDIO_X, MEDIO_Y, GROSOR
    # Norte (+Y) y oeste (-X): cerradas.  Sur (-Y) y este (+X): una puerta cada una.
    muro("ParedNorte", "x", ey + g / 2, -ex - g, ex + g, [], m["pared"])
    muro("ParedSur", "x", -ey - g / 2, -ex - g, ex + g, [(0.0, PUERTA_ANCHO, PUERTA_ALTO)], m["pared"])
    muro("ParedOeste", "y", -ex - g / 2, -ey, ey, [], m["pared_azul"])
    muro("ParedEste", "y", ex + g / 2, -ey, ey, [(0.0, PUERTA_ANCHO, PUERTA_ALTO)], m["pared"])
    info("4 paredes de 6 m con 2 puertas de %d x %d cm." % (PUERTA_ANCHO, PUERTA_ALTO))


def construir_hornacina(nombre, direccion, m, mat_fondo):
    """
    Hornacina de HORNACINA_ANCHO x HORNACINA_FONDO detrás de una puerta.
    direccion 'sur' (hacia -Y) o 'este' (hacia +X). Se construye en coordenadas
    locales (u = hacia fuera, v = lateral) y se pasa a mundo.
    """
    if direccion == "sur":
        u0, sal, lat = MEDIO_Y, (0.0, -1.0), (1.0, 0.0)
    else:
        u0, sal, lat = MEDIO_X, (1.0, 0.0), (0.0, 1.0)
    g = GROSOR
    ini = u0 + g                     # cara exterior de la pared de la sala
    fin = ini + HORNACINA_FONDO      # cara interior del fondo
    medio_v = HORNACINA_ANCHO / 2.0

    def local(etq, uc, vc, zc, su, sv, sz, mat):
        x = sal[0] * uc + lat[0] * vc
        y = sal[1] * uc + lat[1] * vc
        # Si 'u' va a lo largo de X, el largo en X es su; si va a lo largo de Y, es sv.
        if abs(sal[0]) > 0.5:
            tam = (su, sv, sz)
        else:
            tam = (sv, su, sz)
        return caja("%s_%s" % (nombre, etq), (x, y, zc), tam, mat)

    ancho_total = HORNACINA_ANCHO + 2 * g
    largo_total = (fin + g) - ini          # empieza donde acaba el suelo/techo de la sala
    uc_total = (ini + fin + g) / 2.0
    local("Suelo", uc_total, 0, -g / 2, largo_total, ancho_total, g, m["suelo"])
    local("Techo", uc_total, 0, ALTO + g / 2, largo_total, ancho_total, g, m["techo"])
    local("Fondo", fin + g / 2, 0, ALTO / 2, g, ancho_total, ALTO, mat_fondo)
    for lado in (-1, 1):
        local("Lateral%+d" % lado, (ini + fin + g) / 2.0, lado * (medio_v + g / 2), ALTO / 2,
              fin + g - ini, g, ALTO, m["pared"])

    # Farolillo decorativo y luz cálida dentro de la hornacina
    uc = (ini + fin) / 2.0
    cx = sal[0] * uc
    cy = sal[1] * uc
    bloque("%s_Farolillo" % nombre, "Sphere", (cx, cy, 360), (70, 70, 70), m["farol"], colision=False)
    bloque("%s_Pedestal" % nombre, "Cylinder", (cx, cy, 45), (110, 110, 90), m["kraft_oscuro"])
    return (cx, cy)


def construir_hornacinas(m):
    centro_s = construir_hornacina("HornacinaSur", "sur", m, m["naranja"])
    centro_e = construir_hornacina("HornacinaEste", "este", m, m["azul"])
    info("2 hornacinas de %d x %d cm detrás de las puertas." % (HORNACINA_ANCHO, HORNACINA_FONDO))
    return [centro_s, centro_e]


def construir_columnas(m):
    n = 0
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * 1000.0, sy * 600.0
            bloque("Columna_%d" % n, "Cylinder", (x, y, ALTO / 2), (80, 80, ALTO), m["kraft"])
            bloque("ColumnaBase_%d" % n, "Cube", (x, y, 15), (100, 100, 30), m["kraft_oscuro"])
            n += 1
    info("4 columnas de 80 cm de diámetro y 6 m.")


def construir_mesa(nombre, x, y, yaw, m, largo=300.0, ancho=100.0, alto=75.0):
    grosor = 6.0
    caja("%s_Tablero" % nombre, (x, y, alto - grosor / 2), (largo, ancho, grosor), m["kraft"], yaw=yaw)
    rad = math.radians(yaw)
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    for i, (dx, dy) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1))):
        lx = dx * (largo / 2 - 8)
        ly = dy * (ancho / 2 - 8)
        wx = x + lx * cos_a - ly * sin_a
        wy = y + lx * sin_a + ly * cos_a
        caja("%s_Pata%d" % (nombre, i), (wx, wy, (alto - grosor) / 2), (8, 8, alto - grosor),
             m["kraft_oscuro"], yaw=yaw)


def construir_objetos(m):
    construir_mesa("MesaA", -1200.0, -800.0, 0.0, m)
    construir_mesa("MesaB", 1200.0, 800.0, 90.0, m)

    # Cajas apiladas (referencia de escala: 1 m, 70 cm, 50 cm)
    caja("Caja_Grande", (800, -700, 50), (100, 100, 100), m["kraft"], yaw=12)
    caja("Caja_Media", (810, -690, 135), (70, 70, 70), m["amarillo"], yaw=-20)
    caja("Caja_Pequena", (650, -560, 25), (50, 50, 50), m["rojo"], yaw=30)
    caja("Caja_Azul", (-700, 700, 40), (80, 80, 80), m["azul"], yaw=-15)
    caja("Caja_Verde", (-560, 760, 30), (60, 60, 60), m["verde"], yaw=25)
    caja("Caja_Metal", (300, 1000, 60), (120, 80, 120), m["metal"], yaw=0)

    # Esferas grandes para ver rodar la luz
    bloque("Esfera_Rosa", "Sphere", (-300, -900, 60), (120, 120, 120), m["rosa"])
    bloque("Esfera_Amarilla", "Sphere", (350, 450, 40), (80, 80, 80), m["amarillo"])

    # Escalera de 3 peldaños (20, 40 y 60 cm) contra la pared norte
    alturas = (20.0, 40.0, 60.0)
    profundidades = (240.0, 160.0, 80.0)
    borde_norte = MEDIO_Y - 5.0
    for i in range(3):
        caja("Escalon_%d" % (i + 1),
             (-1500.0, borde_norte - profundidades[i] / 2.0, alturas[i] / 2.0),
             (300.0, profundidades[i], alturas[i]), m["kraft_oscuro"] if i % 2 == 0 else m["kraft"])

    # Carteles de colores en la pared norte (toque Pliego, sin colisión)
    colores = (m["naranja"], m["azul"], m["amarillo"], m["verde"])
    for i, x in enumerate((-1200.0, -400.0, 400.0, 1200.0)):
        caja("Cartel_%d" % i, (x, MEDIO_Y - 2.5, 330.0), (200.0, 5.0, 140.0), colores[i], colision=False)
    info("Objetos: 2 mesas, 6 cajas, 2 esferas, escalera de 3 peldaños, 4 carteles.")


# ----------------------------------------------------------------------------
# Iluminación
# ----------------------------------------------------------------------------
def configurar_luz_local(actor, lumenes, color_hex, radio, sombras, ancho=None, alto=None):
    comp = actor.get_component_by_class(unreal.LocalLightComponent)
    if comp is None:
        raise RuntimeError("el actor no tiene LocalLightComponent")
    try:
        comp.set_mobility(unreal.ComponentMobility.MOVABLE)
    except Exception as exc:  # noqa: BLE001
        aviso("mobility de luz: %r" % (exc,))
    comp.set_editor_property("intensity_units", unreal.LightUnits.LUMENS)
    comp.set_editor_property("intensity", float(lumenes))
    comp.set_editor_property("light_color", hex_a_color8(color_hex))
    comp.set_editor_property("attenuation_radius", float(radio))
    comp.set_editor_property("cast_shadows", bool(sombras))
    if ancho is not None:
        comp.set_editor_property("source_width", float(ancho))
        comp.set_editor_property("source_height", float(alto))
    _contador["luces"] += 1


def construir_luces(m, centros_hornacinas):
    # Techo: 6 Rect Lights (3 x 2) apuntando hacia abajo + panel emisivo visible
    n = 0
    for x in (-1200.0, 0.0, 1200.0):
        for y in (-700.0, 700.0):
            try:
                caja("PanelTecho_%d" % n, (x, y, ALTO - 3.0), (300, 200, 6), m["panel_luz"], colision=False)
            except Exception as exc:  # noqa: BLE001
                aviso("Panel de techo %d: %r" % (n, exc))
            try:
                a = poner(unreal.RectLight, (x, y, ALTO - 12.0), "RectLight_%d" % n, pitch=-90.0)
                configurar_luz_local(a, LUZ_TECHO_LUMENES, PALETA["sol_dia"], 1800.0, True, 300.0, 200.0)
            except Exception as exc:  # noqa: BLE001
                error("RectLight_%d: %r" % (n, exc))
            n += 1
    info("6 Rect Lights de techo (%d lm cada una, luz %s)." % (LUZ_TECHO_LUMENES, PALETA["sol_dia"]))

    # Puntuales de relleno junto a las columnas (sin sombra, baratas)
    k = 0
    for sx in (-1, 1):
        for sy in (-1, 1):
            try:
                a = poner(unreal.PointLight, (sx * 1000.0, sy * 600.0 + (-sy * 120.0), 380.0), "Puntual_%d" % k)
                configurar_luz_local(a, LUZ_PUNTUAL_LUMENES, PALETA["sol_dia"], 900.0, False)
            except Exception as exc:  # noqa: BLE001
                error("Puntual_%d: %r" % (k, exc))
            k += 1
    # Puntuales cálidas dentro de las hornacinas
    for i, (cx, cy) in enumerate(centros_hornacinas):
        try:
            a = poner(unreal.PointLight, (cx, cy, 330.0), "PuntualHornacina_%d" % i)
            configurar_luz_local(a, LUZ_HORNACINA_LUMENES, PALETA["lampara"], 1000.0, False)
        except Exception as exc:  # noqa: BLE001
            error("PuntualHornacina_%d: %r" % (i, exc))

    # SkyLight (relleno ambiental; en un interior cerrado casi todo lo hace Lumen)
    try:
        sky = poner(unreal.SkyLight, (0.0, 0.0, 300.0), "SkyLight")
        comp = sky.get_component_by_class(unreal.SkyLightComponent)
        try:
            comp.set_mobility(unreal.ComponentMobility.MOVABLE)
        except Exception as exc:  # noqa: BLE001
            aviso("mobility SkyLight: %r" % (exc,))
        comp.set_editor_property("intensity", 1.0)
        try:
            comp.set_editor_property("real_time_capture", False)  # KO-18: evita el aviso rojo "sky light with real-time capture" en una sala cerrada
        except Exception as exc:  # noqa: BLE001
            aviso("real_time_capture no disponible: %r" % (exc,))
    except Exception as exc:  # noqa: BLE001
        error("SkyLight: %r" % (exc,))


def _ajustar_pp(ajustes, nombre, valor):
    """Activa override_<nombre> y fija <nombre> dentro de un PostProcessSettings."""
    try:
        ajustes.set_editor_property("override_" + nombre, True)
        ajustes.set_editor_property(nombre, valor)
        return True
    except Exception as exc:  # noqa: BLE001
        aviso("PostProcess «%s» no se pudo fijar: %r" % (nombre, exc))
        return False


def construir_postproceso():
    ppv = poner(unreal.PostProcessVolume, (0.0, 0.0, 300.0), "PostProcess_Sala")
    ppv.set_editor_property("unbound", True)
    try:
        ppv.set_editor_property("enabled", True)
    except Exception:  # noqa: BLE001
        pass
    ajustes = ppv.get_editor_property("settings")
    _ajustar_pp(ajustes, "auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
    _ajustar_pp(ajustes, "auto_exposure_bias", float(EXPOSICION_BIAS))
    _ajustar_pp(ajustes, "auto_exposure_speed_up", 4.0)
    _ajustar_pp(ajustes, "auto_exposure_speed_down", 2.0)
    ppv.set_editor_property("settings", ajustes)
    info("PostProcessVolume global: exposición automática (histograma), bias %+.1f EV." % EXPOSICION_BIAS)


# ----------------------------------------------------------------------------
# Jugador y GameMode
# ----------------------------------------------------------------------------
def poner_player_start():
    poner(unreal.PlayerStart, (0.0, 0.0, 100.0), "PlayerStart_Centro", yaw=90.0)
    info("PlayerStart en el centro (0, 0, 100), mirando al norte (+Y).")


def buscar_gamemode():
    candidatos = [
        "/Game/ThirdPerson/Blueprints/BP_ThirdPersonGameMode",   # plantilla UE 5.1+
        "/Game/ThirdPersonBP/Blueprints/ThirdPersonGameMode",    # plantilla UE 5.0
    ]
    for ruta in candidatos:
        try:
            if ASSETS.does_asset_exist(ruta):
                cls = ASSETS.load_blueprint_class(ruta)
                if cls:
                    return ruta, cls
        except Exception as exc:  # noqa: BLE001
            aviso("Probando %s: %r" % (ruta, exc))
    # Búsqueda por nombre en todo /Game
    try:
        registro = unreal.AssetRegistryHelpers.get_asset_registry()
        for dato in registro.get_assets_by_path("/Game", recursive=True):
            nombre = str(dato.asset_name)
            if "ThirdPersonGameMode" in nombre:
                ruta = str(dato.package_name)
                cls = ASSETS.load_blueprint_class(ruta)
                if cls:
                    return ruta, cls
    except Exception as exc:  # noqa: BLE001
        aviso("Búsqueda en el Asset Registry falló: %r" % (exc,))
    return None, None


def fijar_gamemode():
    ruta, cls = buscar_gamemode()
    if cls is None:
        aviso("No se encontró BP_ThirdPersonGameMode. El nivel usará el GameMode por defecto "
              "del proyecto (en la plantilla Third Person ya es ese). Comprueba World Settings.")
        return
    mundo = mundo_editor()
    ajustes = mundo.get_world_settings()
    ajustes.set_editor_property("default_game_mode", cls)
    info("GameMode del nivel = %s" % ruta)


def fijar_mapa_por_defecto():
    """Intento opcional. Si no persiste, el README explica cómo hacerlo a mano."""
    gms = unreal.get_default_object(unreal.GameMapsSettings)
    ruta = "%s.%s" % (NIVEL, NIVEL.split("/")[-1])
    sop = unreal.SoftObjectPath(ruta)
    gms.set_editor_property("editor_startup_map", sop)
    gms.set_editor_property("game_default_map", sop)
    guardado = False
    for nombre in ("save_config", "try_update_default_config_file"):
        fn = getattr(gms, nombre, None)
        if fn:
            try:
                fn()
                guardado = True
                break
            except Exception as exc:  # noqa: BLE001
                aviso("%s: %r" % (nombre, exc))
    if guardado:
        info("Mapa por defecto fijado en %s (verifica en Project Settings > Maps & Modes)." % ruta)
    else:
        aviso("Mapa por defecto cambiado solo en memoria; fíjalo a mano en "
              "Project Settings > Maps & Modes (ver README).")


def guardar():
    ok = NIVELES.save_current_level()
    if not ok:
        aviso("save_current_level devolvió False; se intenta guardar todo lo modificado.")
        try:
            unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        except Exception as exc:  # noqa: BLE001
            error("No se pudo guardar el nivel: %r" % (exc,))
            return
    info("Nivel guardado: %s" % NIVEL)


# ----------------------------------------------------------------------------
# Principal
# ----------------------------------------------------------------------------
def principal():
    try:
        version = unreal.SystemLibrary.get_engine_version()
    except Exception:  # noqa: BLE001
        version = "?"
    info("Proyecto «%s» — generando %s (UE %s)" % (PROYECTO, NIVEL, version))
    if ACTORES is None or NIVELES is None or ASSETS is None:
        error("Faltan subsistemas del editor (EditorActorSubsystem/LevelEditorSubsystem/"
              "EditorAssetSubsystem). ¿Está activo el Python Editor Script Plugin?")
        return

    if paso("Nivel", preparar_nivel) is None:
        error("Sin nivel no se puede continuar.")
        return
    m = paso("Materiales", crear_materiales) or {}
    # Si falló la creación de materiales, usamos None (material por defecto) sin romper.
    claves = ("suelo", "tira", "pared", "pared_azul", "techo", "panel_luz", "kraft", "kraft_oscuro",
              "metal", "naranja", "azul", "rojo", "amarillo", "rosa", "verde", "farol")
    for c in claves:
        m.setdefault(c, None)

    paso("Suelo y techo", construir_suelo_y_techo, m)
    paso("Paredes", construir_paredes, m)
    centros = paso("Hornacinas", construir_hornacinas, m) or []
    paso("Columnas", construir_columnas, m)
    paso("Objetos", construir_objetos, m)
    paso("Luces", construir_luces, m, centros)
    paso("PostProcess", construir_postproceso)
    paso("PlayerStart", poner_player_start)
    paso("GameMode", fijar_gamemode)
    paso("Mapa por defecto (opcional)", fijar_mapa_por_defecto)
    paso("Guardar", guardar)

    info("Resumen: %d piezas de geometría, %d luces locales, %d avisos, %d errores." % (
        _contador["bloques"], _contador["luces"], len(_avisos), len(_errores)))
    if _errores:
        unreal.log_error("[%s] TERMINÓ CON ERRORES (ver arriba). Copia el Output Log a Kaguya." % PREFIJO_LOG)
    else:
        info("LISTO. Abre %s, pulsa Play y comprueba WASD/flechas, cámara y fps." % NIVEL)


principal()

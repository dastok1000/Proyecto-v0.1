# -*- coding: utf-8 -*-
"""
salas20_runtime.py  -  RESPALDO en Python de la lógica de juego de «Salas20».

DICHO CLARO: esto NO es un Blueprint. Es Python de editor que se engancha al tick del editor
(unreal.register_slate_post_tick_callback) y actúa cuando detecta una partida Play-In-Editor (PIE)
del nivel L_Salas20. Modos:
  * PIE (pulsar Play en el editor con este script cargado) ......... FUNCIONA (previsto).
  * «UnrealEditor.exe Proyecto L_Salas20 -game» ..................... NO VERIFICADO: depende de que el
    plugin de Python esté cargado en ese modo y de que el callback de tick del editor exista.
  * Juego empaquetado / Standalone sin editor ....................... NO FUNCIONA (no hay Python de editor).
La solución principal para jugar sin el editor es el Blueprint BP_GestorSalas (pseudocódigo de Itachi
en partes/itachi/BLUEPRINT_PSEUDO.md). Este script sirve de respaldo y de referencia ejecutable.
Si en el nivel hay un actor con la etiqueta «GestorSalas» (el BP), este script no hace nada.

En CADA inicio de partida:
  1. Semilla nueva (SystemRandom) y algoritmo de Itachi (FRandomStream emulado + Fisher-Yates):
     5 salas distintas de 20; en cada una, 3 de los 5 puntos PP; uno lleva a Elegidas[(pos+1)%5]
     y los otros 2 a la misma sala.
  2. Muestra los portales activos (visuales ocultos «PortalVisual»), teletransporta al personaje
     al centro de la primera sala, pinta el HUD y escribe el log en el formato de Kisame.

Formato de log (validado por comprobar_log.py de Kisame, con el parche MODO de verificacion/herramientas),
una línea por mensaje; antes de cada INICIO sale «SALAS20 MODO=PY»:
    SALAS20 INICIO
    SALAS20 ELEGIDAS=a,b,c,d,e
    SALAS20 PORTAL sala=i pp=k destino=j        (3 por cada sala elegida)
    SALAS20 FIN
Eventos extra (NO empiezan por SALAS20, para no confundir al comprobador):
    S20EVT semilla=N modo=...        S20EVT teleport desde=i pp=k hacia=j tipo=OTRA|MISMA
    S20EVT rescate sala=i            S20EVT autoprueba ...
"""

import builtins
import math
import os
import random
import struct

try:
    import unreal
except ImportError:  # pruebas fuera de Unreal
    unreal = None

# ----------------------------------------------------------------------------
# Datos y parámetros
# ----------------------------------------------------------------------------
# Paleta de Tobi (partes/tobi/paleta.json), por indice_sala 0..19 (el HUD y el log usan 0..19;
# la lámina de muestra numera 1..20). Debe coincidir con crear_salas20.py.
SALAS = [   # (nombre, hex sRGB, lineal)
    ('verde salvia', '#80af88', (0.2159, 0.4287, 0.2462)),
    ('turquesa oscuro', '#238c8e', (0.0168, 0.2623, 0.2705)),
    ('ocre oliva', '#927b02', (0.2874, 0.1981, 0.0006)),
    ('rosa pálido', '#ffc0e3', (1.0000, 0.5271, 0.7682)),
    ('verde intenso', '#00c12b', (0.0000, 0.5333, 0.0242)),
    ('vainilla', '#f8e797', (0.9387, 0.7991, 0.3095)),
    ('verde botella', '#19553a', (0.0097, 0.0908, 0.0423)),
    ('ciruela', '#800b64', (0.2159, 0.0033, 0.1274)),
    ('azul acero', '#256696', (0.0185, 0.1329, 0.3050)),
    ('azul cobalto', '#0234ac', (0.0006, 0.0343, 0.4125)),
    ('terracota', '#c1675c', (0.5333, 0.1356, 0.1070)),
    ('rosa chicle', '#ff6ab7', (1.0000, 0.1441, 0.4735)),
    ('granate', '#7c0c00', (0.2016, 0.0037, 0.0000)),
    ('violeta', '#a100ed', (0.3564, 0.0000, 0.8469)),
    ('lavanda', '#7d7ff1', (0.2051, 0.2122, 0.8796)),
    ('frambuesa', '#b43057', (0.4564, 0.0296, 0.0953)),
    ('celeste', '#77b4f4', (0.1845, 0.4564, 0.9047)),
    ('verde menta', '#c7f3cb', (0.5711, 0.8963, 0.5972)),
    ('canela', '#8a561d', (0.2542, 0.0931, 0.0123)),
    ('verde lima', '#88ff00', (0.2462, 1.0000, 0.0000)),
]

N_SALAS = len(SALAS)      # 20
N_ELEGIDAS = 5
N_SLOTS = 5               # PP_i_k, k = 0..4
N_PORTALES = 3

ACTIVO = True                 # False = este script no hace nada (p. ej. si se usa el Blueprint)
SEMILLA_FIJA = None           # entero (1..2^31-1) para repetir una partida; None = nueva cada vez
MOSTRAR_DESTINOS = True       # modo debug: texto sobre cada portal y línea PORTALES en el HUD
MODO_DEBUG = True             # portal «bueno» en naranja y el resto cian
RADIO_ACTIVACION = 90.0       # cm (XY) para entrar en un portal
SALIR_DEL_PORTAL = 30.0       # cm extra: tras teletransportar no se rearma hasta estar a RADIO+esto de todo portal
ESPERA_TRAS_TELEPORT = 1.0    # s de cooldown tras cada teletransporte
ALTURA_APARICION = 100.0      # cm sobre el suelo al aparecer (cápsula de ~88 cm de semialtura)
LOG_A_FICHERO = True          # además del Output Log: Saved/Salas20/partidas.log

NOMBRE_NIVEL = "L_Salas20"
TAG_PORTAL = "PuntoPortal"        # contrato: PP_i_k lleva PuntoPortal + Sala_i + K_k (los pone generar_salas20.py)
TAG_VISUAL = "PortalVisual"       # visual de respaldo (oculto en juego salvo si está activo)
TAG_GESTOR_BP = "GestorSalas"     # si existe, manda el Blueprint
PREFIJO_ENTRADA = "Entrada_"
PREFIJO_SALA = "Sala_"
PREFIJO_K = "K_"
PREFIJO_VSALA = "VSala_"           # tags de los visuales (distintos de Sala_i para no ensuciar el contrato)
PREFIJO_VK = "VK_"
MATERIAL_PORTAL_BUENO = "/Game/Salas20/Materiales/MI_PortalBueno"


# ----------------------------------------------------------------------------
# Algoritmo (Itachi): lógica pura, sin Unreal
# ----------------------------------------------------------------------------
def _f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


class FlujoUE(object):
    """Emulación de FRandomStream (LCG 32 bits), igual que partes/itachi/salas20_algoritmo.py."""

    def __init__(self, semilla):
        self.semilla = semilla & 0xFFFFFFFF

    def _mutar(self):
        self.semilla = (self.semilla * 196314165 + 907633515) & 0xFFFFFFFF

    def fraccion(self):
        self._mutar()
        bits = 0x3F800000 | (self.semilla >> 9)
        return struct.unpack("<f", struct.pack("<I", bits))[0] - 1.0

    def entero_en_rango(self, minimo, maximo):
        rango = maximo - minimo + 1
        if rango <= 0:
            return minimo
        # Igual que Itachi y FRandomStream::RandHelper: producto float*float en float32, sin clamp.
        return minimo + int(_f32(self.fraccion() * float(rango)))


def fisher_yates(lista, flujo):
    for i in range(len(lista) - 1, 0, -1):
        j = flujo.entero_en_rango(0, i)
        lista[i], lista[j] = lista[j], lista[i]
    return lista


def semilla_nueva():
    return random.SystemRandom().randint(1, 2 ** 31 - 1)


def generar_partida(semilla=None):
    """
    {'semilla', 'orden': [5 salas], 'portales': {sala: {k: destino}}, 'bueno': {sala: k}}.
    Mismo orden de consumo del flujo que Itachi: 19 llamadas para las salas y, por sala,
    4 (barajar k) + 1 (cuál de los 3 es el bueno).
    """
    if semilla is None:
        semilla = SEMILLA_FIJA if SEMILLA_FIJA is not None else semilla_nueva()
    flujo = FlujoUE(semilla)
    salas = fisher_yates(list(range(N_SALAS)), flujo)
    orden = salas[:N_ELEGIDAS]
    portales, bueno = {}, {}
    for pos, sala in enumerate(orden):
        ks = fisher_yates(list(range(N_SLOTS)), flujo)[:N_PORTALES]
        idx_bueno = flujo.entero_en_rango(0, N_PORTALES - 1)
        siguiente = orden[(pos + 1) % N_ELEGIDAS]
        portales[sala] = {k: (siguiente if n == idx_bueno else sala) for n, k in enumerate(ks)}
        bueno[sala] = ks[idx_bueno]
    return {"semilla": semilla, "orden": orden, "portales": portales, "bueno": bueno}


def validar_partida(p):
    """Lista de incumplimientos de las reglas del encargo (vacía = correcta)."""
    err = []
    orden, portales = p["orden"], p["portales"]
    if len(orden) != N_ELEGIDAS or len(set(orden)) != N_ELEGIDAS:
        err.append("no hay %d salas distintas" % N_ELEGIDAS)
    if any(not (0 <= s < N_SALAS) for s in orden):
        err.append("sala fuera de 0..%d" % (N_SALAS - 1))
    if set(portales) != set(orden):
        err.append("salas con portales != salas elegidas")
    for pos, sala in enumerate(orden):
        pt = portales.get(sala, {})
        if len(pt) != N_PORTALES:
            err.append("sala %d: %d portales activos (deben ser %d)" % (sala, len(pt), N_PORTALES))
        if any(not (0 <= k < N_SLOTS) for k in pt):
            err.append("sala %d: k fuera de rango" % sala)
        otros = [d for d in pt.values() if d != sala]
        if len(otros) != 1 or len(pt) - len(otros) != N_PORTALES - 1:
            err.append("sala %d: regla 1+2 incumplida" % sala)
        for d in otros:
            if d not in orden:
                err.append("sala %d: destino %d fuera de las 5 elegidas" % (sala, d))
            if d != orden[(pos + 1) % N_ELEGIDAS]:
                err.append("sala %d: el destino no es Elegidas[(pos+1)%%5]" % sala)
    return err


def lineas_log(p):
    """Líneas del formato obligatorio (sin el prefijo del log del motor)."""
    out = ["SALAS20 INICIO", "SALAS20 ELEGIDAS=" + ",".join(str(s) for s in p["orden"])]
    for s in p["orden"]:
        for k in p["portales"][s]:           # orden de k tal como salió del barajado
            out.append("SALAS20 PORTAL sala=%d pp=%d destino=%d" % (s, k, p["portales"][s][k]))
    out.append("SALAS20 FIN")
    return out


def texto_orden(p, actual=None):
    partes = []
    for s in p["orden"]:
        t = "%02d %s" % (s, SALAS[s][0])
        partes.append("[%s]" % t if s == actual else t)
    return " > ".join(partes)


def texto_portales(p, sala):
    out = []
    for k in sorted(p["portales"][sala]):
        d = p["portales"][sala][k]
        out.append("P%d: %s" % (k + 1, "misma sala" if d == sala else "SALA %02d %s" % (d, SALAS[d][0])))
    return "  |  ".join(out)


# ----------------------------------------------------------------------------
# Log
# ----------------------------------------------------------------------------
_ruta_log = None


def _a_fichero(linea):
    """Copia la línea en <Proyecto>/Saved/Salas20/partidas.log (sin prefijos del motor)."""
    global _ruta_log
    if not (LOG_A_FICHERO and unreal):
        return
    try:
        if _ruta_log is None:
            carpeta = os.path.join(unreal.Paths.project_saved_dir(), "Salas20")
            os.makedirs(carpeta, exist_ok=True)
            _ruta_log = os.path.join(carpeta, "partidas.log")
        with open(_ruta_log, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    except Exception:  # noqa: BLE001
        pass


def _emitir(linea):
    if unreal:
        unreal.log(linea)
    else:
        print(linea)
    _a_fichero(linea)


def _log(msg):
    """Mensaje informativo (no entra en el formato parseable)."""
    if unreal:
        unreal.log("[Salas20] " + msg)
    else:
        print("[Salas20] " + msg)


def _evento(msg):
    _emitir("S20EVT " + msg)


def _log_error(msg):
    linea = "SALAS20 ERROR " + msg       # el comprobador de Kisame lo marcará como fallo
    if unreal:
        unreal.log_error(linea)
    else:
        print(linea)
    _a_fichero(linea)


# ----------------------------------------------------------------------------
# Utilidades de Unreal
# ----------------------------------------------------------------------------
def _leer_indice(actor, prefijo):
    """Número de un tag tipo 'Sala_7' -> 7 (o None)."""
    try:
        for t in actor.tags:
            s = str(t)
            if s.startswith(prefijo):
                return int(s[len(prefijo):])
    except Exception:  # noqa: BLE001
        pass
    return None


def _color_hud(lin):
    """Color del texto de la sala a partir del lineal de la paleta; los muy oscuros se aclaran para leerse."""
    r, g, b = lin
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if lum < 0.04:
        r, g, b = (0.4 + 0.6 * r, 0.4 + 0.6 * g, 0.4 + 0.6 * b)
    return unreal.LinearColor(r, g, b, 1.0)


BLANCO = None
AMARILLO = None


def _mismo(a, b):
    try:
        return a == b
    except Exception:  # noqa: BLE001
        return a is b


def _pawn_valido(mundo):
    """Pawn del jugador 0 o None (sin excepción si no existe o ya no es válido)."""
    try:
        pawn = unreal.GameplayStatics.get_player_pawn(mundo, 0)
    except Exception:  # noqa: BLE001
        return None
    if pawn is None:
        return None
    try:
        if not unreal.SystemLibrary.is_valid(pawn):
            return None
    except Exception:  # noqa: BLE001
        pass
    return pawn


def _tiempo_juego(mundo):
    try:
        return float(unreal.GameplayStatics.get_time_seconds(mundo))
    except Exception:  # noqa: BLE001
        return None


class Controlador(object):
    """Estado de la partida en curso. Se crea una vez; reset() al acabar cada Play."""

    def __init__(self):
        self.fallos = 0
        self.errores_logueados = 0
        self.numero_partida = 0
        self.auto = None
        self.espera_pie = 0.0
        self.mat_bueno = None
        self.reset()

    def reset(self):
        self.iniciado = False
        self.esperando_ticks = 0
        self.partida = None
        self.actual = None
        self.cooldown = 0.0
        self.armado = True
        self.t_hud = 0.0
        self.entradas = {}      # sala -> (x, y)
        self.puntos = {}        # (sala, k) -> (x, y, z)   marcadores PP_i_k del contrato
        self.visuales = {}      # (sala, k) -> [actores]    visual de respaldo (anillo + marco)
        self.auto_t = 0.0
        self.auto_pasos = []
        # identidad de la partida en curso (para detectar un PIE nuevo sin tick «sin mundo» intermedio)
        self.mundo_ref = None
        self.pawn_ref = None
        self.t_juego = -1.0
        self.verificar_t = 0.0      # s tras el inicio en los que se comprueba que el pawn está en la sala

    def tick(self, delta):
        try:
            self._tick(delta)
            self.fallos = 0
        except Exception as exc:  # noqa: BLE001
            self.fallos += 1
            if self.errores_logueados < 5:
                self.errores_logueados += 1
                _log_error("excepción en el tick: %r" % (exc,))
            if self.fallos >= 120:
                _log_error("demasiados fallos seguidos: se desactiva el controlador.")
                desinstalar()

    def _mundo_juego(self):
        sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        return sub.get_game_world() if sub else None

    def _tick(self, delta):
        if not ACTIVO:
            return
        mundo = self._mundo_juego()
        if mundo is None:
            if self.iniciado:
                _evento("partida terminada")
            self.reset()
            self._auto_fuera_de_pie(delta)
            return
        if NOMBRE_NIVEL not in mundo.get_name():
            return                      # otro nivel (p. ej. L_Sala): no tocar nada
        pawn = _pawn_valido(mundo)
        t = _tiempo_juego(mundo)
        if self.iniciado:
            motivo = None
            if self.mundo_ref is not None and not _mismo(mundo, self.mundo_ref):
                motivo = "mundo nuevo"
            elif t is not None and self.t_juego >= 0.0 and t + 0.05 < self.t_juego:
                motivo = "reloj de juego reiniciado"
            elif pawn is not None and self.pawn_ref is not None and not _mismo(pawn, self.pawn_ref):
                motivo = "pawn nuevo"
            if motivo:
                _evento("partida terminada motivo=%s" % motivo.replace(" ", "_"))
                self.reset()
        if t is not None:
            self.t_juego = t
        if pawn is None:
            return                      # sin pawn (aún no existe o ha desaparecido): solo esperar
        if not self.iniciado:
            self._intentar_iniciar(mundo, pawn)
            return
        self._actualizar(mundo, delta, pawn)

    # --- inicio -----------------------------------------------------------------
    def _intentar_iniciar(self, mundo, pawn):
        self.esperando_ticks += 1
        GS = unreal.GameplayStatics
        if self.esperando_ticks == 1 and GS.get_all_actors_with_tag(mundo, unreal.Name(TAG_GESTOR_BP)):
            _log("Hay un BP_GestorSalas en el nivel: este script de respaldo no actúa.")
            self.esperando_ticks = -10 ** 9
            return
        if self.esperando_ticks < 0:
            return
        self.entradas, self.puntos, self.visuales = {}, {}, {}
        for i in range(N_SALAS):
            for a in GS.get_all_actors_with_tag(mundo, unreal.Name(PREFIJO_ENTRADA + str(i))):
                loc = a.get_actor_location()
                self.entradas[i] = (loc.x, loc.y)
                break
        for a in GS.get_all_actors_with_tag(mundo, unreal.Name(TAG_PORTAL)):
            sala, k = _leer_indice(a, PREFIJO_SALA), _leer_indice(a, PREFIJO_K)
            if sala is not None and k is not None:
                loc = a.get_actor_location()
                self.puntos[(sala, k)] = (loc.x, loc.y, loc.z)
        for a in GS.get_all_actors_with_tag(mundo, unreal.Name(TAG_VISUAL)):
            sala, k = _leer_indice(a, PREFIJO_VSALA), _leer_indice(a, PREFIJO_VK)
            if sala is not None and k is not None:
                self.visuales.setdefault((sala, k), []).append(a)
        if not self.visuales and self.esperando_ticks == 2:
            _log("AVISO: no hay visuales PortalVisual; los portales no se verán (¿se ejecutó crear_salas20.py completo?).")
        if len(self.entradas) != N_SALAS or len(self.puntos) != N_SALAS * N_SLOTS:
            if self.esperando_ticks in (60, 600):
                _log_error("faltan marcadores: %d/%d entradas, %d/%d PP. ¿Se ejecutó crear_salas20.py y se guardó L_Salas20?" % (
                    len(self.entradas), N_SALAS, len(self.puntos), N_SALAS * N_SLOTS))
            return

        # ---- EL ALGORITMO: en CADA inicio ----
        p = self.partida = generar_partida()
        fallos = validar_partida(p)
        if fallos:
            _log_error("la partida generada incumple las reglas: %s" % fallos)
        self.numero_partida += 1
        _evento("semilla=%d partida=%d" % (p["semilla"], self.numero_partida))
        _emitir("SALAS20 MODO=PY")
        for linea in lineas_log(p):
            _emitir(linea)
        # Evidencia para el conductor: el HUD debe coincidir con la baldosa bajo el pawn (1ª sala).
        s0 = p["orden"][0]
        nom0, hex0, _lin0 = SALAS[s0]
        _emitir("S20EVT hud baldosa=%s %s sala=%d (sala 1 de %d)" % (nom0, hex0.upper(), s0, N_ELEGIDAS))
        for s in p["orden"]:
            _log("Sala %02d %-15s -> %s" % (s, SALAS[s][0], texto_portales(p, s)))

        # Visuales: solo los 15 activos; el bueno en naranja (debug)
        if MODO_DEBUG and self.mat_bueno is None:
            try:
                self.mat_bueno = unreal.load_asset(MATERIAL_PORTAL_BUENO)
            except Exception as exc:  # noqa: BLE001
                _log("Sin material de portal bueno (%r): todos los portales se verán iguales." % (exc,))
        activos = set((s, k) for s in p["orden"] for k in p["portales"][s])
        for clave, partes in self.visuales.items():
            for actor in partes:
                actor.set_actor_hidden_in_game(clave not in activos)
        if MODO_DEBUG and self.mat_bueno is not None:
            for s in p["orden"]:
                for actor in self.visuales.get((s, p["bueno"][s]), []):
                    try:
                        actor.get_component_by_class(unreal.StaticMeshComponent).set_material(0, self.mat_bueno)
                    except Exception as exc:  # noqa: BLE001
                        _log("No se pudo colorear el portal bueno: %r" % (exc,))

        self.actual = p["orden"][0]
        self._teletransportar(pawn, mundo, self.actual)
        self.mundo_ref, self.pawn_ref = mundo, pawn
        self.verificar_t = 1.5
        self.iniciado = True
        self.cooldown = ESPERA_TRAS_TELEPORT
        self.armado = False
        if self.auto:
            self._preparar_auto()

    # --- teletransporte ------------------------------------------------------------
    def _teletransportar(self, pawn, mundo, sala):
        x, y = self.entradas[sala]
        pawn.set_actor_location(unreal.Vector(x, y, ALTURA_APARICION), False, True)
        try:
            pawn.get_editor_property("character_movement").stop_movement_immediately()
        except Exception:  # noqa: BLE001
            pass
        try:
            pc = unreal.GameplayStatics.get_player_controller(mundo, 0)
            pc.set_control_rotation(unreal.Rotator(roll=0.0, pitch=0.0, yaw=90.0))
        except Exception:  # noqa: BLE001
            pass

    # --- bucle de juego --------------------------------------------------------------
    def _actualizar(self, mundo, delta, pawn):
        p = self.partida
        self.cooldown = max(0.0, self.cooldown - delta)
        loc = pawn.get_actor_location()
        if self.verificar_t > 0.0:                           # justo tras el inicio: ¿el pawn está en su sala?
            self.verificar_t -= delta
            ex, ey = self.entradas[self.actual]
            if abs(loc.x - ex) > 450.0 or abs(loc.y - ey) > 450.0:
                _evento("recolocado sala=%d" % self.actual)
                self._teletransportar(pawn, mundo, self.actual)
                self.cooldown, self.armado = ESPERA_TRAS_TELEPORT, False
                return

        if loc.z < -500.0:                                   # cayó al vacío: rescate
            _evento("rescate sala=%d" % self.actual)
            self._teletransportar(pawn, mundo, self.actual)
            self.cooldown, self.armado = ESPERA_TRAS_TELEPORT, False
            return

        # Distancias a los portales activos de la sala actual
        mas_cerca = 1e9
        disparado = None
        for k, destino in p["portales"][self.actual].items():
            px, py, pz = self.puntos[(self.actual, k)]
            d = math.hypot(loc.x - px, loc.y - py)
            mas_cerca = min(mas_cerca, d)
            if d <= RADIO_ACTIVACION and abs(loc.z - pz) < 250.0:
                disparado = (k, destino)
        if not self.armado and mas_cerca > RADIO_ACTIVACION + SALIR_DEL_PORTAL:
            self.armado = True                               # ya salió del radio de los portales

        if disparado and self.armado and self.cooldown <= 0.0:
            k, destino = disparado
            anterior = self.actual
            self.actual = destino
            self._teletransportar(pawn, mundo, destino)
            self.cooldown, self.armado = ESPERA_TRAS_TELEPORT, False
            _evento("teleport desde=%d pp=%d hacia=%d tipo=%s" % (
                anterior, k, destino, "MISMA" if destino == anterior else "OTRA"))

        self._hud(mundo, delta)
        if self.auto:
            self._paso_auto(mundo, pawn, delta)

    # --- HUD ---------------------------------------------------------------------------
    def _hud(self, mundo, delta):
        global BLANCO, AMARILLO
        if BLANCO is None:
            BLANCO = unreal.LinearColor(1.0, 1.0, 1.0, 1.0)
            AMARILLO = unreal.LinearColor(1.0, 0.85, 0.1, 1.0)
        p = self.partida
        if MOSTRAR_DESTINOS:
            for k, destino in p["portales"][self.actual].items():
                px, py, pz = self.puntos[(self.actual, k)]
                txt = ("P%d: misma sala" % (k + 1)) if destino == self.actual else (
                    "P%d: SALA %02d %s" % (k + 1, destino, SALAS[destino][0]))
                unreal.SystemLibrary.draw_debug_string(
                    mundo, unreal.Vector(px, py, pz + 230.0), txt, None,
                    BLANCO if destino == self.actual else AMARILLO, 0.0)
        self.t_hud -= delta
        if self.t_hud > 0.0:
            return
        self.t_hud = 0.2
        pos = p["orden"].index(self.actual) + 1
        nombre, hexc, lin = SALAS[self.actual]
        SL = unreal.SystemLibrary
        SL.print_string(mundo, "SALA ACTUAL: %d - %s (sala %d de %d)" % (
            self.actual, nombre, pos, N_ELEGIDAS), True, False, BLANCO, 0.5, unreal.Name("Salas20Sala"))
        # Texto SIEMPRE en blanco/amarillo (alto contraste); «BALDOSA: terracota #C1675C».
        SL.print_string(mundo, "BALDOSA: %s %s" % (nombre, hexc.upper()), True, False,
                        AMARILLO, 0.5, unreal.Name("Salas20Color"))
        SL.print_string(mundo, "ORDEN: " + texto_orden(p, self.actual), True, False, BLANCO, 0.5,
                        unreal.Name("Salas20Orden"))
        if MOSTRAR_DESTINOS:
            SL.print_string(mundo, "PORTALES: " + texto_portales(p, self.actual), True, False, AMARILLO, 0.5,
                            unreal.Name("Salas20Portales"))
            SL.print_string(mundo, "semilla %d" % p["semilla"], True, False, BLANCO, 0.5,
                            unreal.Name("Salas20Semilla"))

    # --- autoprueba (opcional) -------------------------------------------------------------
    def iniciar_autoprueba(self, n=5):
        """Encadena n partidas PIE: en cada una cruza solo todos los portales buenos y uno «misma sala»."""
        self.auto = {"restantes": int(n), "hechas": 0, "total": int(n)}
        _evento("autoprueba pedida n=%d" % n)

    def _auto_fuera_de_pie(self, delta):
        if not self.auto:
            return
        self.espera_pie -= delta
        if self.auto["restantes"] <= 0:
            _evento("autoprueba fin partidas=%d" % self.auto["hechas"])
            self.auto = None
            return
        if self.espera_pie <= 0.0:
            self.espera_pie = 4.0
            try:
                unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_begin_play()
            except Exception as exc:  # noqa: BLE001
                _log_error("autoprueba: no se pudo iniciar PIE: %r" % (exc,))
                self.auto = None

    def _preparar_auto(self):
        p = self.partida
        pasos = []
        sala0 = p["orden"][0]
        misma = [k for k, d in p["portales"][sala0].items() if d == sala0][0]
        pasos.append((sala0, misma))
        for s in p["orden"]:
            pasos.append((s, p["bueno"][s]))
        self.auto_pasos = pasos
        self.auto_t = 2.0

    def _paso_auto(self, mundo, pawn, delta):
        self.auto_t -= delta
        if self.auto_t > 0.0:
            return
        if not self.auto_pasos:
            self.auto["restantes"] -= 1
            self.auto["hechas"] += 1
            _evento("autoprueba partida_ok=%d" % self.auto["hechas"])
            self.auto_t = 1e9
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
            return
        sala, k = self.auto_pasos.pop(0)
        if sala != self.actual:
            _log_error("autoprueba: se esperaba estar en la sala %d y se está en la %d" % (sala, self.actual))
        px, py, pz = self.puntos[(sala, k)]
        pawn.set_actor_location(unreal.Vector(px, py, ALTURA_APARICION), False, True)
        self.auto_t = ESPERA_TRAS_TELEPORT + 0.6


# ----------------------------------------------------------------------------
# Instalación en el editor
# ----------------------------------------------------------------------------
def desinstalar():
    handle = getattr(builtins, "_salas20_handle", None)
    if handle is not None and unreal is not None:
        try:
            unreal.unregister_slate_post_tick_callback(handle)
        except Exception as exc:  # noqa: BLE001
            _log_error("no se pudo desregistrar el callback: %r" % (exc,))
    builtins._salas20_handle = None


def instalar():
    """Registra el controlador en el tick del editor (idempotente: sustituye al anterior)."""
    desinstalar()
    ctrl = Controlador()
    builtins._salas20_handle = unreal.register_slate_post_tick_callback(ctrl.tick)
    builtins._salas20_ctrl = ctrl
    _log("Controlador de respaldo instalado. Abre L_Salas20 y pulsa Play (solo vale en PIE).")


if unreal is not None and not os.environ.get("SALAS20_SOLO_IMPORTAR"):
    try:
        instalar()
    except Exception as _exc:  # noqa: BLE001
        _log_error("no se pudo instalar el controlador: %r" % (_exc,))

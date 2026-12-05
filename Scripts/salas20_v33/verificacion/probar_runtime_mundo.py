# -*- coding: utf-8 -*-
"""Pruebas (Python, sin Unreal) del respaldo salas20_runtime.py ante cambios de partida PIE:
2 Play seguidos sin tick «sin mundo» entre medias, reloj reiniciado, pawn nuevo, pawn que desaparece
y pawn que el GameMode recoloca tras el teletransporte inicial. Usa un 'unreal' falso mínimo."""
import os, sys, types, unittest, importlib

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
sys.dont_write_bytecode = True


class V:
    def __init__(self, x=0.0, y=0.0, z=0.0): self.x, self.y, self.z = x, y, z


class Actor:
    def __init__(self, tags=(), loc=(0, 0, 0)):
        self.tags = list(tags); self.loc = V(*loc); self.oculto = True; self.valido = True
    def get_actor_location(self): return self.loc
    def set_actor_location(self, v, *a): self.loc = V(v.x, v.y, v.z); return True
    def set_actor_hidden_in_game(self, h): self.oculto = h
    def get_editor_property(self, n): raise AttributeError(n)
    def get_component_by_class(self, c): return types.SimpleNamespace(set_material=lambda *a: None)


class Mundo:
    n = 0
    def __init__(self, actores):
        Mundo.n += 1; self.id = Mundo.n; self.actores = actores; self.pawn = None; self.t = 0.0
    def get_name(self): return "UEDPIE_0_L_Salas20"
    def __eq__(self, o): return isinstance(o, Mundo) and o.id == self.id
    def __ne__(self, o): return not self.__eq__(o)
    __hash__ = object.__hash__


def construir_actores():
    act = []
    for i in range(20):
        cx, cy = (i % 5) * 2000.0, (i // 5) * 2000.0
        act.append(Actor(["Entrada_%d" % i], (cx, cy, 100)))
        for k, (dx, dy) in enumerate([(-320, -320), (320, -320), (-320, 320), (320, 320), (0, 320)]):
            act.append(Actor(["PuntoPortal", "Sala_%d" % i, "K_%d" % k], (cx + dx, cy + dy, 100)))
            act.append(Actor(["PortalVisual", "VSala_%d" % i, "VK_%d" % k], (cx + dx, cy + dy, 2)))
    return act


LOG = []
HUD = []
ESTADO = types.SimpleNamespace(mundo=None)


def fake_unreal():
    u = types.ModuleType("unreal")
    u.Vector = V
    u.Rotator = lambda **k: k
    u.LinearColor = lambda *a: a
    u.Name = str
    u.StaticMeshComponent = object
    u.log = lambda m: LOG.append(m)
    u.log_error = lambda m: LOG.append(m)
    u.load_asset = lambda r: object()
    u.Paths = types.SimpleNamespace(project_saved_dir=lambda: "/nonexistent")
    u.UnrealEditorSubsystem = "UES"; u.LevelEditorSubsystem = "LES"
    u.get_editor_subsystem = lambda c: types.SimpleNamespace(get_game_world=lambda: ESTADO.mundo)

    class GS:
        @staticmethod
        def get_all_actors_with_tag(m, tag): return [a for a in m.actores if tag in a.tags]
        @staticmethod
        def get_player_pawn(m, i): return m.pawn
        @staticmethod
        def get_player_controller(m, i): return None
        @staticmethod
        def get_time_seconds(m): return m.t
    class SL:
        @staticmethod
        def is_valid(o): return getattr(o, "valido", True)
        @staticmethod
        def print_string(*a): HUD.append((str(a[1]), str(a[-1]), a[4] if len(a) > 4 else None))
        @staticmethod
        def draw_debug_string(*a): pass
    u.GameplayStatics, u.SystemLibrary = GS, SL
    u.register_slate_post_tick_callback = lambda f: 1
    u.unregister_slate_post_tick_callback = lambda h: None
    return u


sys.modules["unreal"] = fake_unreal()
os.environ["SALAS20_SOLO_IMPORTAR"] = "1"
import salas20_runtime as R      # noqa: E402
R.LOG_A_FICHERO = False


def nuevo_pie():
    m = Mundo(construir_actores())
    m.pawn = Actor(["pawn"], (0, 0, 100))      # PlayerStart en la sala 0
    ESTADO.mundo = m
    return m


def ticks(c, n, dt=1 / 60.0):
    for _ in range(n):
        if ESTADO.mundo is not None:
            ESTADO.mundo.t += dt
        c.tick(dt)


def bloques():
    return [l for l in LOG if l.startswith("SALAS20 ELEGIDAS=")]


def en_sala(pawn, sala):
    cx, cy = (sala % 5) * 2000.0, (sala // 5) * 2000.0
    return abs(pawn.loc.x - cx) < 400 and abs(pawn.loc.y - cy) < 400


class Pruebas(unittest.TestCase):
    def setUp(self):
        del LOG[:]
        self.c = R.Controlador()

    def test_dos_play_seguidos_sin_tick_sin_mundo(self):
        for n in range(1, 6):                       # 5 Play rápidos seguidos (a mano)
            m = nuevo_pie()
            ticks(self.c, 3)
            self.assertEqual(len(bloques()), n)
            self.assertTrue(en_sala(m.pawn, self.c.partida["orden"][0]), "pawn fuera de la 1ª elegida")
            self.assertEqual(self.c.actual, self.c.partida["orden"][0])
            activos = sum(1 for a in m.actores if "PortalVisual" in a.tags and not a.oculto)
            self.assertEqual(activos, 15)
        self.assertFalse([l for l in LOG if "ERROR" in l])

    def test_reloj_reiniciado_mismo_objeto_mundo(self):
        m = nuevo_pie(); ticks(self.c, 3)
        m.t = 0.0; m.pawn = Actor(["pawn"], (0, 0, 100))      # mismo wrapper, sesión nueva
        ticks(self.c, 2)
        self.assertEqual(len(bloques()), 2)
        self.assertTrue(en_sala(m.pawn, self.c.partida["orden"][0]))

    def test_pawn_nuevo_reinicia(self):
        m = nuevo_pie(); ticks(self.c, 3)
        m.pawn = Actor(["pawn"], (0, 0, 100))
        ticks(self.c, 2)
        self.assertEqual(len(bloques()), 2)
        self.assertTrue(any("motivo=pawn_nuevo" in l for l in LOG))

    def test_pawn_desaparece_solo_espera(self):
        m = nuevo_pie(); ticks(self.c, 3)
        m.pawn = None
        ticks(self.c, 30)
        m.pawn = types.SimpleNamespace(valido=False)            # pawn inválido
        ticks(self.c, 30)
        self.assertFalse([l for l in LOG if "ERROR" in l or "excepción" in l])
        self.assertEqual(len(bloques()), 1)

    def test_gamemode_recoloca_tras_inicio(self):
        m = nuevo_pie(); ticks(self.c, 2)
        m.pawn.loc = V(0, 0, 100)                                # lo devuelven al PlayerStart (sala 0)
        ticks(self.c, 2)
        self.assertTrue(en_sala(m.pawn, self.c.partida["orden"][0]))

    def test_hud_n_es_5_y_colores_de_alto_contraste(self):
        del HUD[:]
        nuevo_pie(); ticks(self.c, 20)
        sala = [t for t, k, c in HUD if k == "Salas20Sala"]
        self.assertTrue(sala and all("de 5)" in t for t in sala), sala[:1])
        self.assertTrue(sala and all("SALA ACTUAL:" in t and "(sala " in t for t in sala), sala[:1])
        self.assertEqual(R.N_ELEGIDAS, 5)
        self.assertFalse([t for t in sala if "de 20" in t])
        baldosa = [t for t, k, c in HUD if k == "Salas20Color"]
        self.assertTrue(baldosa and all(t.startswith("BALDOSA: ") and " #" in t for t in baldosa), baldosa[:1])
        # amarillo en BALDOSA
        self.assertTrue(all(c == (1.0, 0.85, 0.1, 1.0) for t, k, c in HUD if k == "Salas20Color"))
        self.assertTrue(any("S20EVT hud baldosa=" in l and " (sala 1 de 5)" in l for l in LOG), LOG)
        # todas las líneas del HUD en blanco o amarillo (nunca el color de la baldosa: ilegible si es oscuro)
        colores = set(c for t, k, c in HUD)
        self.assertEqual(colores, {(1.0, 1.0, 1.0, 1.0), (1.0, 0.85, 0.1, 1.0)})
        claves = set(k for t, k, c in HUD)
        self.assertTrue({"Salas20Sala", "Salas20Color", "Salas20Orden", "Salas20Portales"} <= claves)

    def test_stop_play_clasico(self):
        nuevo_pie(); ticks(self.c, 3)
        ESTADO.mundo = None; ticks(self.c, 2)
        m = nuevo_pie(); ticks(self.c, 3)
        self.assertEqual(len(bloques()), 2)
        self.assertTrue(en_sala(m.pawn, self.c.partida["orden"][0]))


if __name__ == "__main__":
    unittest.main(verbosity=2)

# -*- coding: utf-8 -*-
"""Stub MÍNIMO del módulo `unreal` para probar generar_salas20.py sin editor (KO-18, Deidara).

NO emula Unreal: solo registra llamadas y guarda "mapas" en memoria. Que el test pase con este stub
NO demuestra que el script funcione en el editor real.
"""
import sys
import types

LLAMADAS = []        # (operación, ruta) de load/new/save/delete sobre mapas y assets
LOG = []


class Name(str):
    pass


class Vector:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)

    def tupla(self):
        return (self.x, self.y, self.z)


class Rotator:
    def __init__(self, roll=0.0, pitch=0.0, yaw=0.0):
        self.roll, self.pitch, self.yaw = roll, pitch, yaw


class LinearColor:
    def __init__(self, r=0.0, g=0.0, b=0.0, a=1.0):
        self.r, self.g, self.b, self.a = r, g, b, a

    def tupla(self):
        return (round(self.r, 6), round(self.g, 6), round(self.b, 6))


class Color:
    pass


class _Enum:
    def __getattr__(self, n):
        return n


ComponentMobility = _Enum()
CollisionEnabled = _Enum()
LightUnits = _Enum()
MaterialProperty = _Enum()


class Componente:
    def __init__(self):
        self.malla = None
        self.material = None
        self.colision = True
        self.props = {}

    def set_static_mesh(self, m):
        self.malla = m

    def set_material(self, idx, mat):
        self.material = mat

    def set_collision_enabled(self, v):
        self.colision = False

    def set_mobility(self, v):
        pass

    def set_editor_property(self, k, v):
        self.props[k] = v


class StaticMeshComponent(Componente):
    pass


class LocalLightComponent(Componente):
    pass


class Actor:
    def __init__(self, ubicacion, rot):
        self.location = ubicacion
        self.rotation = rot
        self.scale = Vector(1, 1, 1)
        self.tags = []
        self.label = None
        self.folder = None
        self.oculto = False
        self.root_component = Componente()
        self._comps = {StaticMeshComponent: StaticMeshComponent(), LocalLightComponent: LocalLightComponent()}

    def get_component_by_class(self, c):
        return self._comps.get(c)

    def set_actor_label(self, s):
        self.label = s

    def set_folder_path(self, s):
        self.folder = s

    def set_actor_scale3d(self, v):
        self.scale = v

    def set_editor_property(self, k, v):
        if k == "tags":
            self.tags = list(v)
        else:
            raise AttributeError(k)

    def get_editor_property(self, k):
        return getattr(self, k)

    def set_actor_hidden_in_game(self, v):
        self.oculto = v


class StaticMeshActor(Actor):
    pass


class TargetPoint(Actor):
    pass


class PointLight(Actor):
    pass


class PlayerStart(Actor):
    pass


class _Asset:
    def __init__(self, nombre):
        self.nombre = nombre
        self.props = {}
        self.vectores = {}
        self.escalares = {}

    def set_editor_property(self, k, v):
        self.props[k] = v


class Material(_Asset):
    pass


class MaterialInstanceConstant(_Asset):
    pass


class MaterialFactoryNew:
    pass


class MaterialInstanceConstantFactoryNew:
    pass


class MaterialExpressionVectorParameter(_Asset):
    pass


class MaterialExpressionScalarParameter(_Asset):
    pass


class _Mundo:
    def __init__(self, ruta):
        self.ruta = ruta

    def get_path_name(self):
        return "%s.%s:PersistentLevel" % (self.ruta, self.ruta.split("/")[-1])


class Estado:
    """«Disco» y editor simulados. Se reinicia con reiniciar()."""
    def __init__(self):
        self.mapas = {}          # ruta -> lista de actores
        self.assets = {}         # ruta -> asset
        self.carpetas = set()
        self.actual = None

    def reiniciar(self, mapa_inicial=None, mapas=None):
        self.__init__()
        LLAMADAS.clear()
        LOG.clear()
        for ruta, actores in (mapas or {}).items():
            self.mapas[ruta] = actores
        self.actual = mapa_inicial


ESTADO = Estado()


class EditorActorSubsystem:
    def spawn_actor_from_class(self, clase, loc, rot):
        a = clase(loc, rot)
        ESTADO.mapas[ESTADO.actual].append(a)
        return a

    def get_all_level_actors(self):
        return list(ESTADO.mapas[ESTADO.actual])

    def destroy_actors(self, actores):
        ids = {id(a) for a in actores}
        ESTADO.mapas[ESTADO.actual][:] = [a for a in ESTADO.mapas[ESTADO.actual] if id(a) not in ids]
        return True


class LevelEditorSubsystem:
    def load_level(self, ruta):
        LLAMADAS.append(("load_level", ruta))
        if ruta not in ESTADO.mapas:
            return False
        ESTADO.actual = ruta
        return True

    def new_level(self, ruta, *a):
        LLAMADAS.append(("new_level", ruta))
        ESTADO.mapas[ruta] = []
        ESTADO.actual = ruta
        return True

    def save_current_level(self):
        LLAMADAS.append(("save_current_level", ESTADO.actual))
        return True


class UnrealEditorSubsystem:
    def get_editor_world(self):
        return _Mundo(ESTADO.actual)


class EditorAssetSubsystem:
    def does_asset_exist(self, ruta):
        return ruta in ESTADO.assets or ruta in ESTADO.mapas or ruta.startswith("/Engine/BasicShapes/")

    def does_directory_exist(self, r):
        return r in ESTADO.carpetas

    def make_directory(self, r):
        ESTADO.carpetas.add(r)
        return True

    def load_asset(self, ruta):
        if ruta.startswith("/Engine/BasicShapes/"):
            return "malla:" + ruta
        return ESTADO.assets.get(ruta)

    def save_loaded_asset(self, a):
        LLAMADAS.append(("save_asset", a.nombre))
        return True

    def delete_asset(self, ruta):
        LLAMADAS.append(("delete_asset", ruta))
        return True


class _AssetTools:
    def create_asset(self, nombre, carpeta, clase, fabrica):
        a = clase(nombre)
        ESTADO.assets["%s/%s" % (carpeta, nombre)] = a
        LLAMADAS.append(("create_asset", "%s/%s" % (carpeta, nombre)))
        return a


class AssetToolsHelpers:
    @staticmethod
    def get_asset_tools():
        return _AssetTools()


class MaterialEditingLibrary:
    @staticmethod
    def create_material_expression(mat, cls, x, y):
        return cls("expr")

    @staticmethod
    def connect_material_property(*a):
        return True

    @staticmethod
    def recompile_material(m):
        pass

    @staticmethod
    def set_material_instance_vector_parameter_value(inst, nombre, v):
        inst.vectores[nombre] = v.tupla()

    @staticmethod
    def set_material_instance_scalar_parameter_value(inst, nombre, v):
        inst.escalares[nombre] = v

    @staticmethod
    def update_material_instance(i):
        pass


class SystemLibrary:
    @staticmethod
    def get_engine_version():
        return "5.8.4-STUB"


_SUBS = {}


def get_editor_subsystem(cls):
    if cls not in _SUBS:
        _SUBS[cls] = cls()
    return _SUBS[cls]


def log(m):
    LOG.append(("log", m))


def log_warning(m):
    LOG.append(("warning", m))


def log_error(m):
    LOG.append(("error", m))


def instalar():
    """Registra este fichero como módulo `unreal`."""
    sys.modules["unreal"] = sys.modules[__name__]
    return sys.modules[__name__]

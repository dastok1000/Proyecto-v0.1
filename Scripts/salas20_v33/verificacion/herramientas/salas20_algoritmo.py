#!/usr/bin/env python3
"""KO-18 · Salas20 · implementación de referencia del algoritmo (Python puro, solo stdlib).

Elige 5 salas distintas de 0..19 y reparte 3 portales activos de 5 puntos (PP_i_k) por sala:
1 portal "bueno" a Elegidas[(pos+1)%5] y 2 que devuelven al PE de la misma sala.

Generador: FlujoUE emula FRandomStream de UE (LCG de 32 bits: seed = seed*196314165 + 907633515,
GetFraction con los 23 bits altos) para que el orden de llamadas coincida con el Blueprint
(Random Integer in Range from Stream). La equivalencia bit a bit con el motor NO está probada en UE.
"""
import argparse
import random
import struct
import sys
from collections import Counter

NUM_SALAS = 20
NUM_ELEGIDAS = 5
PP_POR_SALA = 5
PORTALES_ACTIVOS = 3


def _f32(x):
    """Redondea a float32 (como una multiplicación float*float en C++)."""
    return struct.unpack("<f", struct.pack("<f", x))[0]


class FlujoUE:
    """Emulación de FRandomStream (semilla int32)."""

    def __init__(self, semilla):
        self.semilla = semilla & 0xFFFFFFFF

    def _mutar(self):
        self.semilla = (self.semilla * 196314165 + 907633515) & 0xFFFFFFFF

    def fraccion(self):
        self._mutar()
        bits = 0x3F800000 | (self.semilla >> 9)
        return struct.unpack("<f", struct.pack("<I", bits))[0] - 1.0

    def entero_en_rango(self, minimo, maximo):
        """Random Integer in Range from Stream (ambos extremos incluidos)."""
        rango = maximo - minimo + 1
        if rango <= 0:
            return minimo
        # Igual que FRandomStream::RandHelper: TruncToInt(GetFraction() * float(A)), producto en float32 y sin clamp.
        producto = _f32(self.fraccion() * float(rango))
        return minimo + int(producto)


def fisher_yates(lista, flujo):
    """Barajado in situ: For Loop inverso i = n-1..1, j = RandomInRange(0, i), Swap(i, j)."""
    for i in range(len(lista) - 1, 0, -1):
        j = flujo.entero_en_rango(0, i)
        lista[i], lista[j] = lista[j], lista[i]
    return lista


def semilla_nueva():
    """Semilla int32 positiva nueva en cada inicio."""
    return random.SystemRandom().randint(1, 2**31 - 1)


def generar(semilla=None):
    if semilla is None:
        semilla = semilla_nueva()
    flujo = FlujoUE(semilla)
    salas = fisher_yates(list(range(NUM_SALAS)), flujo)
    elegidas = salas[:NUM_ELEGIDAS]
    por_sala = []
    for pos, sala in enumerate(elegidas):
        ks = fisher_yates(list(range(PP_POR_SALA)), flujo)[:PORTALES_ACTIVOS]
        idx_bueno = flujo.entero_en_rango(0, PORTALES_ACTIVOS - 1)
        siguiente = elegidas[(pos + 1) % NUM_ELEGIDAS]
        activos = [(k, siguiente if n == idx_bueno else sala, n == idx_bueno) for n, k in enumerate(ks)]
        por_sala.append({"pos": pos, "sala": sala, "activos": activos})
    return {"semilla": semilla, "elegidas": elegidas, "sala_inicial": elegidas[0], "por_sala": por_sala}


def comprobar(res):
    """Lanza AssertionError si se rompe algún invariante."""
    el = res["elegidas"]
    assert len(el) == NUM_ELEGIDAS and len(set(el)) == NUM_ELEGIDAS
    assert all(0 <= s < NUM_SALAS for s in el)
    assert res["sala_inicial"] == el[0]
    visitadas, actual = [], el[0]
    destino_bueno = {}
    for pos, info in enumerate(res["por_sala"]):
        assert info["sala"] == el[pos]
        act = info["activos"]
        ks = [a[0] for a in act]
        assert len(act) == PORTALES_ACTIVOS and len(set(ks)) == PORTALES_ACTIVOS
        assert all(0 <= k < PP_POR_SALA for k in ks)
        buenos = [a for a in act if a[2]]
        malos = [a for a in act if not a[2]]
        assert len(buenos) == 1 and buenos[0][1] == el[(pos + 1) % NUM_ELEGIDAS]
        assert len(malos) == 2 and all(a[1] == info["sala"] for a in malos)
        destino_bueno[info["sala"]] = buenos[0][1]
    for _ in range(NUM_ELEGIDAS):
        visitadas.append(actual)
        actual = destino_bueno[actual]
    assert actual == el[0] and sorted(visitadas) == sorted(el)


def verificar(n=10000):
    c_salas, c_k, c_bueno_n, c_inicial = Counter(), Counter(), Counter(), Counter()
    # Semillas int32 pseudoaleatorias (fijas para reproducir); en el juego la semilla es aleatoria.
    gen_semillas = random.Random(20261204)
    for _ in range(n):
        r = generar(gen_semillas.randint(1, 2**31 - 1))
        comprobar(r)
        c_salas.update(r["elegidas"])
        c_inicial[r["elegidas"][0]] += 1
        for info in r["por_sala"]:
            for n_, (k, _d, bueno) in enumerate(info["activos"]):
                c_k[k] += 1
                if bueno:
                    c_bueno_n[k] += 1
    esp_sala = n * NUM_ELEGIDAS / NUM_SALAS
    esp_k = n * NUM_ELEGIDAS * PORTALES_ACTIVOS / PP_POR_SALA
    esp_bk = n * NUM_ELEGIDAS / PP_POR_SALA
    esp_ini = n / NUM_SALAS
    def chi2(c, e):
        return sum((v - e) ** 2 / e for v in c.values())
    desv = lambda c, e: max(abs(v - e) / e for v in c.values())
    rep = {
        "n": n,
        "salas": dict(sorted(c_salas.items())), "esperado_sala": esp_sala, "desv_max_sala": desv(c_salas, esp_sala),
        "inicial_desv_max": desv(c_inicial, esp_ini),
        "k": dict(sorted(c_k.items())), "esperado_k": esp_k, "desv_max_k": desv(c_k, esp_k),
        "chi2_sala": chi2(c_salas, esp_sala), "chi2_k": chi2(c_k, esp_k),
        "k_bueno": dict(sorted(c_bueno_n.items())), "esperado_k_bueno": esp_bk, "desv_max_k_bueno": desv(c_bueno_n, esp_bk),
    }
    assert len(c_salas) == NUM_SALAS and rep["desv_max_sala"] < 0.08
    assert rep["desv_max_k"] < 0.05 and rep["desv_max_k_bueno"] < 0.08 and rep["inicial_desv_max"] < 0.15
    return rep


def lineas_log(r):
    """Formato obligatorio del anexo 23:17 de CONTRATO.md (validado por partes/kisame/comprobar_log.py)."""
    out = ["SALAS20 INICIO", "SALAS20 ELEGIDAS=" + ",".join(str(x) for x in r["elegidas"])]
    for info in r["por_sala"]:
        for k, destino, _b in info["activos"]:
            out.append(f"SALAS20 PORTAL sala={info['sala']} pp={k} destino={destino}")
    out.append("SALAS20 FIN")
    return out


def imprimir(r):
    print(f"semilla: {r['semilla']}")
    print(f"elegidas: {r['elegidas']}  (jugador empieza en PE de la sala {r['sala_inicial']})")
    for info in r["por_sala"]:
        txt = ", ".join(f"PP_{info['sala']}_{k}->{'PE_'+str(d)}{' [BUENO]' if b else ''}" for k, d, b in info["activos"])
        print(f"  pos {info['pos']} sala {info['sala']}: {txt}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Algoritmo de referencia Salas20 (KO-18)")
    ap.add_argument("--semilla", type=int, help="semilla para reproducir (por defecto, nueva)")
    ap.add_argument("--verificar", action="store_true", help="comprueba invariantes y distribución")
    ap.add_argument("--log", action="store_true", help="imprime el log SALAS20 (formato del anexo)")
    ap.add_argument("--inicios", type=int, default=1, help="nº de inicios con --log (semillas nuevas si no hay --semilla)")
    ap.add_argument("-n", type=int, default=10000, help="nº de semillas para --verificar")
    a = ap.parse_args(argv)
    if a.verificar:
        rep = verificar(a.n)
        print(f"OK: {rep['n']} semillas, todos los invariantes se cumplen")
        print(f"salas (esperado {rep['esperado_sala']:.0f} c/u): {rep['salas']}  desv. máx {rep['desv_max_sala']:.2%}")
        print(f"chi² salas = {rep['chi2_sala']:.1f} (gl=19, crítico 5% = 30.1); chi² k = {rep['chi2_k']:.1f} (gl=4, crítico 5% = 9.49)")
        print(f"sala inicial desv. máx {rep['inicial_desv_max']:.2%}")
        print(f"k activos (esperado {rep['esperado_k']:.0f}): {rep['k']}  desv. máx {rep['desv_max_k']:.2%}")
        print(f"k bueno (esperado {rep['esperado_k_bueno']:.0f}): {rep['k_bueno']}  desv. máx {rep['desv_max_k_bueno']:.2%}")
    elif a.log:
        for _ in range(a.inicios):
            print("\n".join(lineas_log(generar(a.semilla))))
    else:
        imprimir(generar(a.semilla))
    return 0


if __name__ == "__main__":
    sys.exit(main())

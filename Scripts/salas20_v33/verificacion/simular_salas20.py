#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Simulación local (Python puro, sin Unreal) de la REGLA del encargo con el algoritmo del runtime de respaldo
y de la referencia de Itachi, más el paso por el comprobador de logs de Kisame (con el parche MODO).
  python3 simular_salas20.py [--inicios 20000]
Comprueba: 5 salas distintas de 20 por inicio; 3 de 5 portales por sala; 1 portal -> Elegidas[(pos+1)%5] y
2 -> la propia sala; semilla 42 -> [8,12,0,19,9]; runtime == Itachi bit a bit para muchas semillas; las
tablas de colores del runtime == paleta.json (Tobi); log de 50 inicios -> comprobar_log --min-inicios 5.
NO prueba el motor: ni FRandomStream real, ni los Blueprints, ni el teletransporte.
"""
import argparse, json, os, subprocess, sys, tempfile, random
from collections import Counter

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.dont_write_bytecode = True
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(AQUI, "herramientas"))
import salas20_runtime as R          # noqa: E402
import salas20_algoritmo as I        # noqa: E402

fallos = []


def comprobar(cond, msg):
    print(("  OK   " if cond else "  FALLO ") + msg)
    if not cond:
        fallos.append(msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inicios", type=int, default=20000)
    n = ap.parse_args().inicios

    print("1) Tabla de colores del runtime == paleta.json de Tobi (indice_sala 0..19)")
    pal = json.load(open(os.path.join(RAIZ, "paleta.json"), encoding="utf-8"))["colores"]
    ok = len(pal) == 20 and len(R.SALAS) == 20
    for c in pal:
        i = c["indice_sala"]
        nom, hx, lin = R.SALAS[i]
        ok &= (nom == c["nombre"] and hx.lower() == c["hex"].lower()
               and all(abs(a - b) < 1e-9 for a, b in zip(lin, c["lineal"])))
    comprobar(ok, "20 colores idénticos (nombre, hex, lineal)")
    comprobar(len(set(c["hex"] for c in pal)) == 20, "20 colores distintos")

    print("2) Semilla 42")
    comprobar(R.generar_partida(42)["orden"] == [8, 12, 0, 19, 9], "runtime: orden = [8,12,0,19,9]")
    comprobar(I.generar(42)["elegidas"] == [8, 12, 0, 19, 9], "Itachi: elegidas = [8,12,0,19,9]")

    print("3) runtime == Itachi para %d semillas y reglas del encargo" % n)
    rnd = random.Random(2026)
    distintos, malas, difs, cont_sala, cont_pos0, consec = 0, 0, 0, Counter(), Counter(), 0
    previo = None
    for _ in range(n):
        s = rnd.randint(1, 2 ** 31 - 1)
        p, ref = R.generar_partida(s), I.generar(s)
        if p["orden"] != ref["elegidas"]:
            difs += 1
        for info in ref["por_sala"]:
            mio = p["portales"][info["sala"]]
            if [(k, d) for k, d, _ in info["activos"]] != list(mio.items()):
                difs += 1
        if R.validar_partida(p):
            malas += 1
        if len(set(p["orden"])) == 5 and all(0 <= x < 20 for x in p["orden"]):
            distintos += 1
        for x in p["orden"]:
            cont_sala[x] += 1
        cont_pos0[p["orden"][0]] += 1
        if previo is not None and set(previo) == set(p["orden"]):
            consec += 1
        previo = p["orden"]
    comprobar(difs == 0, "runtime y Itachi dan lo mismo (diferencias: %d)" % difs)
    comprobar(distintos == n, "5 salas distintas de 20 en los %d inicios (%d)" % (n, distintos))
    comprobar(malas == 0, "validar_partida sin incumplimientos (malas: %d)" % malas)
    comprobar(len(cont_sala) == 20, "las 20 salas aparecen alguna vez")
    esperado = n * 5 / 20.0
    comprobar(all(abs(v - esperado) < 6 * (esperado * 0.75) ** 0.5 for v in cont_sala.values()),
              "frecuencia por sala ≈ %.0f ± 6σ (min %d, max %d)" % (esperado, min(cont_sala.values()),
                                                                  max(cont_sala.values())))
    comprobar(consec < n * 0.01, "conjuntos idénticos en inicios consecutivos: %d" % consec)
    print("     sala inicial (primera de las 5): min %d max %d de %d" % (
        min(cont_pos0.values()), max(cont_pos0.values()), n))

    print("4) Log de 50 inicios -> comprobar_log.py --min-inicios 5")
    lineas = []
    for i in range(50):
        lineas.append("[2026.12.04-23:59:%02d:000][%3d]LogBlueprintUserMessages: [BP_GestorSalas_C_0] SALAS20 MODO=BP" % (i, i))
        for l in R.lineas_log(R.generar_partida(rnd.randint(1, 2 ** 31 - 1))):
            lineas.append("[2026.12.04-23:59:%02d:001][%3d]LogBlueprintUserMessages: [BP_GestorSalas_C_0] %s" % (i, i, l))
        lineas.append("[2026.12.04-23:59:%02d:900][%3d]LogTemp: S20EVT teleport destino=3" % (i, i))
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
        ruta = f.name
    r = subprocess.run([sys.executable, os.path.join(AQUI, "herramientas", "comprobar_log.py"), ruta,
                        "--min-inicios", "5"], capture_output=True, text=True)
    print("     " + r.stdout.strip().replace("\n", "\n     "))
    comprobar(r.returncode == 0 and "RESULTADO: PASS" in r.stdout, "comprobar_log: PASS (50 inicios)")
    # log con 3 inicios: debe FALLAR con --min-inicios 5
    corto = [l for l in lineas][:3 * 22]
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(corto) + "\n")
    r = subprocess.run([sys.executable, os.path.join(AQUI, "herramientas", "comprobar_log.py"), ruta,
                        "--min-inicios", "5"], capture_output=True, text=True)
    comprobar(r.returncode != 0, "con menos de 5 inicios, comprobar_log da FAIL (como debe)")
    os.unlink(ruta)

    print("\nRESULTADO:", "FAIL (%d)" % len(fallos) if fallos else "PASS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

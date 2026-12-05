#!/usr/bin/env python3
"""Comprobador de logs de UE para L_Salas20. Uso: python3 comprobar_log.py Proyecto.log [--min-inicios 1]
Formato (ver NOTAS.md), en cualquier parte de la línea (p. ej. tras 'LogBlueprintUserMessages: [BP_GestorSalas_C_0] '):
  SALAS20 INICIO
  SALAS20 ELEGIDAS=3,7,1,19,0
  SALAS20 PORTAL sala=3 pp=2 destino=7
  SALAS20 FIN
"""
import re, sys, argparse, json
from salas20_core import validar, estadistica

RX = re.compile(r"SALAS20 (MODO=(?:BP|PY)|INICIO|FIN|ELEGIDAS=([\d,\s]*)|PORTAL sala=(\d+) pp=(\d+) destino=(\d+))\s*$")

def parsear(lineas):
    inicios, err, cur = [], [], None
    modos = set()
    for n, l in enumerate(lineas, 1):
        m = RX.search(l.rstrip("\r\n"))
        if not m:
            if "SALAS20" in l: err.append(f"línea {n}: SALAS20 con formato desconocido: {l.strip()}")
            continue
        t = m.group(1)
        if t.startswith("MODO="):          # parche de integración: «SALAS20 MODO=BP|PY», informativo
            modos.add(t[5:]); continue
        if t == "INICIO":
            if cur is not None: err.append(f"línea {n}: INICIO sin FIN previo")
            cur = {"el": None, "ps": {}, "linea": n}
        elif cur is None: err.append(f"línea {n}: '{t.split('=')[0]}' fuera de INICIO/FIN")
        elif t == "FIN":
            if cur["el"] is None: err.append(f"línea {n}: inicio sin ELEGIDAS")
            else: inicios.append((cur["el"], cur["ps"], cur["linea"]))
            cur = None
        elif t.startswith("ELEGIDAS"):
            cur["el"] = [int(x) for x in m.group(2).replace(" ", "").split(",") if x]
        else:
            cur["ps"].setdefault(int(m.group(3)), []).append((int(m.group(4)), int(m.group(5))))
    if cur is not None: err.append(f"inicio de la línea {cur['linea']} sin FIN (log truncado)")
    parsear.modos = modos
    return inicios, err

def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("log"); ap.add_argument("--min-inicios", type=int, default=1)
    a = ap.parse_args(argv)
    with open(a.log, encoding="utf-8", errors="replace") as f: inicios, err = parsear(f)
    for el, ps, ln in inicios:
        for e in validar(el, ps): err.append(f"inicio de la línea {ln}: {e}")
    if len(inicios) < a.min_inicios: err.append(f"solo {len(inicios)} inicios completos (< {a.min_inicios})")
    met, fallos = estadistica([(e, p) for e, p, _ in inicios]) if inicios else ({}, [])
    if len(inicios) >= 2 and met["consec_mismo_conjunto"] == len(inicios) - 1:
        fallos.append("todos los inicios eligen el mismo conjunto: la semilla no se aleatoriza")
    err += fallos
    print(f"modo: {','.join(sorted(getattr(parsear, 'modos', set()))) or 'no indicado'}")
    print(f"inicios: {len(inicios)}", json.dumps(met, ensure_ascii=False))
    for e in err: print("[FALLO]", e)
    print("RESULTADO:", "FAIL" if err else "PASS"); return 1 if err else 0

if __name__ == "__main__": sys.exit(main())

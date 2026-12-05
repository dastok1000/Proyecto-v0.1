"""Núcleo común: generación de referencia (según CONTRATO.md) y validación de invariantes."""
import random

N_SALAS, N_ELEGIDAS, N_PP, N_ACTIVOS = 20, 5, 5, 3

def generar(rng):
    """Réplica de la lógica de BP_GestorSalas descrita en el contrato."""
    elegidas = rng.sample(range(N_SALAS), N_ELEGIDAS)
    portales = {}  # sala -> lista de (k, destino_sala)
    for pos, sala in enumerate(elegidas):
        activos = rng.sample(range(N_PP), N_ACTIVOS)
        bueno = rng.randrange(N_ACTIVOS)
        sig = elegidas[(pos + 1) % N_ELEGIDAS]
        portales[sala] = [(k, sig if j == bueno else sala) for j, k in enumerate(activos)]
    return elegidas, portales

def validar(elegidas, portales):
    """Devuelve lista de errores (vacía = válido)."""
    e = []
    if len(elegidas) != N_ELEGIDAS: e.append(f"hay {len(elegidas)} elegidas, no 5")
    if len(set(elegidas)) != len(elegidas): e.append(f"elegidas repetidas: {elegidas}")
    if any(not (0 <= s < N_SALAS) for s in elegidas): e.append(f"índice fuera de 0..19: {elegidas}")
    if set(portales) != set(elegidas): e.append(f"salas con portales {sorted(portales)} != elegidas {sorted(elegidas)}")
    for pos, sala in enumerate(elegidas):
        ps = portales.get(sala, [])
        ks = [k for k, _ in ps]
        if len(ps) != N_ACTIVOS: e.append(f"sala {sala}: {len(ps)} portales activos, no 3")
        if len(set(ks)) != len(ks): e.append(f"sala {sala}: PP repetido {ks}")
        if any(not (0 <= k < N_PP) for k in ks): e.append(f"sala {sala}: PP fuera de 0..4 {ks}")
        sig = elegidas[(pos + 1) % len(elegidas)] if elegidas else None
        n_otra = sum(1 for _, d in ps if d != sala)
        n_misma = sum(1 for _, d in ps if d == sala)
        if n_otra != 1: e.append(f"sala {sala}: {n_otra} portales a otra sala, no 1")
        if n_misma != 2: e.append(f"sala {sala}: {n_misma} portales a la misma sala, no 2")
        for _, d in ps:
            if d != sala and d != sig:
                e.append(f"sala {sala}: portal bueno va a {d}, el contrato exige Elegidas[(pos+1)%5]={sig}")
    return e

def estadistica(inicios):
    """inicios: lista de (elegidas, portales). Devuelve dict de métricas y lista de fallos."""
    n = len(inicios); fallos = []
    ord_ = [tuple(el) for el, _ in inicios]
    conj = [frozenset(el) for el, _ in inicios]
    consec_iguales = sum(1 for a, b in zip(ord_, ord_[1:]) if a == b)
    consec_mismo_conj = sum(1 for a, b in zip(conj, conj[1:]) if a == b)
    distintos_ord = len(set(ord_)); distintos_conj = len(set(conj))
    frec = [0] * N_SALAS
    for el in ord_:
        for s in el: frec[s] += 1
    esp = n * N_ELEGIDAS / N_SALAS
    chi2 = sum((f - esp) ** 2 / esp for f in frec)
    frec0 = [0] * N_SALAS
    for el in ord_: frec0[el[0]] += 1
    esp0 = n / N_SALAS
    chi2_0 = sum((f - esp0) ** 2 / esp0 for f in frec0)
    # P(mismo conjunto consecutivo)=1/C(20,5)=1/15504 -> esperado ~0.64 en 10000; umbral generoso
    lim_consec = max(5, n // 1000)
    if consec_mismo_conj > lim_consec: fallos.append(f"repetición consecutiva anormal: {consec_mismo_conj} > {lim_consec}")
    if n >= 1000 and distintos_ord < 0.99 * n: fallos.append(f"pocas secuencias distintas: {distintos_ord}/{n}")
    # chi2 gl=19: p=0.001 -> 43.82
    if n >= 1000 and chi2 > 43.82: fallos.append(f"frecuencia de salas no uniforme chi2={chi2:.2f}")
    if n >= 1000 and chi2_0 > 43.82: fallos.append(f"sala inicial no uniforme chi2={chi2_0:.2f}")
    return dict(n=n, consec_orden_iguales=consec_iguales, consec_mismo_conjunto=consec_mismo_conj,
                secuencias_distintas=distintos_ord, conjuntos_distintos=distintos_conj,
                chi2_salas=round(chi2, 2), chi2_sala_inicial=round(chi2_0, 2),
                frec_min=min(frec), frec_max=max(frec)), fallos

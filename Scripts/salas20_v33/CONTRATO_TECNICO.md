# KO-18 · L_Salas20 · contrato técnico (versión limpia, sin nombres ni rutas personales)

## Regla
20 salas básicas cerradas (4 paredes), pequeñas, cada una con una baldosa de color único. En cada inicio se eligen 5 de las 20 sin repetir.
Cada sala tiene 5 posibles puntos de portal y se activan 3 al azar: 1 lleva obligatoriamente a OTRA de las 5 elegidas y 2 devuelven a la misma sala.

## Restricciones
- UE 5.8.4, sin Visual Studio (sin C++): lógica en Blueprint; Python solo en el editor.
- Assets nuevos en /Game/Salas20/. Mapa: /Game/Salas20/L_Salas20. Tag de los actores generados: Salas20Gen. No se toca /Game/Sala/L_Sala.

## Geometría (cm)
- Sala i (0..19) en cuadrícula 5×4: centro X=(i%5)*2000, Y=(i//5)*2000, Z=0. Interior 800×800×400 con suelo, 4 paredes y techo, sin puertas.
- Baldosa 200×200 en el centro del suelo, material de color único (tabla de 20 colores con nombre en español, `paleta.json`).
- Punto de entrada PE_i: centro de la sala, Z=100, tag Entrada_i.
- 5 puntos de portal PP_i_k (k=0..4) junto a las paredes y esquinas, tags PuntoPortal, Sala_i, K_k.

## Lógica
- BP_GestorSalas (BeginPlay): aleatoriza la semilla, elige 5 índices distintos (orden = Elegidas[0..4]) y lleva al jugador a PE de Elegidas[0].
- Por cada sala elegida: baraja los 5 PP y se queda con 3; uno al azar lleva a Elegidas[(pos+1)%5], los otros 2 a PE de la misma sala.
- BP_Portal: trigger que teletransporta al destino; el portal bueno se distingue por color solo en modo debug.
- HUD de debug: sala actual con su color, orden de las 5 elegidas y destino de cada portal activo.

## Formato de log (lo valida verificacion/herramientas/comprobar_log.py)
```
SALAS20 MODO=BP|PY      (informativo)
SALAS20 INICIO
SALAS20 ELEGIDAS=a,b,c,d,e
SALAS20 PORTAL sala=i pp=k destino=j      (3 por cada sala elegida)
SALAS20 FIN
```
Portal bueno = Elegidas[(pos+1)%5]. Con la semilla 42 la referencia Python da Elegidas = [8, 12, 0, 19, 9].

## Criterios de QA
1. Log con 0 errores. 2. Al menos 5 inicios distintos (5 salas únicas de 20, distintas entre inicios).
3. En cada sala, 3 de 5 portales activos: exactamente 1 a otra de las 5 elegidas y 2 a la misma.
4. El personaje se mueve y entra bien por los portales, sin atascarse ni caer al vacío (destino con suelo, sin solapar portal al llegar y con cooldown).
5. HUD de debug legible. 6. Capturas sin datos personales.

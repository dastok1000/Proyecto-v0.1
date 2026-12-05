# KO-18 · L_Salas20 · 20 salas, 5 elegidas al azar, 3 portales por sala

Versión **v3.3**. Todo se ejecuta **dentro del editor de UE 5.8.4** (proyecto sin Visual Studio, sin C++).
La **v3.2 pasó en el PC en modo BP** (sesión 4): `comprobar_log` PASS, 6 inicios, 36/36 portales. Incidencia: el HUD
del `BP_GestorSalas` solo mostraba «ORDEN DE SALAS» y «SALA ACTUAL: N - color»; faltaban «BALDOSA: color #hex» (amarillo)
y «sala X de 5». Esta versión iguala el HUD BP al del runtime PY y usa la carpeta `Scripts\salas20_v33`.

## La regla (orden literal del encargo)
20 salas básicas cerradas (8 × 8 × 4 m, 4 paredes, sin puertas entre ellas), cada una con una baldosa de color distinto.
En **cada** inicio de juego se eligen **5 de las 20** (sin repetir). Cada sala tiene **5 posibles puntos de portal** y solo salen
**3 al azar**; **1 de los 3** lleva a otra de las 5 elegidas (la siguiente del orden; la última vuelve a la primera) y los **otros 2**
llevan a la misma sala. El jugador aparece en la primera sala elegida. Como no hay puertas, los portales son la única forma de pasar de sala.

## Ficheros (copiar la carpeta ENTERA)
| Fichero | Para qué |
|---|---|
| `crear_salas20.py` | **El que se ejecuta.** Integrador: llama a la geometría de Deidara, añade exposición fija, intenta el plan A (Blueprints) y si no el plan B |
| `generar_salas20.py` | Geometría de Deidara (sin cambios): mapa `/Game/Salas20/L_Salas20`, 20 salas, baldosas, `PE_i`, `PP_i_k`, luces, PlayerStart |
| `paleta.json`, `paleta_provisional.json` | Paleta de Tobi (la que se usa) y la provisional |
| `bp_salas20.py` | **Plan A**: construye `BP_Portal` y `BP_GestorSalas` con `unreal.BlueprintGraphEditor` (API experimental de 5.8) |
| `salas20_runtime.py` | **Plan B** (respaldo): la misma lógica en Python de editor; solo funciona con el editor abierto y Play in Editor |
| `CONTRATO_TECNICO.md` | Contrato técnico limpio (regla, geometría, formato de log, criterios) |
| `CHANGELOG.md` | Cambios de la v3.3 (HUD BP, carpeta `salas20_v33`, archivado de v32) |
| `limpiar_bp_salas20.ps1` | Paso opcional (editor cerrado): mueve `Content\Salas20\Blueprints` a `Saved\salas20_bp_backup_<fecha>` |
| `archivar_salas20.ps1` | Tras la QA, editor cerrado: mueve copias antiguas (`Scripts\salas20`, `salas20_v2`, `salas20_v3`, `salas20_v31` y `Saved\salas20_bp_backup_*`) a `Saved\salas20_archivo_<fecha>\`. No mueve la activa (`-Mantener salas20_v33`). Se niega si el editor o CrashReportClient están abiertos, o si el arranque PY sigue apuntando a una carpeta que se iba a mover. |
| `poner_mapa_inicio.ps1` | Tras la QA, editor cerrado: copia `Config\DefaultEngine.ini` a `Saved\salas20_archivo_<fecha>\` y cambia solo `EditorStartupMap` y `GameDefaultMap` a `/Game/Salas20/L_Salas20`. `-Revertir` restaura la copia. |
| `verificacion/` | Pruebas locales y el comprobador de logs (`herramientas/comprobar_log.py`, parcheado para aceptar `SALAS20 MODO=`) |

## Pasos exactos para Kakuzu (v3.3, una sola sesión)

El mapa de inicio y el archivado van **en esta misma sesión**, pero solo después del PASS de los ≥5 inicios (paso 3).
Si el modo queda `MODO=PY`, `init_unreal.py` / `salas20_modo.json` apuntan a la ruta absoluta del runtime: hay que copiar y ejecutar
esta carpeta como `Scripts\salas20_v33` para que el json apunte a v33; el archivado, después, no moverá esa carpeta.

0. **Opcional, pero recomendado si en `Content\Salas20\Blueprints` puede quedar un BP a medias.** Con el **editor cerrado**:
   ```
   powershell -ExecutionPolicy Bypass -File limpiar_bp_salas20.ps1 -Proyecto "<ruta del proyecto>"
   ```
   Comprueba que no hay `UnrealEditor`, mueve (no borra) `Content\Salas20\Blueprints` a `Saved\salas20_bp_backup_<fecha>` y lista cada fichero con su SHA-256. La sonda a medias (`BP_SondaSalas20`) y cualquier BP a medias quedan fuera de `Content`. El script no lleva rutas fijas: hay que pasar la ruta del proyecto. Si no se hace este paso, `crear_salas20.py` **tampoco carga** esos BP (usa un nombre nuevo si hay duda); moverlos evita que el registro deje paquetes raros.

1. **Crear v3.3.** Copiar **esta** carpeta a `Scripts\salas20_v33\` dentro del proyecto (todos los `.py`/`.json`, los `.ps1` y `verificacion\` es opcional). No pises `Scripts\salas20_v32` ni versiones anteriores: el archivado las moverá después (v1, v2, v3, v31 y v32).
   En el editor: *Edit > Plugins* → **Python Editor Script Plugin** activado (reiniciar si hace falta).
   **Guardar o descartar** los cambios del mapa abierto (si no, `load_level`/`new_level` pueden abrir un diálogo modal).
   *Tools > Execute Python Script…* → `…\Scripts\salas20_v33\crear_salas20.py`. Abrir *Window > Developer Tools > Output Log* y filtrar por `CrearSalas20`.
   Termina con `LISTO (MODO=BP)` o `LISTO (MODO=PY)` y escribe una línea `SALAS20 MODO=BP` o `SALAS20 MODO=PY`.
   En el log de creación **no** debe aparecer ningún aviso `Plan A … AttributeError`.
   Si el plan A funciona (`MODO=BP`), el script quita el bloque de `init_unreal.py` y el json.
   Si queda `MODO=PY`, instala el arranque automático apuntando a `Scripts\salas20_v33\salas20_runtime.py`.
   Re-ejecutable: borra lo suyo (tag `Salas20Gen`) y lo regenera; **no** toca `/Game/Sala/L_Sala` ni cambia el mapa de inicio.

2. **Verificar los BP.** Si el log dice `MODO=BP`: en el Content Browser deben estar `BP_Portal` y `BP_GestorSalas` (o el nombre nuevo `_v31` / `_v32` si los anteriores eran dudosos), compilados, y en el nivel 100 `BP_Portal_*` + `BP_GestorSalas` (tag `GestorSalas`). Si dice `MODO=PY`, apunta el `AVISO` del plan A (no debería ser un AttributeError de colocación).

3. **Al menos 5 inicios con el editor de Unreal en primer plano** (si queda en segundo plano el HUD puede marcar fps 3.00 y la prueba no vale). Abrir `L_Salas20` y pulsar **Play** (PIE). Repetir Play/Stop **al menos 5 veces**. Comprobar el log con
   `python verificacion\herramientas\comprobar_log.py Proyecto.log --min-inicios 5` → `RESULTADO: PASS`.
   A ojo: paredes distinguibles (luz subida; ver valores abajo), baldosa no quemada, HUD blanco/amarillo legible.
   El HUD (BP y PY) debe mostrar:
   * `SALA ACTUAL: N - color (sala X de 5)` (blanco);
   * `BALDOSA: terracota #C1675C` (nombre de la paleta y su #hex, en amarillo);
   * `ORDEN DE SALAS: …` (blanco, en BP; en PY la línea se llama `ORDEN:`).
   **En cada uno de los ≥5 inicios el conductor debe registrar en el log de la sesión que el texto del HUD coincide con la baldosa que hay bajo el pawn** (nombre y #hex). El propio juego escribe `S20EVT hud baldosa=… sala=N (sala 1 de 5)` en el Output Log al empezar cada partida (no usa el prefijo `SALAS20`, para no romper `comprobar_log`).

4. **En esta misma sesión, tras el PASS de los ≥5 inicios.** Mapa de inicio. Editor **cerrado**:
   ```
   powershell -ExecutionPolicy Bypass -File poner_mapa_inicio.ps1 -Proyecto "<ruta del proyecto>" -Mapa /Game/Salas20/L_Salas20
   ```
   Hace copia de `Config\DefaultEngine.ini` a `Saved\salas20_archivo_<fecha>\`, cambia solo `EditorStartupMap` y `GameDefaultMap` en `[/Script/EngineSettings.GameMapsSettings]` (las crea si faltan), muestra diff y SHA-256. Para deshacer:
   ```
   powershell -ExecutionPolicy Bypass -File poner_mapa_inicio.ps1 -Proyecto "<ruta del proyecto>" -Revertir
   ```

5. **En esta misma sesión, editor cerrado**, y solo cuando v3.3 ya está instalada en `Scripts\salas20_v33` (si el modo es PY, tras haber ejecutado `crear_salas20.py` de v3.3 para que el json apunte a v33):
   ```
   powershell -ExecutionPolicy Bypass -File archivar_salas20.ps1 -Proyecto "<ruta del proyecto>" -Mantener salas20_v33
   ```
   Mueve (no borra) `Scripts\salas20` (v1, si existe con ese nombre), `Scripts\salas20_v2`, `Scripts\salas20_v3`, `Scripts\salas20_v31`, `Scripts\salas20_v32` y `Saved\salas20_bp_backup_*` a `Saved\salas20_archivo_<fecha>\`, listando hashes. **No** mueve `Scripts\salas20_v33`. No borra nada. Se niega si hay `UnrealEditor` o `CrashReportClient` abiertos, o si el arranque PY sigue apuntando a una carpeta que se iba a mover.
Si el log de creación dice `MODO=PY`: el script carga el respaldo en esa misma sesión y deja un **arranque automático**
(bloque marcado `SALAS20 AUTOARRANQUE` en `<Proyecto>\Content\Python\init_unreal.py` más `Content\Python\salas20_modo.json`).
Al abrir el editor, el bloque carga `salas20_runtime.py` solo si existe `Content\Salas20` y el modo es PY; si falla, solo avisa (nunca un error).
Si ya existía un `init_unreal.py`, se **añade** el bloque sin tocar lo demás (y se reemplaza, no se duplica, al re-ejecutar). Si sus marcas están rotas o no se puede leer, no se toca y se avisa.
Si el plan A funciona, no se instala nada y se **quita** el bloque (y el `.json`) que hubiera dejado una ejecución anterior.

## Qué dice el log y cómo comprobar la regla en el juego
Por cada Play salen estas líneas en el Output Log (filtro `SALAS20`), **en el mismo formato en los dos modos**:
```
SALAS20 MODO=BP            (o PY)
SALAS20 INICIO
SALAS20 ELEGIDAS=8,12,0,19,9
SALAS20 PORTAL sala=8 pp=2 destino=12      <- 3 líneas por sala elegida, 15 en total
SALAS20 FIN
S20EVT hud baldosa=verde salvia #80AF88 sala=8 (sala 1 de 5)   <- al empezar cada partida
S20EVT teleport ...                        <- cada vez que cruzas un portal
```
* **Comprobación automática:** copiar el log (`Saved\Logs\Proyecto.log`) y ejecutar
  `python verificacion\herramientas\comprobar_log.py Proyecto.log --min-inicios 5` → debe imprimir `RESULTADO: PASS`
  (5 salas distintas por inicio, 3 portales por sala, 1 a otra sala y 2 a la misma, destino = siguiente elegida, conjuntos distintos entre inicios).
  El comprobador original de Kisame **no** conoce la línea `SALAS20 MODO=`; usar la copia parcheada de `verificacion\herramientas\`.
* **A ojo:** el HUD (texto blanco/amarillo, legible sobre fondo oscuro) muestra `SALA ACTUAL: N - color (sala X de 5)`, la línea amarilla `BALDOSA: nombre #hex` (debe coincidir con la baldosa bajo el pawn) y el orden de las 5 salas.
  Cruza el portal: en cada sala, de los 3 portales activos, uno te lleva a la sala siguiente del orden y los otros dos te dejan en el centro de la misma sala.
  En modo PY los portales activos se ven (anillo + marco cian `#00E5FF`, el bueno en naranja en modo debug) y encima de cada uno pone su destino;
  en modo BP se ven como un disco cian (el bueno, naranja si esa parte opcional se pudo construir) y el HUD es el mismo criterio: orden, sala actual con «sala X de 5» y línea BALDOSA en amarillo.
* La semilla 42 da `ELEGIDAS=8,12,0,19,9` en la **referencia Python** (comprobación extra, no criterio de aceptación: la igualdad bit a bit con
  `FRandomStream` del motor no está probada; el criterio es el log real pasando por `comprobar_log.py`).
* Modo PY, además: `Saved\Salas20\partidas.log` y autoprueba opcional (`salas20_runtime.py`, función `iniciar_autoprueba`).

## Los dos planes
| | Plan A: Blueprints (`MODO=BP`) | Plan B: Python (`MODO=PY`) |
|---|---|---|
| Qué es | `BP_GestorSalas` (BeginPlay: algoritmo + log + teletransporte inicial) y `BP_Portal` (solape → teletransporte), creados con `BlueprintGraphEditor` | `salas20_runtime.py`, engancha el tick del editor |
| PIE | previsto | previsto |
| `-game` / Standalone / empaquetado | previsto (es Blueprint puro) | `-game` con editor: **no verificado**; empaquetado: **no funciona** |
| Riesgo | API **experimental** de 5.8 sin probar: si algo falla, el script vacía los dos BP (no los borra) y pasa al plan B | depende de Python de editor |
Selección automática: `crear_salas20.py` comprueba con `hasattr` que existe la API, construye, **compila y mira `list_nodes_with_errors`**;
cualquier fallo (nodo, pin o conexión inexistente, error de compilación) → los BP se dejan vacíos y se usa el plan B (`AVISO: Plan A … NO disponible: <motivo>` en el log; el motivo lista los pines que sí existen, útil para corregir nombres).
Para forzar: variable de entorno `SALAS20_MODO=PY` (o `BP`) al lanzar el editor, o `USAR_BLUEPRINT = False` en `crear_salas20.py`.
El plan A guarda referencias a los actores (3 arrays «Instance Editable» del gestor: `Entradas` 20, `Portales` 100, `Nombres` 20) en lugar de buscar por tag en
tiempo de juego; los tags del contrato (`PuntoPortal`, `Sala_i`, `Entrada_i`, `K_k`, `Salas20Gen`) siguen en los actores y los usa el plan B y el comprobador.

## Comprobación previa del plan A y Blueprints (v3.1, sigue en v3.2)
Lección de la sesión 3: **nunca cargar un Blueprint existente que pueda estar a medias**. `LoadAsset` de `BP_SondaSalas20` (sin `GeneratedClass`) provocó un crash nativo (`Assertion failed: nullptr != GeneratedClass`) que el `try` de Python no captura.

* Antes de cargar `BP_Portal` o `BP_GestorSalas`, se consulta el **Asset Registry** (`get_asset_by_object_path` / `get_assets_by_package_name`, `include_only_on_disk_assets=True`) y se leen los tags `GeneratedClass` y `ParentClass` **sin cargar el paquete**. Si falta cualquiera, no hay dato, o hay duda, **no se carga**: se deja intacto y se crea un nombre nuevo (`…_v31`, `…_v31_2`, …). El nivel referencia las rutas nuevas.
* La **sonda se crea siempre nueva** (se intenta `/Temp/Salas20Sonda/BP_SondaSalas20_v31_*`, que no entra en el guardado de `/Game/Salas20`; si el motor no lo permite, `/Game/Salas20/Blueprints/BP_SondaSalas20_v31_*`). Nunca se carga una sonda de disco, en particular nunca `/Game/Salas20/Blueprints/BP_SondaSalas20`. No se guarda a propósito; si el editor la escribiera, queda compilada y vacía (sana).
* Solo se guardan los BP que han **compilado bien**. No hay `save_directory` de `/Game/Salas20` entero. Los materiales van en `save_directory(/Game/Salas20/Materiales)` y el nivel se guarda aparte.
* La sonda resuelve en el motor **todas** las funciones, la macro `ForLoop`, `RandomStream`, literales en operadores (`Subtract_IntInt.A = 20`), arrays `int`/`string`/`Actor` y el Fisher-Yates completo, y elige la estrategia que compila.

## Notas de la revisión de Sasori (v2)
* La sonda prueba arrays de `int`, `string` y `Actor` (objeto) y compila tras crear las variables; si alguno falla, plan B limpio. `Array<BP_Portal>` no se puede probar antes de crear `BP_Portal`: si falla, el plan cae igual al B (se borran los BP).
* Los 100 `BP_Portal` del nivel llevan malla (disco), perfil `OverlapAllDynamic`, colisión `QueryOnly` y `Generate Overlap Events` = true en el componente (lo pone `crear_salas20.py` en cada instancia, con `set_editor_property('generate_overlap_events', True)`: en la API Python de UE 5.8 no hay un setter con ese nombre; `set_collision_profile_name` y `set_collision_enabled` sí existen, y si faltara alguno se usa también `set_editor_property`). El modo PY no usa nada de esto (mide distancias).
* Cooldown: en plan A es por portal (1 s) y, además, el jugador aparece a ≥ 320 cm de cualquier portal; no hay cooldown global.
* La vía de repuesto para nodos de array (`create_node_from_name("Utilities|Array|…")`) usa nombres de la paleta, que pueden estar traducidos en un editor en español; es solo repuesto: si no encaja, plan B.
* El log del plan A sale con `Print String` (Print to Log): vale en el editor (PIE) y en compilaciones Development; en Shipping no se imprime.

## Estado de los Blueprints (v3.1 + colocación v3.2)
Nunca se llama a `delete_asset` ni a `LoadAsset` sobre un BP dudoso. Un BP sano (tags del registro) se puede reutilizar vaciándolo; si el plan A falla a mitad, los de esta sesión que no han compilado bien se vacían en memoria y se intenta no marcar el paquete como modificado. Los viejos a medias se dejan donde están (mejor moverlos antes con `limpiar_bp_salas20.ps1`).
En la sesión 3b (v3.1) los dos BP **compilaron** y se guardaron; el fallo fue al colocar (`set_generate_overlap_events` no existe en 5.8). En v3.2 esa propiedad se asigna con `set_editor_property`.

## Qué crea (resumen)
* Mapa `/Game/Salas20/L_Salas20`: 20 salas en cuadrícula 5 × 4 separadas 2000 cm, interiores 800 × 800 × 400, baldosa 200 × 200 de color propio (paleta de Tobi), 1 luz por sala,
  `PE_i` en el centro (donde aparece el jugador), 5 `PP_i_k` por sala a ≥ 320 cm del centro, 1 `PlayerStart` en la sala 0 (el gestor lo mueve a la primera sala elegida).
* `PostProcessVolume` infinito con **exposición manual fija** y luz por sala reforzada (las salas de la QA v3.1 se veían oscuras). Valores **antes (v3.1 / Deidara)** → **después (v3.2)**:
  * luz por sala: **8000 → 16000 lm**, radio de atenuación **700 → 900 cm** (se ajusta *después* de la geometría de Deidara; `generar_salas20.py` no se modifica, SHA intacto);
  * PPV: ISO **800** (sin cambio), obturador **1/60 s** (sin cambio), bias **+0,0 → +0,5 EV**.
  En total +1 EV por la luz y +0,5 EV de bias, para distinguir las paredes sin subir el ISO (no quemar la baldosa). El HUD es `Print String` (no forma parte de la escena iluminada). Constantes `EXPOSICION_*` y `LUZ_*` al principio de `crear_salas20.py`.
* Materiales `M_Salas20Emisivo`, `MI_Portal` (cian `#00E5FF` emisivo), `MI_PortalBueno` (naranja).
* GameMode del nivel = `BP_ThirdPersonGameMode` si existe.
* Plan A: `Content\Salas20\Blueprints\BP_Portal`, `BP_GestorSalas` y 100 `BP_Portal` en el nivel (ocultos hasta que se activan) + 1 `BP_GestorSalas`. Plan B: 400 piezas visuales ocultas.

## Colores: índice 0..19 (log y HUD) frente a la lámina de Tobi (1..20)
El log, el HUD y los tags usan `indice_sala` **0..19**; la lámina `muestra.png` de Tobi numera **1..20** (columna «id»). Sala 0 = color nº 1 de la lámina.
| indice_sala (log/HUD) | id (lámina de Tobi) | color | hex |
|---|---|---|---|
| 0 | 1 | verde salvia | `#80AF88` |
| 1 | 2 | turquesa oscuro | `#238C8E` |
| 2 | 3 | ocre oliva | `#927B02` |
| 3 | 4 | rosa pálido | `#FFC0E3` |
| 4 | 5 | verde intenso | `#00C12B` |
| 5 | 6 | vainilla | `#F8E797` |
| 6 | 7 | verde botella | `#19553A` |
| 7 | 8 | ciruela | `#800B64` |
| 8 | 9 | azul acero | `#256696` |
| 9 | 10 | azul cobalto | `#0234AC` |
| 10 | 11 | terracota | `#C1675C` |
| 11 | 12 | rosa chicle | `#FF6AB7` |
| 12 | 13 | granate | `#7C0C00` |
| 13 | 14 | violeta | `#A100ED` |
| 14 | 15 | lavanda | `#7D7FF1` |
| 15 | 16 | frambuesa | `#B43057` |
| 16 | 17 | celeste | `#77B4F4` |
| 17 | 18 | verde menta | `#C7F3CB` |
| 18 | 19 | canela | `#8A561D` |
| 19 | 20 | verde lima | `#88FF00` |

## Qué está verificado y qué no
Verificado en la caja (Python, sin Unreal):
`python3 verificacion/probar_integracion.py` (pruebas del integrador con el stub de Deidara: 281 + extras, tags, idempotencia, `L_Sala` intacta, plan A/plan B/forzado, solape por `set_editor_property`, luz reforzada),
`python3 verificacion/probar_bp_falso.py` (lógica de `bp_salas20.py` con una API falsa),
`python3 verificacion/probar_runtime_mundo.py`, `python3 verificacion/probar_arranque.py`,
`python3 verificacion/probar_ops_ps1.py` (archivado no toca la activa; mapa de inicio y revertir sobre un ini de ejemplo),
`python3 verificacion/simular_salas20.py` (20 000 inicios: 5 distintas de 20, 1+2, runtime == referencia de Itachi, tabla de colores == paleta, log de 50 inicios → `comprobar_log` PASS).
En un Unreal real: sesión 3b (v3.1, PY) PASS; sesión 4 (v3.2, BP) PASS (`comprobar_log`, 6 inicios, 36/36 portales), con la incidencia del HUD BP incompleto.
**NO verificado en el motor real todavía (v3.3):** el HUD BP con `BALDOSA: color #hex` y «sala X de 5», ni el mapa de inicio / archivado en esa misma sesión.

## Riesgos
1. API de Blueprint en Python **experimental** y sin probar → por eso hay plan B automático; el motivo del fallo queda en el log.
2. Plan B solo funciona con editor + PIE. 3. Exposición y luz ajustadas en v3.2 (8000→16000 lm, radio 700→900, bias +0,0→+0,5; ISO 800). Si la baldosa se quema o sigue oscura, ajustar `LUZ_LUMENES`/`EXPOSICION_BIAS` y re-ejecutar.
4. Diálogo modal si el mapa abierto tiene cambios. 5. El cooldown del portal en plan A es opcional (si `Delay` no se pudo crear queda sin él; la geometría ya impide re-disparo: el jugador aparece a ≥ 320 cm de cualquier portal).
6. Hidan: `WBP_DebugHUD` es opcional y manual; el HUD usa `Print String`.

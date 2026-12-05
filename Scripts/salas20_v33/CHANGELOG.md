# CHANGELOG · L_Salas20

## v3.3

Incidencia de la sesión 4 (v3.2, MODO=BP, `comprobar_log` PASS, 6 inicios): el HUD de `BP_GestorSalas` solo mostraba
«ORDEN DE SALAS: …» y «SALA ACTUAL: N - color». Faltaban «BALDOSA: color #hex» y «sala X de 5».

* HUD BP igualado al criterio del runtime PY:
  * `SALA ACTUAL: N - color (sala X de 5)` en blanco (clave `Salas20Sala`);
  * `BALDOSA: terracota #C1675C` (nombre de la paleta y su #hex, en amarillo, clave `Salas20Color`).
  * Tras un teletransporte, el `BP_Portal` actualiza las dos líneas (`HexDestino` y `PosicionDestino`).
* El gestor recibe un array `Hexes[20]` (además de `Nombres[20]`), rellenado por `crear_salas20.py` desde `paleta.json`.
* En cada inicio se escribe en el Output Log `S20EVT hud baldosa=… sala=N (sala 1 de 5)` (prefijo `S20EVT`, no `SALAS20`, para no romper `comprobar_log`). El conductor debe registrar, en cada uno de los ≥5 inicios, que ese texto coincide con la baldosa bajo el pawn.
* `PrintString` en la API Python de UE 5.8 no tiene pin de escala: no se pudo agrandar el texto del HUD de forma trivial (el tamaño lo fija el motor). Sí se fija el color (blanco / amarillo).
* Literales en operadores comodín: se siguen poniendo después de conectar, o con `MakeLiteralInt`. No se hace `LoadAsset` de un BP a medias.
* Carpeta activa: `Scripts\salas20_v33`. `crear_salas20.py` y el json de arranque PY apuntan ahí.
* `archivar_salas20.ps1 -Mantener salas20_v33` mueve (no borra) v1, v2, v3, v31 y **v32** a `Saved\salas20_archivo_<fecha>\`.
* Kakuzu usa la v3.3 en **una sola sesión** que, tras el PASS, incluye `poner_mapa_inicio.ps1 -Mapa /Game/Salas20/L_Salas20` y el archivado.

## v3.2

* Colocación del plan A: `set_editor_property('generate_overlap_events', True)` (en 5.8 no existe el setter).
* Luz por sala 8000→16000 lm, radio 700→900 cm; bias PPV +0,0→+0,5 EV (ISO 800 sin cambio).
* Scripts `archivar_salas20.ps1` y `poner_mapa_inicio.ps1`.
* Sesión 4 en el PC: MODO=BP OK, 6 inicios, `comprobar_log` PASS; HUD BP incompleto (corregido en v3.3).

## v3.1

* No cargar un Blueprint a medias (Asset Registry sin `LoadAsset`). Sonda siempre nueva en `/Temp`.
* QA en PY (sesión 3b) PASS. Plan A compiló; la colocación falló por `set_generate_overlap_events`.

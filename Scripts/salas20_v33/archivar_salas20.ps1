# Mueve (no borra) SOLO una lista blanca exacta de carpetas en Scripts\:
#   salas20, salas20_v2, salas20_v3, salas20_v31, salas20_v32
# (solo las que existan; nunca la de -Mantener, por defecto salas20_v33).
# Destino: Saved\salas20_archivo_<fecha>\Scripts\.
# No usa comodines. No toca Saved\salas20_bp_backup_*, Scripts\crear_sala.py ni ningun otro fichero.
# Si el destino ya existe, para sin mover nada. -WhatIf lista lo que haria y no mueve.
# Solo con el editor CERRADO. Compatible con Windows PowerShell 5.1.
# No lleva rutas personales.
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File archivar_salas20.ps1 -Proyecto "X:\ruta\al\Proyecto" -Mantener salas20_v33
#   powershell -ExecutionPolicy Bypass -File archivar_salas20.ps1 -Proyecto "X:\ruta\al\Proyecto" -WhatIf
#
# Codigo de salida: 0 = hecho, no habia nada que mover, o simulacion; 1 = editor abierto,
# runtime PY en riesgo, destino ya existe, u otro error.

param(
    [Parameter(Mandatory = $true)]
    [string] $Proyecto,
    [string] $Mantener = "salas20_v33",
    [switch] $WhatIf
)

$ErrorActionPreference = "Stop"

# Lista blanca exacta (nombres de carpeta, no comodines).
$ListaBlanca = @("salas20", "salas20_v2", "salas20_v3", "salas20_v31", "salas20_v32")

if (-not (Test-Path -LiteralPath $Proyecto)) {
    Write-Error "No existe la ruta del proyecto: $Proyecto"
    exit 1
}
$Proyecto = (Resolve-Path -LiteralPath $Proyecto).Path

$Mantener = [System.IO.Path]::GetFileName($Mantener.TrimEnd("\", "/"))
if ([string]::IsNullOrWhiteSpace($Mantener)) {
    Write-Error "El parametro -Mantener no puede estar vacio."
    exit 1
}

$nombresProc = @("UnrealEditor", "UnrealEditor-Cmd", "CrashReportClient", "CrashReportClientEditor")
$editores = @(Get-Process -Name $nombresProc -ErrorAction SilentlyContinue)
if ($editores.Count -gt 0) {
    $pids = ($editores | ForEach-Object { $_.Id }) -join ", "
    Write-Error "UnrealEditor (o el cliente de crash) sigue en ejecucion (PID $pids). Cierra el editor y vuelve a lanzar este script."
    exit 1
}

function Get-Norma([string] $p) {
    if ([string]::IsNullOrWhiteSpace($p)) { return "" }
    return $p.Replace("/", "\").TrimEnd("\").ToLowerInvariant()
}

# Join-Path de 2 argumentos (PS 5.1 no admite mas de un ChildPath).
$scriptsDir = Join-Path $Proyecto "Scripts"
$origenes = New-Object System.Collections.Generic.List[object]

if (Test-Path -LiteralPath $scriptsDir) {
    foreach ($nombre in $ListaBlanca) {
        if ($nombre -eq $Mantener) { continue }
        $ruta = Join-Path $scriptsDir $nombre
        if (Test-Path -LiteralPath $ruta) {
            $item = Get-Item -LiteralPath $ruta
            # Solo la carpeta con ese nombre exacto; nunca un fichero (p. ej. crear_sala.py).
            if ($item.PSIsContainer -and $item.Name -eq $nombre) {
                [void]$origenes.Add(@{ Tipo = "scripts"; Ruta = $item.FullName; Nombre = $nombre })
            }
        }
    }
}

# No romper el arranque PY: el json apunta a la ruta absoluta del runtime.
$contentDir = Join-Path $Proyecto "Content"
$pythonDir = Join-Path $contentDir "Python"
$cfg = Join-Path $pythonDir "salas20_modo.json"
if (Test-Path -LiteralPath $cfg) {
    try {
        $datos = Get-Content -LiteralPath $cfg -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Error "No se pudo leer $cfg : $_. Instala/ejecuta crear_salas20.py de la version activa o corrige el json."
        exit 1
    }
    $runtime = [string] $datos.runtime
    $modo = [string] $datos.modo
    if ($modo -eq "PY" -and -not [string]::IsNullOrWhiteSpace($runtime)) {
        $rtNorm = Get-Norma $runtime
        foreach ($o in $origenes) {
            $pref = (Get-Norma $o.Ruta) + "\"
            if ($rtNorm -eq (Get-Norma $o.Ruta) -or $rtNorm.StartsWith($pref)) {
                Write-Error ("El arranque PY (Content\Python\salas20_modo.json) apunta a {0}, que se iba a archivar ({1}). Ejecuta antes crear_salas20.py de {2} (para que el json apunte a Scripts\{2}) o pasa -Mantener con la carpeta activa." -f $runtime, $o.Nombre, $Mantener)
                exit 1
            }
        }
        if (-not (Test-Path -LiteralPath $runtime)) {
            Write-Error ("El arranque PY apunta a {0}, que no existe. No se archiva para no dejar el modo PY roto." -f $runtime)
            exit 1
        }
    }
}

if ($origenes.Count -eq 0) {
    Write-Output ("No habia copias antiguas de la lista blanca que mover (se mantiene Scripts\{0} si existe)." -f $Mantener)
    exit 0
}

$fecha = Get-Date -Format "yyyyMMdd_HHmmss"
$destino = Join-Path (Join-Path $Proyecto "Saved") ("salas20_archivo_" + $fecha)
if (Test-Path -LiteralPath $destino) {
    Write-Error ("El destino ya existe: {0}. No se mueve nada. Espera un segundo y vuelve a lanzar, o elige otra hora." -f $destino)
    exit 1
}

$destinoScripts = Join-Path $destino "Scripts"

Write-Output ("Se mantiene (no se mueve): Scripts\{0}" -f $Mantener)
Write-Output "Lista blanca (solo estas carpetas, si existen):"
Write-Output ("  " + ($ListaBlanca -join ", "))
Write-Output "Se moverian (no se borra) a:"
Write-Output ("  " + (Join-Path $destinoScripts "<nombre>"))
foreach ($o in $origenes) {
    Write-Output ("  {0}  ->  {1}" -f $o.Ruta, (Join-Path $destinoScripts $o.Nombre))
}

if ($WhatIf) {
    Write-Output "WhatIf: no se ha movido nada."
    exit 0
}

New-Item -ItemType Directory -Path $destinoScripts | Out-Null

Write-Output "Archivado (movido, no borrado) en:"
Write-Output ("  " + $destinoScripts)
Write-Output "Ficheros:"

$n = 0
foreach ($o in $origenes) {
    $destItem = Join-Path $destinoScripts $o.Nombre
    if (Test-Path -LiteralPath $destItem) {
        Write-Error ("El destino parcial ya existe ({0}); se detiene. Lo ya movido permanece en {1} (nada se borra)." -f $destItem, $destinoScripts)
        exit 1
    }
    Move-Item -LiteralPath $o.Ruta -Destination $destItem
    Get-ChildItem -LiteralPath $destItem -Recurse -File -ErrorAction SilentlyContinue | Sort-Object FullName | ForEach-Object {
        $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        $rel = $_.FullName.Substring($destino.Length).TrimStart("\", "/")
        Write-Output ("  {0}  {1}" -f $hash, $rel)
        $script:n++
    }
}
Write-Output ("Total: {0} fichero(s) en {1} carpeta(s) movida(s)." -f $n, $origenes.Count)
exit 0

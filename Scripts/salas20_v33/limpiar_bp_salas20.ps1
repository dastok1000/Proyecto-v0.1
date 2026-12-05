# Mueve (no borra) Content\Salas20\Blueprints a Saved\salas20_bp_backup_<fecha>.
# Solo con el editor CERRADO. No lleva rutas personales: el proyecto se pasa por parámetro.
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File limpiar_bp_salas20.ps1 -Proyecto "X:\ruta\al\Proyecto"
#
# Codigo de salida: 0 = hecho o no habia nada que mover; 1 = editor abierto u otro error.

param(
    [Parameter(Mandatory = $true)]
    [string] $Proyecto
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Proyecto)) {
    Write-Error "No existe la ruta del proyecto: $Proyecto"
    exit 1
}
$Proyecto = (Resolve-Path -LiteralPath $Proyecto).Path
$origen = Join-Path $Proyecto "Content\Salas20\Blueprints"

$nombres = @("UnrealEditor", "UnrealEditor-Cmd", "CrashReportClientEditor")
$editores = @(Get-Process -Name $nombres -ErrorAction SilentlyContinue)
if ($editores.Count -gt 0) {
    $pids = ($editores | ForEach-Object { $_.Id }) -join ", "
    Write-Error "UnrealEditor (o el cliente de crash) sigue en ejecucion (PID $pids). Cierra el editor y vuelve a lanzar este script."
    exit 1
}

if (-not (Test-Path -LiteralPath $origen)) {
    Write-Output "No existe $origen : no hay Blueprints que mover."
    exit 0
}

$fecha = Get-Date -Format "yyyyMMdd_HHmmss"
$destino = Join-Path $Proyecto "Saved\salas20_bp_backup_$fecha"
$padre = Split-Path -Parent $destino
if (-not (Test-Path -LiteralPath $padre)) {
    New-Item -ItemType Directory -Path $padre | Out-Null
}

Move-Item -LiteralPath $origen -Destination $destino
Write-Output "Movido (no borrado):"
Write-Output "  de: $origen"
Write-Output "  a:  $destino"
Write-Output "Ficheros:"

$n = 0
Get-ChildItem -LiteralPath $destino -Recurse -File | Sort-Object FullName | ForEach-Object {
    $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $rel = $_.FullName.Substring($destino.Length).TrimStart("\", "/")
    Write-Output ("  {0}  {1}" -f $hash, $rel)
    $n++
}
Write-Output ("Total: {0} fichero(s). El editor, al abrir, ya no vera Content\Salas20\Blueprints (ni la sonda a medias)." -f $n)
exit 0

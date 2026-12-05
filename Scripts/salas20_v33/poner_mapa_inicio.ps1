# Con el editor CERRADO, cambia solo EditorStartupMap y GameDefaultMap en
# Config\DefaultEngine.ini (seccion [/Script/EngineSettings.GameMapsSettings]).
# Hace copia del ini a Saved\salas20_archivo_<fecha>\ y muestra diff y hashes.
# -Revertir restaura esa copia (la mas reciente, o -Desde).
#
# Compatible con Windows PowerShell 5.1 (no usa -split con opciones invalidas,
# ??, &&/||, Join-Path de mas de 2 argumentos ni utf8NoBOM).
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File poner_mapa_inicio.ps1 -Proyecto "X:\ruta\al\Proyecto" -Mapa /Game/Salas20/L_Salas20
#   powershell -ExecutionPolicy Bypass -File poner_mapa_inicio.ps1 -Proyecto "X:\ruta\al\Proyecto" -Revertir
#   powershell -ExecutionPolicy Bypass -File poner_mapa_inicio.ps1 -Proyecto "X:\ruta\al\Proyecto" -Revertir -Desde "X:\ruta\al\Proyecto\Saved\salas20_archivo_YYYYMMDD_HHMMSS"
#
# Codigo de salida: 0 = hecho; 1 = editor abierto u otro error.

param(
    [Parameter(Mandatory = $true)]
    [string] $Proyecto,
    [string] $Mapa = "/Game/Salas20/L_Salas20",
    [switch] $Revertir,
    [string] $Desde
)

$ErrorActionPreference = "Stop"
$Seccion = "[/Script/EngineSettings.GameMapsSettings]"
$Claves = @("EditorStartupMap", "GameDefaultMap")
$script:IniEncoding = $null

if (-not (Test-Path -LiteralPath $Proyecto)) {
    Write-Error "No existe la ruta del proyecto: $Proyecto"
    exit 1
}
$Proyecto = (Resolve-Path -LiteralPath $Proyecto).Path

$nombres = @("UnrealEditor", "UnrealEditor-Cmd", "CrashReportClient", "CrashReportClientEditor")
$editores = @(Get-Process -Name $nombres -ErrorAction SilentlyContinue)
if ($editores.Count -gt 0) {
    $pids = ($editores | ForEach-Object { $_.Id }) -join ", "
    Write-Error "UnrealEditor (o el cliente de crash) sigue en ejecucion (PID $pids). Cierra el editor y vuelve a lanzar este script."
    exit 1
}

# Join-Path de 2 argumentos (PS 5.1 no acepta mas de un ChildPath).
$ini = Join-Path (Join-Path $Proyecto "Config") "DefaultEngine.ini"
if (-not (Test-Path -LiteralPath $ini)) {
    Write-Error "No existe $ini"
    exit 1
}

function Get-Sha([string] $ruta) {
    return (Get-FileHash -LiteralPath $ruta -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-EncodingDeBytes([byte[]] $bytes) {
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        return New-Object System.Text.UTF8Encoding $true
    }
    if ($bytes.Length -ge 2 -and $bytes[0] -eq 0xFF -and $bytes[1] -eq 0xFE) {
        return New-Object System.Text.UnicodeEncoding $false, $true
    }
    if ($bytes.Length -ge 2 -and $bytes[0] -eq 0xFE -and $bytes[1] -eq 0xFF) {
        return New-Object System.Text.UnicodeEncoding $true, $true
    }
    if ($bytes.Length -ge 4) {
        $ceros = 0
        $lim = [Math]::Min($bytes.Length, 200)
        for ($i = 1; $i -lt $lim; $i += 2) {
            if ($bytes[$i] -eq 0) { $ceros++ }
        }
        if ($ceros -gt ($lim / 4)) {
            return New-Object System.Text.UnicodeEncoding $false, $false
        }
    }
    return New-Object System.Text.UTF8Encoding $false
}

function Get-TextoIni([string] $ruta) {
    $bytes = [System.IO.File]::ReadAllBytes($ruta)
    $enc = Get-EncodingDeBytes $bytes
    $script:IniEncoding = $enc
    $pre = $enc.GetPreamble()
    $off = 0
    if ($pre.Length -gt 0 -and $bytes.Length -ge $pre.Length) {
        $igual = $true
        for ($i = 0; $i -lt $pre.Length; $i++) {
            if ($bytes[$i] -ne $pre[$i]) { $igual = $false; break }
        }
        if ($igual) { $off = $pre.Length }
    }
    return $enc.GetString($bytes, $off, $bytes.Length - $off)
}

function Write-TextoIni([string] $ruta, [string] $texto) {
    $enc = $script:IniEncoding
    if ($null -eq $enc) {
        $enc = New-Object System.Text.UTF8Encoding $false
    }
    [System.IO.File]::WriteAllText($ruta, $texto, $enc)
}

# Parte lineas sin -split con opciones (en PS 5.1 "Text" no es un SplitOptions valido).
function Split-Lineas([string] $texto) {
    if ($null -eq $texto -or $texto.Length -eq 0) {
        return [string[]]@()
    }
    return [string[]]([regex]::Split($texto, "`r`n|`n|`r"))
}

function Show-Diff([string] $antes, [string] $despues) {
    $a = Split-Lineas $antes
    $b = Split-Lineas $despues
    $n = [Math]::Max($a.Count, $b.Count)
    $cambios = 0
    for ($i = 0; $i -lt $n; $i++) {
        $la = if ($i -lt $a.Count) { $a[$i] } else { "<fin de fichero>" }
        $lb = if ($i -lt $b.Count) { $b[$i] } else { "<fin de fichero>" }
        if ($la -cne $lb) {
            Write-Output ("  - {0}" -f $la)
            Write-Output ("  + {0}" -f $lb)
            $cambios++
        }
    }
    if ($cambios -eq 0) {
        Write-Output "  (sin cambios de texto)"
    }
}

function Set-ClavesMapa([string] $texto, [string] $mapa) {
    $nl = if ($texto -match "`r`n") { "`r`n" } elseif ($texto.Contains("`n")) { "`n" } else { "`r`n" }
    $endsWithNl = $texto.EndsWith("`n") -or $texto.EndsWith("`r")
    $lineas = New-Object System.Collections.Generic.List[string]
    if ($texto.Length -eq 0) {
        # vacio
    } else {
        $trozos = Split-Lineas $texto
        foreach ($t in $trozos) { [void]$lineas.Add($t) }
        if ($endsWithNl -and $lineas.Count -gt 0 -and $lineas[$lineas.Count - 1] -eq "") {
            $lineas.RemoveAt($lineas.Count - 1)
        }
    }

    $idxSec = -1
    $idxFin = $lineas.Count
    for ($i = 0; $i -lt $lineas.Count; $i++) {
        if ($lineas[$i].Trim() -eq $Seccion) {
            $idxSec = $i
            for ($j = $i + 1; $j -lt $lineas.Count; $j++) {
                if ($lineas[$j] -match "^\s*\[" -and $lineas[$j] -notmatch "^\s*;") {
                    $idxFin = $j
                    break
                }
            }
            break
        }
    }

    $hechas = @{}
    foreach ($k in $Claves) { $hechas[$k] = $false }

    if ($idxSec -lt 0) {
        if ($lineas.Count -gt 0 -and $lineas[$lineas.Count - 1].Trim() -ne "") {
            [void]$lineas.Add("")
        }
        [void]$lineas.Add($Seccion)
        foreach ($k in $Claves) { [void]$lineas.Add(("{0}={1}" -f $k, $mapa)) }
    } else {
        for ($i = $idxSec + 1; $i -lt $idxFin; $i++) {
            foreach ($k in $Claves) {
                if ($lineas[$i] -match ("^\s*" + [regex]::Escape($k) + "\s*=")) {
                    $lineas[$i] = "{0}={1}" -f $k, $mapa
                    $hechas[$k] = $true
                }
            }
        }
        $insertar = New-Object System.Collections.Generic.List[string]
        foreach ($k in $Claves) {
            if (-not $hechas[$k]) { [void]$insertar.Add(("{0}={1}" -f $k, $mapa)) }
        }
        if ($insertar.Count -gt 0) {
            $pos = $idxFin
            while ($pos -gt $idxSec + 1 -and $lineas[$pos - 1].Trim() -eq "") { $pos-- }
            $lineas.InsertRange($pos, $insertar)
        }
    }

    $out = [string]::Join($nl, $lineas.ToArray())
    if ($endsWithNl -or $texto.Length -eq 0) { $out = $out + $nl }
    return $out
}

function Find-CopiaIni {
    if ($Desde) {
        $d = $Desde
        if (-not (Test-Path -LiteralPath $d)) {
            Write-Error "No existe -Desde: $d"
            exit 1
        }
        $d = (Resolve-Path -LiteralPath $d).Path
        $c = Join-Path $d "DefaultEngine.ini"
        if (-not (Test-Path -LiteralPath $c)) {
            Write-Error "No hay DefaultEngine.ini en $d"
            exit 1
        }
        return $c
    }
    $padre = Join-Path $Proyecto "Saved"
    if (-not (Test-Path -LiteralPath $padre)) {
        Write-Error "No hay Saved\salas20_archivo_* con DefaultEngine.ini. Pasa -Desde."
        exit 1
    }
    $cands = @(Get-ChildItem -LiteralPath $padre -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "salas20_archivo_*" } |
        ForEach-Object {
            $c = Join-Path $_.FullName "DefaultEngine.ini"
            if (Test-Path -LiteralPath $c) { $_ }
        } | Sort-Object Name -Descending)
    if ($cands.Count -eq 0) {
        Write-Error "No hay Saved\salas20_archivo_* con DefaultEngine.ini. Pasa -Desde."
        exit 1
    }
    return (Join-Path $cands[0].FullName "DefaultEngine.ini")
}

if ($Revertir) {
    $copia = Find-CopiaIni
    $antes = Get-TextoIni $ini
    $hashAntes = Get-Sha $ini
    $hashCopia = Get-Sha $copia
    Copy-Item -LiteralPath $copia -Destination $ini -Force
    $despues = Get-TextoIni $ini
    $hashDesp = Get-Sha $ini
    Write-Output "Revertido DefaultEngine.ini desde:"
    Write-Output "  $copia"
    Write-Output ("  SHA copia:     {0}" -f $hashCopia)
    Write-Output ("  SHA antes:     {0}" -f $hashAntes)
    Write-Output ("  SHA despues:   {0}" -f $hashDesp)
    Write-Output "Diff:"
    Show-Diff $antes $despues
    exit 0
}

# Copia de seguridad (binaria, misma codificacion) y cambio de las dos claves.
$fecha = Get-Date -Format "yyyyMMdd_HHmmss"
$destino = Join-Path (Join-Path $Proyecto "Saved") ("salas20_archivo_" + $fecha)
if (Test-Path -LiteralPath $destino) {
    $n = 2
    while (Test-Path -LiteralPath ($destino + "_" + $n)) { $n++ }
    $destino = $destino + "_" + $n
}
New-Item -ItemType Directory -Path $destino | Out-Null
$copia = Join-Path $destino "DefaultEngine.ini"
Copy-Item -LiteralPath $ini -Destination $copia

$antes = Get-TextoIni $ini
$hashAntes = Get-Sha $ini
$hashCopia = Get-Sha $copia
if ($hashCopia -ne $hashAntes) {
    Write-Error "La copia no coincide con el ini de origen; no se modifica DefaultEngine.ini."
    exit 1
}
$despues = Set-ClavesMapa $antes $Mapa
Write-TextoIni $ini $despues
$hashDesp = Get-Sha $ini

Write-Output "Copia de DefaultEngine.ini en:"
Write-Output "  $copia"
Write-Output ("  SHA copia (origen): {0}" -f $hashCopia)
Write-Output ("  SHA ini antes:      {0}" -f $hashAntes)
Write-Output ("  SHA ini despues:    {0}" -f $hashDesp)
Write-Output "Claves escritas en $Seccion :"
Write-Output ("  EditorStartupMap={0}" -f $Mapa)
Write-Output ("  GameDefaultMap={0}" -f $Mapa)
Write-Output "Diff:"
Show-Diff $antes $despues
exit 0

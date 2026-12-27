# CertiAgent AI - Diagnostico de la Fase 0
# Solo lee informacion del equipo. No instala ni descarga nada.
# Guarda el resultado en docs\diagnostico.txt

$ErrorActionPreference = 'SilentlyContinue'
$salida = Join-Path $PSScriptRoot '..\docs\diagnostico.txt'
$r = New-Object System.Collections.Generic.List[string]

function Titulo($t) { $r.Add(''); $r.Add("== $t ==") }

function Probar($comando, [string[]]$parametros) {
    if (Get-Command $comando) {
        $v = (& $comando @parametros 2>&1 | Out-String).Trim()
        $r.Add("$comando $($parametros -join ' '): $v")
    } else {
        $r.Add("${comando}: no encontrado")
    }
}

$r.Add("Fecha: $(Get-Date -Format 'yyyy-MM-dd HH:mm')")

Titulo 'Sistema'
$os = Get-CimInstance Win32_OperatingSystem
$r.Add("$($os.Caption) version $($os.Version) $($os.OSArchitecture)")

Titulo 'Procesador'
Get-CimInstance Win32_Processor | ForEach-Object {
    $r.Add("$($_.Name.Trim()) | nucleos: $($_.NumberOfCores) | hilos: $($_.NumberOfLogicalProcessors)")
}

Titulo 'Memoria RAM'
$r.Add("Total: $([math]::Round($os.TotalVisibleMemorySize / 1MB, 1)) GB")
$r.Add("Libre ahora: $([math]::Round($os.FreePhysicalMemory / 1MB, 1)) GB")

Titulo 'GPU'
Get-CimInstance Win32_VideoController | ForEach-Object {
    $r.Add("$($_.Name) | driver $($_.DriverVersion)")
}
# Win32_VideoController no informa bien mas de 4 GB, por eso se lee el registro
$clave = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*'
Get-ItemProperty $clave | ForEach-Object {
    $m = $_.'HardwareInformation.qwMemorySize'
    if ($m) { $r.Add("VRAM $($_.DriverDesc): $([math]::Round($m / 1GB, 1)) GB") }
}
Probar 'nvidia-smi' @('--query-gpu=name,memory.total,memory.free', '--format=csv')

Titulo 'Disco'
Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object {
    $r.Add("$($_.DeviceID) libre $([math]::Round($_.FreeSpace / 1GB, 1)) GB de $([math]::Round($_.Size / 1GB, 1)) GB")
}

Titulo 'Herramientas'
Probar 'python' @('--version')
Probar 'py' @('--list')
Probar 'git' @('--version')
Probar 'node' @('--version')
Probar 'npm' @('--version')
Probar 'ollama' @('--version')
Probar 'ollama' @('list')

$r | Set-Content -Path $salida -Encoding UTF8
$r | ForEach-Object { Write-Host $_ }
Write-Host ''
Write-Host "Listo. Resultado guardado en: $((Resolve-Path $salida).Path)"

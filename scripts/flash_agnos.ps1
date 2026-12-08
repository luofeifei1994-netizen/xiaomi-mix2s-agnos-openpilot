param(
    [switch]$FlashBootPermanent = $false,
    [switch]$SkipFormatUserdata = $false,
    [switch]$BootOnly = $false,
    [string]$OutDir = "",
    [string]$FastbootPath = ""
)

$ErrorActionPreference = "Stop"

if (-not $OutDir) {
    $OutDir = Join-Path (Split-Path -Parent $PSScriptRoot) "output"
}

if (-not $FastbootPath) {
    $cmd = Get-Command fastboot -ErrorAction SilentlyContinue
    if ($cmd) {
        $FastbootPath = $cmd.Source
    } elseif (Test-Path (Join-Path $env:LOCALAPPDATA "Android\platform-tools\fastboot.exe")) {
        $FastbootPath = Join-Path $env:LOCALAPPDATA "Android\platform-tools\fastboot.exe"
    } else {
        throw "fastboot not found! Add Android platform-tools to PATH or pass -FastbootPath <path\to\fastboot.exe>."
    }
}

$BootImg = Join-Path $OutDir "agnos-polaris-boot.img"
$SystemImg = Join-Path $OutDir "agnos-polaris-system.img"

if (-not (Test-Path $BootImg)) {
    throw "Missing boot image: $BootImg (download from GitHub Release or build with scripts/build_kernel.sh)"
}
if (-not $BootOnly -and -not (Test-Path $SystemImg)) {
    throw "Missing system image: $SystemImg (download from GitHub Release or build with scripts/build_rootfs.sh)"
}

Write-Host "=== Checking Fastboot device ===" -ForegroundColor Cyan
$devs = & $FastbootPath devices
if (-not $devs) {
    throw "No fastboot device detected! Put MIX 2S in Fastboot mode (Power + Vol Down) and check USB cable/port (use USB 2.0 hub if screen shows 'Press any key to shutdown')."
}
Write-Host $devs

if (-not $BootOnly) {
    Write-Host "`n=== [1/3] Flashing AGNOS 20.8 polaris system.img -> system (sde48) ===" -ForegroundColor Cyan
    & $FastbootPath flash system $SystemImg

    if (-not $SkipFormatUserdata) {
        Write-Host "`n=== [2/3] Formatting userdata (sda21) as clean ext4 for AGNOS /data ===" -ForegroundColor Cyan
        & $FastbootPath format:ext4 userdata
        & $FastbootPath format:ext4 cache
    }
}

if ($FlashBootPermanent) {
    Write-Host "`n=== [3/3] Permanently flashing agnos-polaris-boot.img -> boot (sde45) ===" -ForegroundColor Yellow
    & $FastbootPath flash boot $BootImg
    & $FastbootPath reboot
} else {
    Write-Host "`n=== [3/3] Non-destructive test boot via fastboot boot ===" -ForegroundColor Green
    & $FastbootPath boot $BootImg
}

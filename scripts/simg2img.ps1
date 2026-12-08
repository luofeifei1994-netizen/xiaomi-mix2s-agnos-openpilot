param(
    [string]$Src = (Join-Path (Split-Path -Parent $PSScriptRoot) "output\agnos-polaris-system.img"),
    [string]$Dst = (Join-Path (Split-Path -Parent $PSScriptRoot) "output\agnos-polaris-system.raw.img")
)
$ErrorActionPreference = "Stop"
$inFs = [System.IO.File]::OpenRead($Src)
$outFs = [System.IO.File]::Create($Dst)
$br = New-Object System.IO.BinaryReader($inFs)
try {
    $magic = $br.ReadUInt32()
    if ($magic -ne [uint32]3978755898) { throw ("Bad sparse magic: 0x{0:X}" -f $magic) }
    $major = $br.ReadUInt16(); $minor = $br.ReadUInt16()
    $fileHdrSz = $br.ReadUInt16(); $chunkHdrSz = $br.ReadUInt16()
    $blkSz = $br.ReadUInt32(); $totalBlks = $br.ReadUInt32(); $totalChunks = $br.ReadUInt32()
    $null = $br.ReadUInt32() # checksum
    if ($fileHdrSz -gt 28) { $inFs.Seek($fileHdrSz - 28, [System.IO.SeekOrigin]::Current) | Out-Null }

    $buf = New-Object byte[] (4 * 1024 * 1024)
    $outBlocks = [int64]0
    for ($i = 0; $i -lt $totalChunks; $i++) {
        $ctype = [int]$br.ReadUInt16(); $null = $br.ReadUInt16()
        $chunkSz = [int64]$br.ReadUInt32(); $totalSz = [int64]$br.ReadUInt32()
        if ($chunkHdrSz -gt 12) { $inFs.Seek($chunkHdrSz - 12, [System.IO.SeekOrigin]::Current) | Out-Null }
        $dataSz = $totalSz - $chunkHdrSz
        if ($ctype -eq 0xCAC1) {
            $rem = $chunkSz * $blkSz
            while ($rem -gt 0) {
                $toRead = [int][Math]::Min($rem, $buf.Length)
                $n = $inFs.Read($buf, 0, $toRead)
                if ($n -le 0) { throw "Unexpected EOF" }
                $outFs.Write($buf, 0, $n)
                $rem -= $n
            }
            $outBlocks += $chunkSz
        } elseif ($ctype -eq 0xCAC2) {
            $fill = $br.ReadBytes(4)
            $blk = New-Object byte[] $blkSz
            for ($k = 0; $k -lt $blkSz; $k += 4) { [Array]::Copy($fill, 0, $blk, $k, 4) }
            for ($j = 0; $j -lt $chunkSz; $j++) { $outFs.Write($blk, 0, $blkSz) }
            $outBlocks += $chunkSz
        } elseif ($ctype -eq 0xCAC3) {
            $outFs.Seek($chunkSz * $blkSz, [System.IO.SeekOrigin]::Current) | Out-Null
            $outBlocks += $chunkSz
        } elseif ($ctype -eq 0xCAC4) {
            $inFs.Seek($dataSz, [System.IO.SeekOrigin]::Current) | Out-Null
        } else {
            throw ("Unknown chunk type 0x{0:X}" -f $ctype)
        }
    }
    $outFs.SetLength([int64]$totalBlks * [int64]$blkSz)
    Write-Host ("Unpacked {0} -> {1} ({2} bytes)" -f $Src, $Dst, $outFs.Length)
} finally {
    $br.Close(); $inFs.Close(); $outFs.Close()
}

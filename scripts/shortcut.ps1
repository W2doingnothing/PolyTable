param(
    [ValidateSet('A','B','C','D','E','F')][string]$Logo = 'A',
    [switch]$Create
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$desktop = [Environment]::GetFolderPath('Desktop')
if (!(Test-Path -LiteralPath $desktop -PathType Container)) { throw 'Desktop is not available' }
$name = ([string][char]0x4f17) + [char]0x5f08
$shortcut = Join-Path $desktop "$name.lnk"
$exe = Join-Path $root 'PolyTable.exe'
$icon = Join-Path $root ".runtime\PolyTable-$Logo.ico"
foreach ($file in @($exe, $icon)) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw 'Launcher files missing' }
}
$shell = New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $shortcut) {
    $item = Get-Item -LiteralPath $shortcut -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected link' }
    $link = $shell.CreateShortcut($shortcut)
    if ($link.TargetPath -ne $exe) { throw 'Shortcut belongs to another installation' }
} elseif ($Create) {
    $link = $shell.CreateShortcut($shortcut)
    $link.TargetPath = $exe
    $link.WorkingDirectory = $root
    $link.Description = "$name - PolyTable"
} else { throw 'Shortcut not found' }
$link.IconLocation = "$icon,0"
$link.Save()
$check = $shell.CreateShortcut($shortcut)
if ($check.TargetPath -ne $exe -or ($check.IconLocation -split ',\s*0$')[0] -ne $icon) { throw 'Shortcut verification failed' }
Write-Output $shortcut

param([switch]$DesktopShortcut)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$python = Join-Path $root '.venv\Scripts\pythonw.exe'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $compiler)) { $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
if (!(Test-Path -LiteralPath $python)) { throw '请先按 README.md 配置项目 .venv' }
if (!(Test-Path -LiteralPath $compiler)) { throw '未找到 Windows .NET Framework C# 编译器' }
$runtime = Join-Path $root '.runtime'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$icon = Join-Path $runtime 'TableChorus.ico'
# Use the existing web brand color and two speech bubbles, no downloaded icon.
Add-Type -AssemblyName System.Drawing
$css = Get-Content -LiteralPath (Join-Path $root 'web\style.css') -Raw
$accent = [regex]::Match($css,'--accent:(#[0-9A-Fa-f]{6})').Groups[1].Value
if (!$accent) { throw '项目色板未找到主色' }
$bitmap = New-Object System.Drawing.Bitmap(64,64)
$g = [System.Drawing.Graphics]::FromImage($bitmap)
$brush = New-Object System.Drawing.SolidBrush([System.Drawing.ColorTranslator]::FromHtml($accent))
$pen = New-Object System.Drawing.Pen([System.Drawing.Color]::White,4)
try {
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.Clear([System.Drawing.Color]::Transparent)
  $g.FillEllipse($brush,20,17,41,34)
  $g.FillPolygon($brush,[System.Drawing.Point[]]@([System.Drawing.Point]::new(48,45),[System.Drawing.Point]::new(58,60),[System.Drawing.Point]::new(43,49)))
  $g.FillEllipse($brush,3,3,48,37)
  $g.FillPolygon($brush,[System.Drawing.Point[]]@([System.Drawing.Point]::new(13,30),[System.Drawing.Point]::new(7,47),[System.Drawing.Point]::new(27,35)))
  $g.DrawLine($pen,14,16,38,16)
  $g.DrawLine($pen,14,25,29,25)
  $created = [System.Drawing.Icon]::FromHandle($bitmap.GetHicon())
  $stream = [IO.File]::Create($icon)
  try { $created.Save($stream) } finally { $stream.Dispose(); $created.Dispose() }
} finally { $g.Dispose(); $bitmap.Dispose(); $brush.Dispose(); $pen.Dispose() }

$exe = Join-Path $root 'TableChorus.exe'
$temporary = Join-Path $runtime 'TableChorus.exe'
& $compiler /nologo /target:winexe /codepage:65001 /platform:anycpu /optimize+ "/out:$temporary" "/win32icon:$icon" /reference:System.Windows.Forms.dll (Join-Path $PSScriptRoot 'local-launcher.cs')
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $temporary)) { throw '本地启动器编译失败' }
Copy-Item -LiteralPath $temporary -Destination $exe -Force
if ($DesktopShortcut) {
    $desktop = [Environment]::GetFolderPath('Desktop')
    if (!(Test-Path -LiteralPath $desktop -PathType Container)) { throw '未找到桌面目录' }
    $shortcut = Join-Path $desktop '围谈.lnk'
    $shell = New-Object -ComObject WScript.Shell
    if (Test-Path -LiteralPath $shortcut) {
        $existing = $shell.CreateShortcut($shortcut)
        if ($existing.TargetPath -and $existing.TargetPath -ne $exe) { throw '桌面存在同名但指向另一程序的快捷方式；未覆盖' }
    }
    $link = $shell.CreateShortcut($shortcut)
    $link.TargetPath = $exe
    $link.WorkingDirectory = $root
    $link.IconLocation = "$exe,0"
    $link.Description = '围谈 · TableChorus（本地开发版）'
    $link.Save()
    Write-Output $shortcut
}
Write-Output $exe

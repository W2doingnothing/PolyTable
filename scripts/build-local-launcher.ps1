param([switch]$DesktopShortcut, [ValidateSet('A','B','C','D','E','F')][string]$Logo='A')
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
& node (Join-Path $root 'scripts\render-icons.cjs')
if ($LASTEXITCODE) { throw '生成图标失败，请检查项目浏览器测试环境' }
$icon = Join-Path $runtime "PolyTable-$Logo.ico"
$exe = Join-Path $root 'PolyTable.exe'
$temporary = Join-Path $runtime 'PolyTable.exe'
& $compiler /nologo /target:winexe /codepage:65001 /platform:anycpu /optimize+ "/out:$temporary" "/win32icon:$icon" /reference:System.Windows.Forms.dll (Join-Path $PSScriptRoot 'local-launcher.cs')
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $temporary)) { throw '本地启动器编译失败' }
Copy-Item -LiteralPath $temporary -Destination $exe -Force
if ($DesktopShortcut) {
    & (Join-Path $PSScriptRoot 'shortcut.ps1') -Logo $Logo -Create
}
Write-Output $exe

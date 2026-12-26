$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw '请先建立 .venv 并安装 requirements.txt'
}
& $python -m pip check
if ($LASTEXITCODE) {throw '依赖检查失败'}
$version = (Get-Content -LiteralPath VERSION -Raw).Trim()
& $python -m PyInstaller --noconfirm --onedir --windowed --noupx --name TableChorus --log-level WARN --add-data 'VERSION:.' --add-data 'web:web' --collect-data webview --hidden-import uvicorn.protocols.websockets.websockets_sansio_impl main.py
if ($LASTEXITCODE) {throw '打包失败'}
& $python scripts_licenses.py
if ($LASTEXITCODE) {throw '许可证整理失败'}
Copy-Item -LiteralPath 'README.md','LICENSE','THIRD_PARTY_NOTICES.md','CHANGELOG.md' -Destination 'dist\TableChorus'
Compress-Archive -LiteralPath 'dist\TableChorus' -DestinationPath "dist\TableChorus-$version-Windows-x64.zip" -Force
Write-Output (Resolve-Path -LiteralPath 'dist\TableChorus\TableChorus.exe')

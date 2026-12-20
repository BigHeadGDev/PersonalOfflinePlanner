# Build the current, already compiled UI. Keep all write paths inside POP.
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath "$PSScriptRoot\..").Path
$python = Join-Path $root ".venv\Scripts\python.exe"
$oldPath=$env:Path
$oldConfig=$env:PYINSTALLER_CONFIG_DIR
Push-Location -LiteralPath $root
try {
    if (!(Test-Path -LiteralPath 'ui\dist\index.html')) { throw 'Build ui first' }
    $env:Path="$env:SystemRoot\System32;$env:SystemRoot;$root\.venv\Scripts"
    $env:PYINSTALLER_CONFIG_DIR=Join-Path $root 'build\pyi'
    & $python -m PyInstaller --windowed --onedir --name POP --workpath build\work --specpath build --distpath dist --log-level WARN --icon "$root\assets\pop.ico" --add-data "$root\assets\pop.ico;assets" --add-data "$root\ui\dist;ui\dist" --hidden-import uvicorn.loops.asyncio --hidden-import uvicorn.protocols.http.h11_impl --hidden-import uvicorn.lifespan.off desktop.py
    if ($LASTEXITCODE -ne 0) {throw 'PyInstaller failed'}
} finally {
    $env:Path=$oldPath
    $env:PYINSTALLER_CONFIG_DIR=$oldConfig
    Pop-Location
}

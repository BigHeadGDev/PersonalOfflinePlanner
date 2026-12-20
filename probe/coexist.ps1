# Run a separate, empty reference process. Never open the existing planner profile.
param([Parameter(Mandatory)][string]$ReferenceExe)
$ErrorActionPreference = "Stop"
$reference = (Resolve-Path -LiteralPath $ReferenceExe).Path
$root = (Resolve-Path -LiteralPath "$PSScriptRoot\..").Path
$lab = Join-Path $root (".lab\side-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $lab | Out-Null
$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$listener.Start()
$port = $listener.LocalEndpoint.Port
$listener.Stop()
$settings = [Diagnostics.ProcessStartInfo]::new($reference)
$settings.UseShellExecute=$false
$settings.WorkingDirectory=$lab
$settings.WindowStyle='Hidden'
$settings.EnvironmentVariables['PLANNER_HOME']=$lab
$settings.EnvironmentVariables['PLANNER_PORT']="$port"
$settings.EnvironmentVariables['PLANNER_EXIT_ON_CLOSE']='1'
$settings.EnvironmentVariables['TEMP']=$lab
$settings.EnvironmentVariables['TMP']=$lab
$pp = [Diagnostics.Process]::Start($settings)
try {
    for($i=0; $i -lt 100; $i++) {
        Start-Sleep -Milliseconds 200
        $pp.Refresh()
        if ($pp.HasExited) { throw "Reference launch failed" }
        if ((Test-Path -LiteralPath "$lab\WebView2\EBWebView") -and (Test-Path -LiteralPath "$lab\planner.sqlite3")) {break}
    }
    if(!(Test-Path -LiteralPath "$lab\planner.sqlite3")) {throw "Missing temporary DB"}
    $env:POP_PROBE_DIR="$lab\POP"
    $probe = Start-Process -FilePath "$root\.lab\bin\POP-A05\POP-A05.exe" -WorkingDirectory $lab -WindowStyle Hidden -PassThru
    if(!$probe.WaitForExit(90000)) {throw "Probe timeout"}
    $test = Get-Content -Raw -LiteralPath "$lab\POP\result.json" | ConvertFrom-Json
    $pp.Refresh()
    $conn = [Net.Sockets.TcpClient]::new()
    try {
        $conn.Connect('127.0.0.1',$port)
        [pscustomobject]@{ReferenceIsolated=$true; RefAlive=(!$pp.HasExited); RefPort=$port; RefConnect=$conn.Connected; PopPort=$test.port; Pop=$test.test; PopExit=$probe.ExitCode; PopServerStopped=$test.server_stopped; PopSecond=$test.second_activation}
    } finally {$conn.Dispose()}
} finally {
    $pp.Refresh()
    if (!$pp.HasExited) {
        & "$root\.lab\venv\Scripts\python.exe" "$PSScriptRoot\close_test.py" $pp.Id $lab
        if ($LASTEXITCODE -ne 0) {throw "Check isolated test PID $($pp.Id) in $lab"}
    }
}

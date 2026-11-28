# Clear any stuck process on port 8000
$conns = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
if ($conns) {
    foreach ($c in $conns) {
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}

# Start uvicorn detached via WMI so it persists independently of the agent session
$cmd = '"c:\Users\Welcome\Desktop\AI Smart timetable management\venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000'
$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = $cmd
    CurrentDirectory = 'c:\Users\Welcome\Desktop\AI Smart timetable management'
}
Write-Output "Spawned Process ID: $($res.ProcessId), Status: $($res.ReturnValue)"

Start-Sleep -Seconds 3
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | Select-Object LocalAddress,LocalPort,State,OwningProcess

param(
    [Parameter(Position = 0)]
    [ValidateSet("dash", "phone", "replay", "test", "watch", "build", "flash", "com", "help")]
    [string]$Action = "help",
    [string]$Port = "COM7",
    [string]$HostIp = "192.168.137.1"
)

$Root = $PSScriptRoot
$IdfProfile = "C:\Espressif\tools\Microsoft.v6.0.PowerShell_profile.ps1"

switch ($Action) {
    "dash" {
        python "$Root\dashboard\dashboard.py"
    }
    "phone" {
        python "$Root\dashboard\dashboard.py" --lan
    }
    "replay" {
        python "$Root\dashboard\dashboard.py" --no-mqtt --load "$Root\logs\room-5200x2400.jsonl"
    }
    "test" {
        python -m unittest discover -s "$Root\dashboard" -v
    }
    "watch" {
        python -c @"
import datetime, paho.mqtt.client as mqtt
c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='robot-watch')
def on_connect(cl, ud, fl, rc, pr=None):
    print(f'Connected to $HostIp:1883 ({rc}) - watching robot/# (Ctrl+C to stop)', flush=True)
    cl.subscribe('robot/#', qos=1)
def on_message(cl, ud, msg):
    t = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
    r = 'R' if msg.retain else '-'
    print(f'{t} [{r}] {msg.topic:24s} {msg.payload.decode(errors="replace")}', flush=True)
c.on_connect = on_connect
c.on_message = on_message
c.connect('$HostIp', 1883, keepalive=30)
c.loop_forever()
"@
    }
    "build" {
        . $IdfProfile *> $null
        idf.py -C "$Root\robot_node" build
    }
    "flash" {
        . $IdfProfile *> $null
        idf.py -C "$Root\robot_node" -p $Port flash
    }
    "com" {
        Write-Host "=== Serial Ports ==="
        Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match '\(COM\d+\)' } | Select-Object -ExpandProperty Name
        Write-Host "`n=== Mosquitto ==="
        $m = Get-Process mosquitto -ErrorAction SilentlyContinue
        if ($m) { Write-Host "Running (PID $($m.Id))" } else { Write-Host "NOT RUNNING" }
    }
    default {
        Write-Host @"
Group 3 Robot Shortcuts (.\robot.ps1 <command>):

  .\robot.ps1 dash      Start laptop dashboard (auto-connects to 192.168.137.1)
  .\robot.ps1 phone     Start dashboard with phone remote (--lan)
  .\robot.ps1 replay    Replay recorded room map without broker (OPT-5)
  .\robot.ps1 watch     Watch live MQTT traffic on robot/#
  .\robot.ps1 test      Run dashboard unit tests
  .\robot.ps1 build     Build ESP32 robot_node firmware (ESP-IDF v6.0)
  .\robot.ps1 flash     Build & flash robot_node to COM7 (or -Port COMx)
  .\robot.ps1 com       Show ESP32 COM port & Mosquitto status
"@
    }
}

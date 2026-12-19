#!/usr/bin/env pwsh
<#
.SYNOPSIS
  Reliable Windows startup for the PocketPro:NYL Docker stack.

.DESCRIPTION
  - Frontend publishes on 0.0.0.0 so a phone on the same WiFi can open
    the printed phone link; backend/Chroma stay on 127.0.0.1 only
  - Staged compose up: chroma -> backend -> frontend
  - Verifies HTTP from the Windows host and retries on Docker port-forward glitches

.EXAMPLE
  .\start-windows.ps1
  .\start-windows.ps1 -Build
  .\start-windows.ps1 -Recreate
#>
param(
    [switch]$Build,
    [switch]$Recreate,
    [switch]$OpenBrowser,
    [switch]$Test,
    [switch]$Reset,
    [int]$MaxPortWaitSec = 120
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Write-Step([string]$Message) {
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Write-Monitor([string]$Level, [string]$Message) {
    $timestamp = Get-Date -Format "HH:mm:ss"
    $color = switch ($Level) {
        "INFO" { "Cyan" }
        "SUCCESS" { "Green" }
        "WARNING" { "Yellow" }
        "ERROR" { "Red" }
        default { "White" }
    }
    Write-Host "[$timestamp] [$Level] $Message" -ForegroundColor $color
    "[$timestamp] [$Level] $Message" | Out-File -FilePath $script:MonitorLog -Append
}

function Read-DotEnvValue([string]$Name, [string]$Default) {
    $envPath = Join-Path $PSScriptRoot ".env"
    if (-not (Test-Path $envPath)) { return $Default }
    foreach ($line in Get-Content $envPath) {
        if ($line -match "^\s*$([regex]::Escape($Name))\s*=\s*(.+?)\s*$") {
            return $Matches[1].Trim().Trim('"').Trim("'")
        }
    }
    return $Default
}

# PocketPro port standard: bind-test every candidate, busy bumps +1
# with a plain message, chosen ports are reserved so services never
# collide, and nothing else is ever stopped to free a port.
$script:ReservedPorts = @()
function Resolve-FreePort([string]$PlainName, [int]$Preferred) {
    $port = $Preferred
    for ($try = 0; $try -lt 20 -and $port -le 65535; $try++) {
        if ($script:ReservedPorts -notcontains $port) {
            $listener = $null
            try {
                $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Any, $port)
                $listener.Start()
                $listener.Stop()
                if ($port -ne $Preferred) {
                    Write-Host "Port $Preferred is busy - another app is using it, so PocketProNYGames will use $port for the $PlainName instead. Nothing else was stopped." -ForegroundColor Yellow
                }
                $script:ReservedPorts += $port
                return $port
            } catch {
                if ($listener) { try { $listener.Stop() } catch {} }
            }
        }
        $port++
    }
    throw "PocketProNYGames could not start: ports $Preferred and the next 19 are all busy, so there is no free $PlainName port nearby. Nothing else was stopped."
}
function Read-PresetPort([string[]]$Names, [int]$Default) {
    foreach ($name in $Names) {
        $value = [Environment]::GetEnvironmentVariable($name)
        if ([string]::IsNullOrWhiteSpace($value)) { $value = Read-DotEnvValue $name "" }
        if (-not [string]::IsNullOrWhiteSpace($value)) {
            $parsed = 0
            if (-not [int]::TryParse($value, [ref]$parsed) -or $parsed -lt 1 -or $parsed -gt 65535) {
                throw "PocketProNYGames could not start: the port you set for $name ('$value') is not a port number between 1 and 65535. Fix it or unset it, then start again."
            }
            return $parsed
        }
    }
    return $Default
}

# WiFi / LAN address for the phone link. Best-effort, never fatal:
# loopback, APIPA (169.254.x.x), CGNAT/Tailscale (100.64-127.x.x) and
# virtual adapters (WSL, Hyper-V, Docker, VMware, VPN...) are ignored;
# WiFi wins over Ethernet. POCKETPRONYGAMES_LAN_IP overrides detection.
function Test-LanIpUsable([string]$Ip) {
    $parts = $Ip -split '\.'
    if ($parts.Count -ne 4) { return $false }
    foreach ($part in $parts) {
        $n = 0
        if (-not [int]::TryParse($part, [ref]$n) -or $n -lt 0 -or $n -gt 255) { return $false }
    }
    $o1 = [int]$parts[0]; $o2 = [int]$parts[1]
    if ($o1 -eq 0 -or $o1 -eq 127 -or $o1 -ge 224) { return $false }
    if ($o1 -eq 169 -and $o2 -eq 254) { return $false }
    if ($o1 -eq 100 -and $o2 -ge 64 -and $o2 -le 127) { return $false }
    if ($o1 -eq 192 -and $o2 -eq 0) { return $false }
    return $true
}
function Get-LanIpScore([string]$Ip, [string]$Adapter) {
    if (-not (Test-LanIpUsable $Ip)) { return -1 }
    $a = $Adapter.ToLowerInvariant()
    if ($a -match 'virtual|vmware|virtualbox|hyper-v|vethernet|docker|wsl|loopback|bluetooth|tunnel|tailscale|zerotier|hamachi|pseudo|teredo|isatap|vpn') { return -1 }
    $parts = $Ip -split '\.'
    $o1 = [int]$parts[0]; $o2 = [int]$parts[1]
    $score = 10
    if ($o1 -eq 192 -and $o2 -eq 168) { $score = 100 }
    elseif ($o1 -eq 10) { $score = 90 }
    elseif ($o1 -eq 172 -and $o2 -ge 16 -and $o2 -le 31) { $score = 80 }
    if ($a -match 'wi-fi|wifi|wireless|wlan') { $score += 30 }
    elseif ($a -match 'ethernet') { $score += 20 }
    return $score
}
function Get-LanIp {
    try {
        $override = [Environment]::GetEnvironmentVariable("POCKETPRONYGAMES_LAN_IP")
        if ([string]::IsNullOrWhiteSpace($override)) { $override = Read-DotEnvValue "POCKETPRONYGAMES_LAN_IP" "" }
        if (-not [string]::IsNullOrWhiteSpace($override) -and (Test-LanIpUsable $override.Trim())) {
            return $override.Trim()
        }
        $best = ""; $bestScore = -1
        foreach ($addr in (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop)) {
            $score = Get-LanIpScore $addr.IPAddress $addr.InterfaceAlias
            if ($score -gt $bestScore) { $bestScore = $score; $best = $addr.IPAddress }
        }
        if ($bestScore -ge 0) { return $best }
    } catch { }
    try {
        $best = ""; $bestScore = -1; $adapter = ""
        foreach ($line in (ipconfig)) {
            if ($line -match '^\S.*adapter.*:\s*$') { $adapter = $line }
            elseif ($line -match 'IPv4 Address[^:]*:\s*([0-9.]+)') {
                $score = Get-LanIpScore $Matches[1] $adapter
                if ($score -gt $bestScore) { $bestScore = $score; $best = $Matches[1] }
            }
        }
        if ($bestScore -ge 0) { return $best }
    } catch { }
    return ""
}
function Write-WifiLink([int]$FrontendPort) {
    if (-not [string]::IsNullOrWhiteSpace($script:LanIp)) {
        Write-Host "  Open on your phone (same WiFi): http://$($script:LanIp):$FrontendPort" -ForegroundColor Green
        Write-Host "  Anyone on the same WiFi can open that link too - only use it on a network you trust." -ForegroundColor Gray
    } else {
        Write-Host "  Open on your phone (same WiFi): could not find your WiFi address - use the localhost link on this computer" -ForegroundColor Yellow
    }
}

function Wait-DockerDaemon([int]$MaxSeconds = 180) {
    Write-Step "Waiting for Docker Desktop"
    $elapsed = 0
    while ($elapsed -lt $MaxSeconds) {
        docker info 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  Docker ready (${elapsed}s)" -ForegroundColor Green
            return $true
        }
        if ($elapsed -eq 30) {
            Write-Host "  Starting Docker Desktop..." -ForegroundColor Yellow
            Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe" -ErrorAction SilentlyContinue
        }
        Start-Sleep -Seconds 5
        $elapsed += 5
    }
    throw "Docker daemon not reachable after ${MaxSeconds}s. Open Docker Desktop manually."
}

function Test-OfflineClientMode {
    $registry = Read-DotEnvValue "POCKETPRO_NYL_REGISTRY" ""
    $version = Read-DotEnvValue "POCKETPRO_NYL_VERSION" ""
    if ($registry -eq "pocketpro-nyl-local" -and -not [string]::IsNullOrWhiteSpace($version)) {
        return $true
    }
    $buildLocal = Read-DotEnvValue "BUILD_LOCAL" ""
    return ($buildLocal -eq "0" -and -not [string]::IsNullOrWhiteSpace($registry) -and -not [string]::IsNullOrWhiteSpace($version))
}

function Invoke-Compose([string[]]$ComposeArgs) {
    # Docker Compose logs progress to stderr; with $ErrorActionPreference=Stop that becomes a terminating error.
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $allArgs = $script:ComposeFileArgs + $ComposeArgs
        $output = & docker compose @allArgs 2>&1
        foreach ($line in $output) {
            if ($line -is [System.Management.Automation.ErrorRecord]) {
                Write-Host $line.ToString()
            } else {
                Write-Host $line
            }
        }
        if ($LASTEXITCODE -ne 0) {
            throw "docker compose failed ($LASTEXITCODE): $($allArgs -join ' ')"
        }
    } finally {
        $ErrorActionPreference = $prevEap
    }
}

function Repair-PortForwarding {
    Write-Step "Repairing Docker port forwarding (Windows)"
    Invoke-Compose @("restart", "backend", "frontend")
    Start-Sleep -Seconds 12
    Invoke-Compose @("up", "-d", "--force-recreate", "frontend")
    Start-Sleep -Seconds 10
}

$script:MonitorLog = "startup_monitor_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
$script:ComposeFileArgs = @()
$offlineClientMode = Test-OfflineClientMode

if ($Test) {
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "REGRESSION TEST MONITORING ENABLED" -ForegroundColor Cyan
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "Monitor log: $script:MonitorLog"
    "=== REGRESSION TEST MONITORING LOG ===" | Out-File -FilePath $script:MonitorLog
    "Timestamp: $(Get-Date)" | Out-File -FilePath $script:MonitorLog -Append
    "Command: start-windows.ps1 -Reset -Build -Test" | Out-File -FilePath $script:MonitorLog -Append
    "========================================" | Out-File -FilePath $script:MonitorLog -Append
    "" | Out-File -FilePath $script:MonitorLog -Append
}
if ($offlineClientMode) {
    $script:ComposeFileArgs = @(
        "-f", "docker-compose.distribution.yml",
        "-f", "docker-compose.distribution.offline.yml",
        "-f", "docker-compose.direct.yml"
    )
    if ($Build) {
        Write-Host "Offline client mode: using pre-loaded images (skipping build)" -ForegroundColor Yellow
        $Build = $false
    }
}

$bindHost = Read-DotEnvValue "DOCKER_BIND_HOST" "127.0.0.1"
if ([string]::IsNullOrWhiteSpace($bindHost)) { $bindHost = "127.0.0.1" }
# Presets (checked below, busy bumps +1); defaults match docker-compose.yml.
$frontendPreferred = Read-PresetPort @("FRONTEND_PORT", "FRONTEND_HOST_PORT") 3002
$backendPreferred = Read-PresetPort @("BACKEND_PORT", "BACKEND_HOST_PORT") 5002
$chromaPreferred = Read-PresetPort @("CHROMA_PORT", "CHROMA_HOST_PORT") 8001

Write-Host "PocketProNYGames Windows Start" -ForegroundColor White
if ($offlineClientMode) {
    Write-Host "  mode      : offline (pre-built images)" -ForegroundColor Cyan
}
Write-Host "  bind host : $bindHost"

. (Join-Path $PSScriptRoot "scripts\Wait-PocketProNYLPorts.ps1")

if ($Test) { Write-Monitor "INFO" "Starting Docker environment check..." }
Wait-DockerDaemon | Out-Null
if ($Test) { Write-Monitor "SUCCESS" "Docker daemon responsive" }

if ($Reset) {
    Write-Step "Performing full reset and rebuild"
    if ($Test) { Write-Monitor "INFO" "Stopping and removing containers, networks, and volumes..." }
    Invoke-Compose @("down", "-v")
    # No global prune: reset wipes only this app, never another app.
    if ($Test) { Write-Monitor "SUCCESS" "Cleanup completed" }
}

if ($Recreate) {
    Write-Step "Recreating stack"
    if ($Test) { Write-Monitor "INFO" "Recreating stack..." }
    Invoke-Compose @("down", "--timeout", "15")
    Start-Sleep -Seconds 2
    if ($Test) { Write-Monitor "SUCCESS" "Stack recreated" }
}

if (-not $Reset -and -not $Recreate) {
    # Stop only this app's own stack (saved data kept) so its old
    # containers do not look like a foreign app holding the ports.
    Invoke-Compose @("down", "--remove-orphans")
}
$frontendPort = Resolve-FreePort "web page" $frontendPreferred
$backendPort = Resolve-FreePort "app data" $backendPreferred
$chromaPort = Resolve-FreePort "saved data" $chromaPreferred
$env:FRONTEND_PORT = "$frontendPort"; $env:FRONTEND_HOST_PORT = "$frontendPort"
$env:BACKEND_PORT = "$backendPort"; $env:BACKEND_HOST_PORT = "$backendPort"
$env:CHROMA_PORT = "$chromaPort"; $env:CHROMA_HOST_PORT = "$chromaPort"
Write-Host "  ports     : frontend=$frontendPort backend=$backendPort chroma=$chromaPort"
Write-Host "  app URL   : http://${bindHost}:${frontendPort}/" -ForegroundColor Green
$script:LanIp = Get-LanIp
if (-not [string]::IsNullOrWhiteSpace($script:LanIp)) { $env:POCKETPRONYGAMES_LAN_IP = $script:LanIp }

if ($Build) {
    Write-Step "Building images"
    if ($Test) { Write-Monitor "INFO" "Starting Docker image build..." }
    $buildStart = Get-Date
    $env:DOCKER_BUILDKIT = "0"
    $env:COMPOSE_DOCKER_CLI_BUILD = "0"
    Invoke-Compose @("build")
    $buildDuration = ((Get-Date) - $buildStart).TotalSeconds
    if ($Test) { Write-Monitor "SUCCESS" "Build completed in $([int]$buildDuration)s" }
}

Write-Step "Starting services (staged)"
if ($Test) { Write-Monitor "INFO" "Starting Chroma service..." }
$chromaStart = Get-Date
Invoke-Compose @("up", "-d", "--force-recreate", "chroma")
Start-Sleep -Seconds 8
$chromaDuration = ((Get-Date) - $chromaStart).TotalSeconds
if ($Test) { Write-Monitor "SUCCESS" "Chroma started in $([int]$chromaDuration)s" }

if ($Test) { Write-Monitor "INFO" "Starting Backend service..." }
$backendStart = Get-Date
Invoke-Compose @("up", "-d", "--force-recreate", "backend")
Start-Sleep -Seconds 15
$backendDuration = ((Get-Date) - $backendStart).TotalSeconds
if ($Test) { Write-Monitor "SUCCESS" "Backend started in $([int]$backendDuration)s" }

if ($Test) { Write-Monitor "INFO" "Starting Frontend service..." }
$frontendStart = Get-Date
Invoke-Compose @("up", "-d", "--force-recreate", "frontend")
$frontendDuration = ((Get-Date) - $frontendStart).TotalSeconds
if ($Test) { Write-Monitor "SUCCESS" "Frontend started in $([int]$frontendDuration)s" }

Write-Step "Verifying host connectivity"
if ($Test) { Write-Monitor "INFO" "Verifying host connectivity..." }
$result = Wait-PocketProNYLPorts -FrontendPort $frontendPort -BackendPort $backendPort -BindHost $bindHost -MaxWaitSec $MaxPortWaitSec
if ($Test) { Write-Monitor "SUCCESS" "Host connectivity verified" }

if (-not $result.Ok) {
    if ($Test) { Write-Monitor "WARNING" "Port forwarding issues detected, attempting repair..." }
    Repair-PortForwarding
    $result = Wait-PocketProNYLPorts -FrontendPort $frontendPort -BackendPort $backendPort -BindHost $bindHost -MaxWaitSec 60
    if ($result.Ok) {
        if ($Test) { Write-Monitor "SUCCESS" "Port forwarding repair successful" }
    }
}

if (-not $result.Ok) {
    if ($Test) { Write-Monitor "ERROR" "Port forwarding still failing from Windows" }
    Write-Host "`nPort forwarding still failing from Windows." -ForegroundColor Red
    Write-Host "Try:" -ForegroundColor Yellow
    Write-Host "  1. Restart Docker Desktop (tray icon -> Restart)"
    Write-Host "  2. Re-run: .\start-windows.ps1 -Recreate"
    Write-Host "  3. Open: http://${bindHost}:${frontendPort}/  (not localhost if IPv6 conflicts)"
    Invoke-Compose @("ps")
    exit 1
}

# NEW STEP: Trigger startup init after host connectivity is verified
if ($Test) { Write-Monitor "INFO" "Triggering backend startup initialization..." }
$backendUrl = "http://${bindHost}:${backendPort}"
$forcePayload = if ($Build) { '{"force": true}' } else { '{"force": false}' }
$message = if ($Build) { "Triggering backend startup with FULL DATA REFRESH (force=true)..." } else { "Triggering backend startup initialization..." }
Write-Host "==> $message" -ForegroundColor Cyan

try {
    $httpCode = Invoke-WebRequest -Uri "${backendUrl}/api/startup_init" -Method POST -ContentType "application/json" -Body $forcePayload -UseBasicParsing -TimeoutSec 15 -ErrorAction Stop | Select-Object -ExpandProperty StatusCode
    if ($httpCode -ge 200 -and $httpCode -lt 300) {
        Write-Host "  ✓ Backend startup init triggered successfully (HTTP $httpCode)" -ForegroundColor Green
        if ($Test) { Write-Monitor "SUCCESS" "Backend startup init triggered (HTTP $httpCode)" }
    } else {
        Write-Host "  ✗ Failed to trigger backend startup init (HTTP $httpCode)" -ForegroundColor Yellow
        if ($Test) { Write-Monitor "WARNING" "Backend startup init failed (HTTP $httpCode)" }
    }
} catch {
    Write-Host "  ✗ Failed to trigger backend startup init: $($_.Exception.Message)" -ForegroundColor Yellow
    if ($Test) { Write-Monitor "WARNING" "Backend startup init failed: $($_.Exception.Message)" }
}

Write-Step "Stack healthy"
Invoke-Compose @("ps")
Write-Host "`nApp ready: $($result.FrontendUrl)" -ForegroundColor Green
Write-WifiLink $frontendPort
Write-Host "Use http://${bindHost}:${frontendPort}/ (not localhost) if you see timeouts on Windows." -ForegroundColor Gray

if ($Test) {
    Write-Monitor "SUCCESS" "Startup completed successfully"
    Write-Host "`n========================================" -ForegroundColor Cyan
    Write-Host "STARTUP MONITORING COMPLETE" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "Monitor log saved to: $script:MonitorLog"
    
    Write-Host "`n==> Running production regression tests..." -ForegroundColor Cyan
    $timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
    $reportFile = "regression_test_report_${timestamp}.txt"
    
    Write-Monitor "INFO" "Running production test suite..."
    & "$PSScriptRoot\production_test.ps1" -WriteFile -Verbose 2>&1 | Tee-Object -FilePath $reportFile
    
    Write-Host "`n==> Regression test report saved to: $reportFile" -ForegroundColor Cyan
    Write-Monitor "SUCCESS" "Regression testing complete"
}

if ($OpenBrowser) {
    Start-Process $result.FrontendUrl
}

exit 0
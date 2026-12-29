param(
    [string]$PortName,
    [ValidateSet("console", "safe", "reboot")]
    [string]$Action = "console"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# Auto-detect USB Serial Device if no COM port was passed
if (-not $PortName) {
    $devices = @(Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match 'USB Serial Device.*\((COM\d+)\)' })

    if ($devices.Count -eq 0) {
        Write-Host "No USB Serial Device found." -ForegroundColor Red
        exit 1
    }
    elseif ($devices.Count -eq 1) {
        $null = $devices[0].Name -match '\((COM\d+)\)'
        $PortName = $Matches[1]
        Write-Host "Auto-detected: $($devices[0].Name)" -ForegroundColor Cyan
    }
    else {
        Write-Host "Multiple USB Serial Devices found:" -ForegroundColor Yellow
        for ($i = 0; $i -lt $devices.Count; $i++) {
            Write-Host "  [$i] $($devices[$i].Name)"
        }
        $choice = Read-Host "Select device number (default 0)"
        if ([string]::IsNullOrWhiteSpace($choice)) { $choice = 0 }
        $idx = [int]$choice
        if ($idx -lt 0 -or $idx -ge $devices.Count) {
            Write-Host "Invalid selection." -ForegroundColor Red
            exit 1
        }
        $null = $devices[$idx].Name -match '\((COM\d+)\)'
        $PortName = $Matches[1]
    }
}

$port = [System.IO.Ports.SerialPort]::new(
    $PortName, 115200, "None", 8, "One"
)

$port.Encoding = [System.Text.Encoding]::UTF8
$port.ReadTimeout = 50
$port.DtrEnable = $true
$port.RtsEnable = $true

try {
    $port.Open()
}
catch {
    Write-Host "Failed to open $($PortName): $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

# Stays 1 unless the action succeeds or the user quits, so the .bat files can tell
$exitCode = 1

# Automated Safe Mode or Reboot
if ($Action -ne "console") {
    try {
        # Interrupt main.py and enter REPL
        $port.Write("$([char]3)$([char]3)")
        Start-Sleep -Milliseconds 300
        $port.Write("`r")
        Start-Sleep -Milliseconds 200

        if ($Action -eq "safe") {
            Write-Host "Rebooting $PortName into Safe Mode..." -ForegroundColor Yellow
            $port.Write("import microcontroller; microcontroller.on_next_reset(microcontroller.RunMode.SAFE_MODE); microcontroller.reset()`r")
        }
        elseif ($Action -eq "reboot") {
            Write-Host "Rebooting $PortName..." -ForegroundColor Yellow
            $port.Write("import microcontroller; microcontroller.reset()`r")
        }

        Start-Sleep -Milliseconds 300
        Write-Host "Done." -ForegroundColor Green
        $exitCode = 0
    }
    catch {
        Write-Host "Failed to send the command: $($_.Exception.Message)" -ForegroundColor Red
    }
    finally {
        if ($port.IsOpen) { $port.Close() }
        $port.Dispose()
    }
    exit $exitCode
}

Write-Host "Connected to $PortName (Ctrl+C = REPL interrupt, Ctrl+D = soft reboot, Ctrl+Q = exit)" -ForegroundColor Green
[Console]::TreatControlCAsInput = $true

try {
    while ($true) {
        if ($port.BytesToRead -gt 0) {
            try {
                Write-Host -NoNewline $port.ReadExisting()
            }
            catch {
                Write-Host "`nSerial read error: $($_.Exception.Message)" -ForegroundColor Red
                break
            }
        }

        if ([Console]::KeyAvailable) {
            $key = [Console]::ReadKey($true)

            if (($key.Modifiers -band [ConsoleModifiers]::Control) -and $key.Key -eq "Q") {
                Write-Host "`nDisconnected." -ForegroundColor Yellow
                $exitCode = 0
                break
            }

            try {
                if ($key.Key -eq "Enter") {
                    $port.Write("`r")
                }
                elseif ($key.Key -eq "Backspace") {
                    $port.Write([char]8)
                }
                elseif ($key.KeyChar -ne [char]0) {
                    $port.Write($key.KeyChar)
                }
            }
            catch {
                Write-Host "`nSerial write error: $($_.Exception.Message)" -ForegroundColor Red
                break
            }
        }

        Start-Sleep -Milliseconds 10
    }
}
finally {
    [Console]::TreatControlCAsInput = $false
    if ($port.IsOpen) { $port.Close() }
    $port.Dispose()
}
exit $exitCode
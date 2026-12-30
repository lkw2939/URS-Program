param(
    [ValidateSet('Install','Repair','Register','Start','Stop','Status')][string]$Action='Install',
    [string]$AppRoot=(Join-Path $env:LOCALAPPDATA 'URS-Program'),
    [string]$HostRoot=(Join-Path $env:LOCALAPPDATA 'URS-Host'),
    [string]$OwnerSid=([Security.Principal.WindowsIdentity]::GetCurrent().User.Value)
)
$ErrorActionPreference='Stop'
$TaskName='URS-Web-8795'
$Description="URS unattended LocalService host v1; owner=$OwnerSid"
$AppRoot=[IO.Path]::GetFullPath($AppRoot)
$HostRoot=[IO.Path]::GetFullPath($HostRoot)
$Control=Join-Path $HostRoot 'runtime'
$Marker=Join-Path $HostRoot 'owner.json'
$Python=Join-Path $AppRoot '.venv\Scripts\python.exe'
$PythonW=Join-Path $AppRoot '.venv\Scripts\pythonw.exe'
$Helper=Join-Path $HostRoot 'windows_always_on.py'
$ExpectedArguments='"'+$Helper+'" --root "'+$AppRoot+'" --control "'+$Control+'" --port 8795'
$Identity=[Security.Principal.WindowsIdentity]::GetCurrent()
$Admin=New-Object Security.Principal.WindowsPrincipal($Identity)
if(-not $Admin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
    # Elevate the installer only. The web task itself remains limited LocalService.
    $arguments='-NoProfile -ExecutionPolicy Bypass -File "'+$PSCommandPath+'" -Action '+$Action+' -AppRoot "'+$AppRoot+'" -HostRoot "'+$HostRoot+'" -OwnerSid "'+$OwnerSid+'"'
    $process=Start-Process -FilePath 'powershell.exe' -ArgumentList $arguments -Verb RunAs -Wait -PassThru
    exit $process.ExitCode
}
Add-Type -AssemblyName System.Windows.Forms
function Show-Info([string]$message){[void][Windows.Forms.MessageBox]::Show($message,'URS 자동 실행')}
function Read-Owner {
    if(-not(Test-Path -LiteralPath $Marker)){throw 'URS 자동 실행 설치 기록이 없습니다. 먼저 Install을 실행하세요.'}
    $record=Get-Content -LiteralPath $Marker -Raw | ConvertFrom-Json
    if($record.OwnerSid -ne $OwnerSid -or $record.AppRoot -ne $AppRoot){throw '다른 설치의 자동 실행 폴더입니다. 기존 자료를 변경하지 않았습니다.'}
}
function Read-Task {
    $task=Get-ScheduledTask -TaskPath '\' -TaskName $TaskName -ErrorAction SilentlyContinue
    if($task -and ($task.Description -ne $Description -or $task.Actions.Execute -ne $PythonW -or $task.Actions.Arguments -ne $ExpectedArguments)){throw '같은 이름의 다른 작업이 있습니다. 변경하거나 종료하지 않았습니다.'}
    return $task
}
function Grant-Service([string]$path,[string]$rights){
    & icacls.exe $path /grant ('*S-1-5-19:(OI)(CI)'+$rights) /T /C /Q | Out-Null
    if($LASTEXITCODE -ne 0){throw ('서비스 계정의 폴더 권한을 설정하지 못했습니다: '+$path)}
}
function Grant-ParentMetadata([string[]]$paths){
    # Node realpath/lstat opens every ancestor, not just the executable directory.
    # Exact directories only: no inheritance, recursion, list/read data or write.
    $seen=[Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach($path in $paths){
        $ancestor=[IO.Directory]::GetParent([IO.Path]::GetFullPath($path))
        while($ancestor -and $ancestor.Parent){
            if($seen.Add($ancestor.FullName)){
                & icacls.exe $ancestor.FullName /grant '*S-1-5-19:(RA,REA,X,S)' /Q | Out-Null
                if($LASTEXITCODE -ne 0){throw ('상위 폴더의 경로 확인 권한 설정 실패: '+$ancestor.FullName)}
            }
            $ancestor=$ancestor.Parent
        }
    }
}
function Enable-RegisteredHost {
    $stopMarker=Join-Path $Control 'stop.requested'
    if(Test-Path -LiteralPath $stopMarker){Remove-Item -LiteralPath $stopMarker -ErrorAction Stop}
    Enable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
}
function Register-HostTask {
    $arguments=$ExpectedArguments
    $run=New-ScheduledTaskAction -Execute $PythonW -Argument $arguments -WorkingDirectory $AppRoot
    $trigger=New-ScheduledTaskTrigger -AtStartup;$trigger.Delay='PT20S'
    $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $principal=New-ScheduledTaskPrincipal -UserId 'S-1-5-19' -LogonType ServiceAccount -RunLevel Limited
    $definition=New-ScheduledTask -Action $run -Trigger $trigger -Settings $settings -Principal $principal -Description $Description
    Register-ScheduledTask -TaskPath '\' -TaskName $TaskName -InputObject $definition -Force | Out-Null
    $registered=Read-Task
    if(-not $registered -or $registered.Principal.LogonType -ne 'ServiceAccount' -or [Xml.XmlConvert]::ToTimeSpan($registered.Settings.ExecutionTimeLimit) -ne [TimeSpan]::Zero){throw '자동 실행 등록값을 확인하지 못했습니다. 완료로 표시하지 않습니다.'}
    $runSid=$registered.Principal.UserId
    if($runSid -notlike 'S-1-*'){$runSid=(New-Object Security.Principal.NTAccount($runSid)).Translate([Security.Principal.SecurityIdentifier]).Value}
    if($runSid -ne 'S-1-5-19' -or $registered.Principal.RunLevel -ne 'Limited'){throw '제한된 LocalService 계정으로 등록되지 않았습니다.'}
    return $registered
}
function Show-Status {
    $task=Read-Task
    $statusFile=Join-Path $Control 'status.json'
    if(Test-Path -LiteralPath $statusFile){
        $status=Get-Content -LiteralPath $statusFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $status | Select-Object phase,port,updated | Format-List | Out-Host
        if($task -and $task.State -eq 'Running' -and $status.phase -eq 'ready'){
            try{
                $response=Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8795/' -TimeoutSec 3
                if($response.StatusCode -eq 200 -and $response.Content -match '<title>URS AI REPORT SYSTEM</title>'){return $true}
            }catch{}
        }
    }
    return $false
}
try {
    if(-not(Test-Path -LiteralPath $Python) -or -not(Test-Path -LiteralPath (Join-Path $AppRoot '.runtime\workspace.sqlite'))){throw 'PC용 URS 설치와 데이터 복원을 먼저 완료하세요.'}
    if($Action -in @('Install','Repair','Register')){
        if(-not(Test-Path -LiteralPath $PythonW)){throw '설치된 Python의 pythonw.exe를 찾지 못했습니다.'}
        if(Test-Path -LiteralPath $HostRoot){Read-Owner}else{
            New-Item -ItemType Directory -Path $HostRoot | Out-Null
            @{OwnerSid=$OwnerSid;AppRoot=$AppRoot;Version=1} | ConvertTo-Json | Set-Content -LiteralPath $Marker -Encoding UTF8
        }
        $old=Read-Task
        if($old -and $old.State -eq 'Running' -and $Action -eq 'Register'){
            Enable-RegisteredHost
            Show-Info '이미 소유한 URS 자동 실행 작업이 실행 중입니다. 현재 서버를 유지했습니다. 외부 연결 등록을 계속 진행하세요.'
            exit 0
        }
        if($old -and $old.State -eq 'Running'){
            if($Action -ne 'Repair'){throw '자동 실행 서버가 이미 실행 중입니다. 현재 작업을 보존했습니다. 상태 확인이나 Stop을 먼저 사용하세요.'}
            Disable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
            New-Item -ItemType File -Path (Join-Path $Control 'stop.requested') -Force | Out-Null
            Write-Host '기존 작업이 끝나고 정상 종료될 때까지 기다립니다. 강제로 종료하지 않습니다.'
            while((Read-Task).State -eq 'Running'){Start-Sleep -Seconds 2}
        }
        $source=Join-Path $PSScriptRoot 'windows_always_on.py'
        if(-not(Test-Path -LiteralPath $source)){throw 'windows_always_on.py를 설치 스크립트와 같은 폴더에 내려받아 주세요.'}
        if([IO.Path]::GetFullPath($source) -ne [IO.Path]::GetFullPath($Helper)){Copy-Item -LiteralPath $source -Destination $Helper}
        $controller=Join-Path $HostRoot 'WINDOWS-AUTOSTART.ps1'
        if([IO.Path]::GetFullPath($PSCommandPath) -ne [IO.Path]::GetFullPath($controller)){Copy-Item -LiteralPath $PSCommandPath -Destination $controller}
        New-Item -ItemType Directory -Path $Control -Force | Out-Null
        $temp=Join-Path $Control 'temp';New-Item -ItemType Directory -Path $temp -Force | Out-Null
        $browsers=if($env:PLAYWRIGHT_BROWSERS_PATH -and $env:PLAYWRIGHT_BROWSERS_PATH -ne '0'){$env:PLAYWRIGHT_BROWSERS_PATH}else{Join-Path (Split-Path $AppRoot -Parent) 'ms-playwright'}
        if(-not(Test-Path -LiteralPath $browsers)){throw '설치된 Chromium 폴더를 찾지 못했습니다. PC 설치 도우미를 먼저 완료하세요.'}
        $base=(& $Python -c 'import sys; print(sys.base_prefix)').Trim()
        if($LASTEXITCODE -ne 0 -or -not(Test-Path -LiteralPath $base)){throw '기본 Python 경로를 확인하지 못했습니다.'}
        Write-Host '실행 경로 확인 권한을 보완합니다. 개인 폴더 전체 읽기 권한은 추가하지 않습니다.'
        Grant-ParentMetadata @($base,$AppRoot,$browsers,$HostRoot)
        # No passwords, no administrator web process, no firewall/public port changes.
        Grant-Service $base 'RX'
        Grant-Service $AppRoot 'RX'
        Grant-Service (Join-Path $AppRoot '.runtime') 'M'
        Grant-Service $browsers 'RX'
        Grant-Service $HostRoot 'RX'
        Grant-Service $Control 'M'
        @{PLAYWRIGHT_BROWSERS_PATH=$browsers;TEMP=$temp;TMP=$temp} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Control 'environment.json') -Encoding UTF8
        [void](Register-HostTask)
        if($Action -eq 'Register'){
            Enable-RegisteredHost
            Show-Info '부팅 자동 실행 작업 등록 완료. 현재 켜진 URS는 종료하거나 다시 시작하지 않았습니다. 외부 연결 등록을 계속 진행하세요. 로그인 전 동작은 재부팅 후 확인해야 합니다.'
            exit 0
        }
        if($Action -eq 'Install'){
            # Keep original AC sleep value before an optional, explicitly confirmed change.
            $sleepChoice=[Windows.Forms.MessageBox]::Show('전원 연결 중에는 절전 모드에 들어가지 않도록 바꿀까요? 화면 꺼짐과 배터리 설정은 유지합니다. 절전 중에는 URS 접속이 끊깁니다.','URS 상시 운영',[Windows.Forms.MessageBoxButtons]::YesNo)
            if($sleepChoice -eq [Windows.Forms.DialogResult]::Yes){
                $before=(& powercfg.exe /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE | Out-String)
                $powerRecord=Join-Path $Control 'sleep-before.txt'
                if(-not(Test-Path -LiteralPath $powerRecord)){$before | Set-Content -LiteralPath $powerRecord -Encoding UTF8}
                & powercfg.exe /change standby-timeout-ac 0
                if($LASTEXITCODE -ne 0){throw '작업은 등록했지만 절전 해제는 실패했습니다. Windows 전원 설정을 확인하세요.'}
            }
            Show-Info '부팅 자동 실행을 등록했습니다. 아직 실행 확인 전입니다. 기존에 켜 둔 URS 실행 창은 진행 중인 작업이 없을 때 Ctrl+C로 종료하세요. 그다음 이 안내창의 확인을 누르세요.'
        }else{Write-Host '경로 권한과 호스트 코드 보완 완료. 기존 DB와 절전 설정은 유지했습니다.'}
        $Action='Start'
    }
    Read-Owner
    $task=Read-Task
    if(-not $task){throw 'URS 자동 실행 작업을 찾지 못했습니다.'}
    if($Action -eq 'Stop'){
        # Disable future boots first; the server itself drains accepted writes/jobs.
        Disable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
        New-Item -ItemType File -Path (Join-Path $Control 'stop.requested') -Force | Out-Null
        Show-Info '자동 시작을 해제하고 정상 종료를 요청했습니다. 진행 중인 작업이 끝날 때까지 기다립니다. 다음 부팅에도 꺼진 상태를 유지하며 Start로 다시 켤 수 있습니다.'
    }elseif($Action -eq 'Start'){
        $oldState=Join-Path $Control 'status.json'
        if($task.State -ne 'Running' -and (Test-Path -LiteralPath $oldState)){Remove-Item -LiteralPath $oldState}
        Remove-Item -LiteralPath (Join-Path $Control 'stop.requested') -ErrorAction SilentlyContinue
        Enable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
        Start-ScheduledTask -TaskPath '\' -TaskName $TaskName
        $ready=$false
        for($i=0;$i -lt 20;$i++){
            Start-Sleep -Seconds 2
            # Ready is emitted only after this worker binds, probes Chromium and returns HTTP 200.
            if(Show-Status){$ready=$true;break}
            $stateFile=Join-Path $Control 'status.json'
            if(Test-Path -LiteralPath $stateFile){
                $current=Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
                if($current.phase -eq 'blocked'){Show-Info ('시작 점검 실패로 반복 재시작을 중단했습니다. '+$current.reason+' 로그: '+(Join-Path $Control 'server.log'));exit 1}
            }
        }
        if($ready){Show-Info '자동 실행 서버의 로컬 HTTP 200을 확인했습니다. 이제 창을 닫아도 유지됩니다. 부팅 후 로그인 전 동작은 재부팅 시험으로 확인해야 합니다. 외부 접속 주소는 아직 설정하지 않았습니다.'}
        else{Show-Info ('아직 서버 실행을 확인하지 못했습니다. 성공으로 처리하지 않습니다. 기존 8795 포트 사용 여부와 로그를 확인하세요: '+(Join-Path $Control 'server.log'));exit 1}
    }elseif($Action -eq 'Status'){
        if(Show-Status){Show-Info '로컬 자동 실행 서버 HTTP 200 확인. 부팅 전/외부 접속은 별도 확인이 필요합니다.'}
        else{Show-Info '자동 실행 서버의 로컬 응답을 확인하지 못했습니다. 기존 수동 실행 창의 응답과 구분하세요.';exit 1}
    }
}catch{
    Write-Host $_.Exception.Message -ForegroundColor Red
    Show-Info ('설정을 완료하지 못했습니다: '+$_.Exception.Message)
    exit 1
}

param(
    [ValidateSet('Install','Token','Start','Stop','Status')][string]$Action='Install',
    [string]$AppRoot=(Join-Path $env:LOCALAPPDATA 'URS-Program'),
    [string]$HostRoot=(Join-Path $env:LOCALAPPDATA 'URS-Host'),
    [string]$PublicRoot=(Join-Path $env:ProgramData 'URS-External'),
    [string]$OwnerSid=([Security.Principal.WindowsIdentity]::GetCurrent().User.Value),
    [string]$SourceBase=''
)
$ErrorActionPreference='Stop'
if($SourceBase -and $SourceBase -notmatch '^https://raw\.githubusercontent\.com/lkw2939/URS-Program/[0-9a-f]{40}$'){throw '정확한 URS 소스 버전 주소가 필요합니다.'}
$TaskName='URS-External-8795'
$Description="URS ngrok LocalService v1; owner=$OwnerSid"
$Python=Join-Path $AppRoot '.venv\Scripts\python.exe'
$PythonW=Join-Path $AppRoot '.venv\Scripts\pythonw.exe'
$Helper=Join-Path $PublicRoot 'windows_public_host.py'
$Runtime=Join-Path $PublicRoot 'runtime'
$Config=Join-Path $PublicRoot 'agent.json'
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
$admin=New-Object Security.Principal.WindowsPrincipal($identity)
if(-not $admin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
    $arguments='-NoProfile -ExecutionPolicy Bypass -File "'+$PSCommandPath+'" -Action '+$Action+' -AppRoot "'+$AppRoot+'" -HostRoot "'+$HostRoot+'" -PublicRoot "'+$PublicRoot+'" -OwnerSid "'+$OwnerSid+'"'
    if($SourceBase){$arguments+=' -SourceBase "'+$SourceBase+'"'}
    $process=Start-Process powershell.exe -ArgumentList $arguments -Verb RunAs -Wait -PassThru
    exit $process.ExitCode
}
Add-Type -AssemblyName System.Windows.Forms
function Info([string]$text){[void][Windows.Forms.MessageBox]::Show($text,'URS 외부 HTTPS 연결')}
function Read-Owner {
    $path=Join-Path $PublicRoot 'owner.json'
    if(-not(Test-Path -LiteralPath $path)){throw '외부 연결 설치 기록이 없습니다.'}
    $owner=Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    if($owner.OwnerSid -ne $OwnerSid -or $owner.AppRoot -ne $AppRoot){throw '다른 사용자의 외부 연결 폴더입니다. 변경하지 않았습니다.'}
}
function Read-Task {
    $task=Get-ScheduledTask -TaskPath '\' -TaskName $TaskName -ErrorAction SilentlyContinue
    if($task -and ($task.Description -ne $Description -or $task.Actions.Execute -ne $PythonW -or $task.Actions.Arguments -ne ('"'+$Helper+'" --root "'+$PublicRoot+'"'))){throw '같은 이름의 다른 작업입니다. 변경하지 않았습니다.'}
    return $task
}
function Secret-Dialog {
    $form=New-Object Windows.Forms.Form
    $form.Text='ngrok 토큰 입력 · PC 안에서만 저장';$form.Width=560;$form.Height=290;$form.StartPosition='CenterScreen';$form.TopMost=$true
    $label=New-Object Windows.Forms.Label;$label.Left=20;$label.Top=20;$label.Width=500;$label.Height=65
    $label.Text='ngrok의 Your Authtoken 값을 붙여넣으세요. OpenAI 키나 Windows PIN이 아닙니다. 채팅에 보내지 않습니다. 공식 add-authtoken 명령을 붙여넣어도 값만 읽고 명령은 실행하지 않습니다.'
    $box=New-Object Windows.Forms.TextBox;$box.Left=20;$box.Top=95;$box.Width=500;$box.UseSystemPasswordChar=$true
    $link=New-Object Windows.Forms.LinkLabel;$link.Left=20;$link.Top=135;$link.Width=500;$link.Text='ngrok 토큰 페이지 열기'
    $link.Add_LinkClicked({Start-Process 'https://dashboard.ngrok.com/get-started/your-authtoken'})
    $ok=New-Object Windows.Forms.Button;$ok.Text='PC에 저장';$ok.Left=300;$ok.Top=180;$ok.Width=110;$ok.DialogResult=[Windows.Forms.DialogResult]::OK
    $cancel=New-Object Windows.Forms.Button;$cancel.Text='취소';$cancel.Left=420;$cancel.Top=180;$cancel.Width=100;$cancel.DialogResult=[Windows.Forms.DialogResult]::Cancel
    $form.Controls.AddRange(@($label,$box,$link,$ok,$cancel));$form.AcceptButton=$ok;$form.CancelButton=$cancel
    try{if($form.ShowDialog() -ne [Windows.Forms.DialogResult]::OK){throw '토큰 입력을 취소했습니다.'};return $box.Text}
    finally{$box.Text='';$form.Dispose()}
}
function Core-Task {
    $task=Get-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795' -ErrorAction SilentlyContinue
    if(-not $task -or $task.Description -ne "URS unattended LocalService host v1; owner=$OwnerSid"){throw '이 PC의 URS 자동 실행 등록을 먼저 확인해야 합니다.'}
    return $task
}
function Core-Running {
    $scheduler=New-Object -ComObject 'Schedule.Service';$scheduler.Connect()
    return $scheduler.GetFolder('\').GetTask('URS-Web-8795').GetInstances(0).Count -gt 0
}
function Listener {
    return @(Get-NetTCPConnection -State Listen -LocalPort 8795 -ErrorAction SilentlyContinue).Count -gt 0
}
function Core-HttpsReady {
    try{
        $r=Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8795/' -Headers @{'X-Forwarded-Proto'='https'} -TimeoutSec 3
        return $r.StatusCode -eq 200 -and $r.Headers['Strict-Transport-Security'] -eq 'max-age=31536000'
    }catch{return $false}
}
try{
    if(-not(Test-Path -LiteralPath $Python)){throw 'PC용 URS를 먼저 설치하세요.'}
    if($Action -eq 'Install'){
        if(Test-Path -LiteralPath $PublicRoot){Read-Owner}else{
            New-Item -ItemType Directory -Path $PublicRoot | Out-Null
            # Token files inherit only owner/admin/system/LocalService, never Users/Everyone.
            & icacls.exe $PublicRoot /inheritance:r /grant ('*'+$OwnerSid+':(OI)(CI)F') '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-19:(OI)(CI)RX' /Q | Out-Null
            if($LASTEXITCODE -ne 0){throw '비공개 설정 폴더 권한을 만들지 못했습니다.'}
            @{OwnerSid=$OwnerSid;AppRoot=$AppRoot;Version=1} | ConvertTo-Json | Set-Content (Join-Path $PublicRoot 'owner.json') -Encoding UTF8
        }
        $old=Read-Task
        if($old -and $old.State -eq 'Running'){throw '이미 외부 연결이 실행 중입니다. Status로 주소를 확인하세요.'}
        [void](Core-Task)
        $stage=$PSScriptRoot
        if($SourceBase){
            $stage=Join-Path $env:TEMP ('URS-Public-'+[guid]::NewGuid().ToString('N'))
            New-Item -ItemType Directory -Path $stage | Out-Null
            foreach($pair in @(@('windows_public_host.py','windows_public_host.py'),@('urs/web.py','web.py'),@('static/server-status.js','server-status.js'))){
                Invoke-WebRequest -UseBasicParsing ($SourceBase+'/'+$pair[0]) -OutFile (Join-Path $stage $pair[1])
            }
        }
        $sourceHelper=Join-Path $stage 'windows_public_host.py'
        $sourceWeb=Join-Path $stage 'web.py'
        $sourceStatus=Join-Path $stage 'server-status.js'
        if(-not(Test-Path $sourceWeb)){$sourceWeb=Join-Path $stage 'urs\web.py'}
        if(-not(Test-Path $sourceStatus)){$sourceStatus=Join-Path $stage 'static\server-status.js'}
        foreach($path in @($sourceHelper,$sourceWeb,$sourceStatus)){if(-not(Test-Path -LiteralPath $path)){throw '도우미 파일 3개를 설치 스크립트와 같은 폴더에 내려받아야 합니다.'}}
        # Refuse to replace unknown/local edits or an incompatible installed baseline.
        foreach($pair in @(@($sourceWeb,(Join-Path $AppRoot 'urs\web.py'),'54e5fa384faabd062c1b42277a4153d6cb9d9e64c0d7e2ca4494a0dd82f6fb2a'),@($sourceStatus,(Join-Path $AppRoot 'static\server-status.js'),'2e7d89238c529684625a06987272b3cefcd9a33a487662ae0db6bfb09f83edf5'))){
            $installed=(Get-FileHash -LiteralPath $pair[1] -Algorithm SHA256).Hash.ToLowerInvariant()
            $incoming=(Get-FileHash -LiteralPath $pair[0] -Algorithm SHA256).Hash.ToLowerInvariant()
            if($installed -ne $pair[2] -and $installed -ne $incoming){throw '설치된 코드에 다른 변경이 있어 자동 교체하지 않았습니다. 현재 앱 버전을 먼저 확인해야 합니다.'}
        }
        Write-Host '공식 ngrok Windows 프로그램을 내려받습니다.'
        if(-not(Test-Path (Join-Path $PublicRoot 'ngrok.exe'))){
            $archive=Join-Path $PublicRoot 'agent-download.zip'
            Invoke-WebRequest -UseBasicParsing 'https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-windows-amd64.zip' -OutFile $archive
            Expand-Archive -LiteralPath $archive -DestinationPath $PublicRoot
            Remove-Item -LiteralPath $archive
        }
        $signature=Get-AuthenticodeSignature (Join-Path $PublicRoot 'ngrok.exe')
        if($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'ngrok'){throw '공식 ngrok 실행 파일의 전자서명을 확인하지 못했습니다. 설치를 중단했습니다.'}
        Copy-Item -LiteralPath $sourceHelper -Destination $Helper
        if($PSCommandPath -ne (Join-Path $PublicRoot 'WINDOWS-PUBLIC.ps1')){Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $PublicRoot 'WINDOWS-PUBLIC.ps1')}
        New-Item -ItemType Directory -Path $Runtime -Force | Out-Null
        & icacls.exe $Runtime /grant '*S-1-5-19:(OI)(CI)M' /T /Q | Out-Null
        if($LASTEXITCODE -ne 0){throw '외부 연결 로그 폴더 권한 설정 실패'}
        if(-not(Test-Path -LiteralPath $Config)){
            $token=Secret-Dialog
            try{
                # Token goes through stdin, never a command argument/history/log.
                $token | & $Python $Helper --root $PublicRoot --save-config
                if($LASTEXITCODE -ne 0){throw 'ngrok 토큰 저장 실패. Your Authtoken 값을 확인하세요.'}
            }finally{$token=$null}
        }
        Info '무료 고정 주소는 월 요청 2만 회·전송량 1GB 한도가 있습니다. 한도 초과 시 연결이 막힐 수 있습니다. 다음으로 진행 중인 URS 작업을 기다려 종료한 뒤 HTTPS 로그인 설정과 대기 조회를 보완합니다. 보고서를 다시 생성하지 않습니다.'
        try{
            Disable-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795' | Out-Null
            New-Item -ItemType File -Path (Join-Path $HostRoot 'runtime\stop.requested') -Force | Out-Null
            Write-Host '기존 URS 작업이 끝날 때까지 기다립니다. 강제로 종료하지 않습니다.'
            while(Core-Running){Start-Sleep -Seconds 2}
            if(Listener){Info '수동으로 켜 둔 URS 창이 남아 있습니다. 진행 중인 작업이 없을 때 Ctrl+C로 종료하고 확인을 누르세요.'}
            if(Listener){throw '8795 포트를 사용 중인 창이 남아 있어 변경하지 않았습니다.'}
            $backup=Join-Path $PublicRoot 'code-before-public';New-Item -ItemType Directory -Path $backup -Force | Out-Null
            foreach($pair in @(@($sourceWeb,(Join-Path $AppRoot 'urs\web.py'),'web.py'),@($sourceStatus,(Join-Path $AppRoot 'static\server-status.js'),'server-status.js'))){
                if(-not(Test-Path (Join-Path $backup $pair[2]))){Copy-Item -LiteralPath $pair[1] -Destination (Join-Path $backup $pair[2])}
                Copy-Item -LiteralPath $pair[0] -Destination $pair[1]
            }
        }finally{
            Remove-Item -LiteralPath (Join-Path $HostRoot 'runtime\stop.requested') -ErrorAction SilentlyContinue
            Enable-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795' | Out-Null
            if(-not(Core-Running) -and -not(Listener)){Start-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795'}
        }
        $healthy=$false
        for($i=0;$i -lt 30;$i++){Start-Sleep -Seconds 2;if(Core-HttpsReady){$healthy=$true;break}}
        if(-not $healthy){throw 'HTTPS 로그인 설정을 적용한 PC 서버의 응답을 확인하지 못했습니다. 외부 연결은 시작하지 않았습니다.'}
        $run=New-ScheduledTaskAction -Execute $PythonW -Argument ('"'+$Helper+'" --root "'+$PublicRoot+'"') -WorkingDirectory $PublicRoot
        $trigger=New-ScheduledTaskTrigger -AtStartup;$trigger.Delay='PT40S'
        $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        $principal=New-ScheduledTaskPrincipal -UserId 'S-1-5-19' -LogonType ServiceAccount -RunLevel Limited
        $task=New-ScheduledTask -Action $run -Trigger $trigger -Settings $settings -Principal $principal -Description $Description
        Register-ScheduledTask -TaskPath '\' -TaskName $TaskName -InputObject $task -Force | Out-Null
        $registered=Read-Task
        if(-not $registered -or $registered.Principal.LogonType -ne 'ServiceAccount' -or $registered.Principal.RunLevel -ne 'Limited' -or [Xml.XmlConvert]::ToTimeSpan($registered.Settings.ExecutionTimeLimit) -ne [TimeSpan]::Zero){throw '외부 자동 실행의 제한 계정/시간 설정을 확인하지 못했습니다.'}
        $Action='Start'
    }
    Read-Owner;$task=Read-Task
    if(-not $task){throw '외부 연결 작업이 없습니다. Install을 먼저 실행하세요.'}
    if($Action -eq 'Token'){
        Disable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
        if($task.State -eq 'Running'){Stop-ScheduledTask -TaskPath '\' -TaskName $TaskName}
        $token=Secret-Dialog
        try{$token | & $Python $Helper --root $PublicRoot --save-config;if($LASTEXITCODE -ne 0){throw '새 토큰이 올바르지 않아 기존 설정을 보존했습니다.'}}finally{$token=$null}
        $Action='Start'
    }
    if($Action -eq 'Stop'){
        Disable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
        Stop-ScheduledTask -TaskPath '\' -TaskName $TaskName
        Info '외부 연결을 끄고 다음 부팅의 외부 자동 시작을 해제했습니다. 보고서 작업과 PC 내부 서버는 유지됩니다.'
    }else{
        if($Action -eq 'Start'){
            if(-not(Core-HttpsReady)){throw 'PC 내부 서버가 준비되지 않았습니다. 외부 연결을 시작하지 않았습니다.'}
            if($task.State -ne 'Running'){Remove-Item -LiteralPath (Join-Path $Runtime 'status.json') -ErrorAction SilentlyContinue}
            Enable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
            Start-ScheduledTask -TaskPath '\' -TaskName $TaskName
        }
        $connected=$false
        for($i=0;$i -lt 30;$i++){
            $path=Join-Path $Runtime 'status.json'
            if(Test-Path $path){
                try{$state=Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json}catch{$state=$null}
                if($state -and $state.phase -eq 'blocked'){throw $state.reason}
                if($state -and $state.phase -eq 'connected' -and (Read-Task).State -eq 'Running'){
                    Write-Host ('외부 주소: '+$state.url)
                    Info ('외부 연결 프로그램이 주소를 발급받았습니다: '+$state.url+'  이제 다른 회사 PC나 휴대폰 데이터에서 열어 확인해야 합니다. ngrok 안내 화면이 나오면 Visit Site 후 URS 계정으로 로그인하세요. 재부팅 후 로그인 전 동작은 별도 확인이 필요합니다.')
                    $connected=$true;break
                }
            }
            if($Action -eq 'Status'){break}
            Start-Sleep -Seconds 2
        }
        if(-not $connected){throw ('외부 주소 발급을 확인하지 못했습니다. 로그: '+(Join-Path $Runtime 'agent.log'))}
    }
}catch{Write-Host $_.Exception.Message -ForegroundColor Red;Info ('외부 연결 설정 미완료: '+$_.Exception.Message);exit 1}

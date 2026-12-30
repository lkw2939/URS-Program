param(
 [ValidateSet('Install','Start','Stop','Status')][string]$Action='Install',
 [string]$AppRoot=(Join-Path $env:LOCALAPPDATA 'URS-Program'),
 [string]$ZrokRoot=(Join-Path $env:LOCALAPPDATA 'URS-Zrok2'),
 [string]$SourceProfile=(Join-Path ([Environment]::GetFolderPath('UserProfile')) '.zrok2'),
 [string]$Root=(Join-Path $env:ProgramData 'URS-Zrok'),
 [string]$ShareName='woodo-urs-lkw2939',
 [string]$OwnerSid=([Security.Principal.WindowsIdentity]::GetCurrent().User.Value)
)
$ErrorActionPreference='Stop'
if($ShareName -notmatch '^[a-z][a-z0-9-]{2,62}$'){throw '고정 주소 이름을 확인하세요.'}
$TaskName='URS-Zrok-8795';$Description="URS zrok LocalService agent v1; owner=$OwnerSid; name=$ShareName"
$Exe=Join-Path $Root 'zrok2.exe'
$Arguments='agent start --console-address 127.0.0.1 --console-start-port 8899 --console-end-port 8899'
$PublicUrl='https://'+$ShareName+'.shares.zrok.io/'
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
$admin=New-Object Security.Principal.WindowsPrincipal($identity)
if(-not $admin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
 $argsLine='-NoProfile -ExecutionPolicy Bypass -File "'+$PSCommandPath+'" -Action '+$Action+' -AppRoot "'+$AppRoot+'" -ZrokRoot "'+$ZrokRoot+'" -SourceProfile "'+$SourceProfile+'" -Root "'+$Root+'" -ShareName "'+$ShareName+'" -OwnerSid "'+$OwnerSid+'"'
 $process=Start-Process powershell.exe -ArgumentList $argsLine -Verb RunAs -Wait -PassThru
 exit $process.ExitCode
}
Add-Type -AssemblyName System.Windows.Forms
function Info([string]$text){[void][Windows.Forms.MessageBox]::Show($text,'URS 고정 주소 자동 연결')}
function Write-Json([string]$path,$value){[IO.File]::WriteAllText($path,($value | ConvertTo-Json -Depth 12),[Text.UTF8Encoding]::new($false))}
function Check-Owner([string]$path){
 $owner=Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
 if($owner.OwnerSid -ne $OwnerSid -or $owner.ShareName -ne $ShareName -or $owner.AppRoot -ne $AppRoot){throw '다른 사용자의 자동 연결 설정입니다. 변경하지 않았습니다.'}
}
function Private-Path([string]$path,[string]$serviceRights){
 & icacls.exe $path /inheritance:r /grant:r ('*'+$OwnerSid+':(OI)(CI)F') '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' ('*S-1-5-19:(OI)(CI)'+$serviceRights) /Q | Out-Null
 if($LASTEXITCODE -ne 0){throw '비공개 자동 연결 폴더 권한 설정에 실패했습니다.'}
}
function New-ShareRegistry {
 return @{v='3';private_accesses=@();private_shares=@();public_shares=@(@{request=@{target='http://127.0.0.1:8795';backend_mode='proxy';closed=$false;name_selections=@(@{namespace_token='public';name=$ShareName})}})}
}
function Install-Profile([string]$source,[string]$destination){
 foreach($name in @('metadata.json','environment.json','identities')){
  if(-not(Test-Path -LiteralPath (Join-Path $source $name))){throw '기존 zrok 계정 연결 파일이 없습니다. 토큰을 채팅으로 보내지 말고 기존 PC 인증 상태를 확인하세요.'}
 }
 $marker=Join-Path $destination 'urs-owner.json'
 if(Test-Path -LiteralPath $destination){Check-Owner $marker}else{
  New-Item -ItemType Directory -Path $destination | Out-Null
  Private-Path $destination 'M'
  Write-Json $marker @{OwnerSid=$OwnerSid;ShareName=$ShareName;AppRoot=$AppRoot}
 }
 # Copy only the existing account identity/config, never modify/disable/re-enable it.
 foreach($name in @('metadata.json','environment.json','config.json','identities')){
  $from=Join-Path $source $name;$to=Join-Path $destination $name
  if((Test-Path -LiteralPath $from) -and -not(Test-Path -LiteralPath $to)){Copy-Item -LiteralPath $from -Destination $to -Recurse}
 }
 $registry=Join-Path $destination 'agent-registry.json'
 if(-not(Test-Path -LiteralPath $registry)){Write-Json $registry (New-ShareRegistry)}
}
function Read-Task {
 $task=Get-ScheduledTask -TaskPath '\' -TaskName $TaskName -ErrorAction SilentlyContinue
 if($task -and ($task.Description -ne $Description -or $task.Actions.Execute -ne $Exe -or $task.Actions.Arguments -ne $Arguments)){throw '같은 이름의 다른 시작 작업은 변경하지 않았습니다.'}
 return $task
}
function Local-Task {
 $task=Get-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795' -ErrorAction SilentlyContinue
 if(-not $task -or $task.Description -ne "URS unattended LocalService host v1; owner=$OwnerSid"){throw '이 PC의 기존 URS 자동 시작 등록을 확인하지 못했습니다. 외부 연결만 정상이라고 표시하지 않습니다.'}
 return $task
}
function Start-Web {
 $core=Local-Task
 if((Health 'http://127.0.0.1:8795/').ready -and $core.Settings.Enabled -ne $false){return}
 $hostRoot=Join-Path (Split-Path $AppRoot -Parent) 'URS-Host'
 $controller=Join-Path $hostRoot 'WINDOWS-AUTOSTART.ps1'
 $helper=Join-Path $hostRoot 'windows_always_on.py';$control=Join-Path $hostRoot 'runtime'
 $expected='"'+$helper+'" --root "'+$AppRoot+'" --control "'+$control+'" --port 8795'
 if($core.Actions.Execute -ne (Join-Path $AppRoot '.venv\Scripts\pythonw.exe') -or $core.Actions.Arguments -ne $expected){throw '기존 URS 실행 경로가 다릅니다. 다른 작업을 시작하지 않았습니다.'}
 $marker=Join-Path $hostRoot 'owner.json'
 if(-not(Test-Path -LiteralPath $controller) -or -not(Test-Path -LiteralPath $marker)){throw '기존 URS 자동 시작 도우미가 없습니다. 등록 상태를 먼저 확인하세요.'}
 $record=Get-Content -LiteralPath $marker -Raw -Encoding UTF8 | ConvertFrom-Json
 if($record.OwnerSid -ne $OwnerSid -or $record.AppRoot -ne $AppRoot){throw '다른 URS 설치의 시작 설정입니다. 변경하지 않았습니다.'}
 # The existing controller clears stop.requested, enables the owned task, and verifies HTTP.
 # Do not start the task alone: a previous graceful stop marker makes it exit again.
 & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $controller -Action Start -AppRoot $AppRoot -HostRoot $hostRoot -OwnerSid $OwnerSid
 if($LASTEXITCODE -ne 0 -or -not(Health 'http://127.0.0.1:8795/').ready){throw 'PC 내부 URS의 시작을 확인하지 못해 외부 연결 시작을 완료하지 않았습니다.'}
}
function Health([string]$url){
 try{
  $r=Invoke-WebRequest -UseBasicParsing $url -Headers @{'Cache-Control'='no-cache'} -TimeoutSec 5
  return @{ready=($r.StatusCode -eq 200 -and $r.Content -match '<title>URS AI REPORT SYSTEM</title>');code=[int]$r.StatusCode}
 }catch{
  $code=0
  if($_.Exception.Response -and $_.Exception.Response.StatusCode){$code=[int]$_.Exception.Response.StatusCode}
  return @{ready=$false;code=$code}
 }
}
function State-Text($local,$public,[string]$taskState){
 $a=if($local.ready){'PC 내부 URS: 응답 확인'}else{'PC 내부 URS: 응답 확인 안 됨 (HTTP '+$local.code+')'}
 $b='외부 연결 작업: '+$taskState
 $c=if($public.ready){'고정 주소: URS 로그인 화면 응답 확인'}elseif($public.code -eq 404){'고정 주소: zrok 공유가 아직 연결되지 않음 (HTTP 404)'}elseif($public.code -eq 200){'고정 주소: HTTP 200이지만 URS 화면은 미확인'}else{'고정 주소: 응답 확인 안 됨 (HTTP '+$public.code+')'}
 return ($a+"`r`n"+$b+"`r`n"+$c+"`r`n"+$PublicUrl)
}
try{
 if($Action -eq 'Install'){
  [void](Local-Task)
  if(Test-Path -LiteralPath $Root){Check-Owner (Join-Path $Root 'owner.json')}else{
   New-Item -ItemType Directory -Path $Root | Out-Null
   Private-Path $Root 'RX'
   Write-Json (Join-Path $Root 'owner.json') @{OwnerSid=$OwnerSid;ShareName=$ShareName;AppRoot=$AppRoot}
  }
  $existing=Read-Task
  if($existing -and $existing.State -eq 'Running'){Info '이미 자동 연결이 실행 중입니다. Status로 실제 접속 상태를 확인하세요.';$Action='Status'}else{
   $manual=@(Get-CimInstance Win32_Process -Filter "Name='zrok2.exe'" | Where-Object {$_.ExecutablePath -eq (Join-Path $ZrokRoot 'zrok2.exe')})
   if($manual.Count){Info '기존 검은 zrok 공유 창에서 Ctrl+C를 누른 뒤 이 창의 확인을 누르세요. URS 본체 창은 종료하지 마세요.'}
   $manual=@(Get-CimInstance Win32_Process -Filter "Name='zrok2.exe'" | Where-Object {$_.ExecutablePath -eq (Join-Path $ZrokRoot 'zrok2.exe')})
   if($manual.Count){throw '수동 zrok 실행이 남아 있습니다. 중복 연결을 만들거나 다른 프로세스를 강제 종료하지 않았습니다.'}
   if(@(Get-NetTCPConnection -State Listen -LocalPort 8899 -ErrorAction SilentlyContinue).Count){throw '내부 확인 포트 8899를 다른 프로그램이 사용 중입니다. 종료하거나 교체하지 않았습니다.'}
   $archive=Join-Path $ZrokRoot 'zrok.tar.gz'
   if((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne '139EB5C3CDADB960FEDD45210CE87D7F9CDD60C325A2CE6E253B2E1231D8AB83'){throw '기존 공식 zrok 2.0.12 압축 파일의 해시가 일치하지 않습니다. 재설치하거나 백신 보호를 해제하지 않았습니다.'}
   & tar.exe -xf $archive -C $Root zrok2.exe
   if($LASTEXITCODE -ne 0 -or -not(Test-Path -LiteralPath $Exe)){throw '기존 zrok 실행 파일 준비 실패. 백신 차단 여부를 확인하세요.'}
   $profileKey='HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\S-1-5-19'
   $serviceHome=[Environment]::ExpandEnvironmentVariables((Get-ItemProperty -LiteralPath $profileKey).ProfileImagePath)
   if(-not(Test-Path -LiteralPath $serviceHome -PathType Container)){throw '제한된 LocalService 프로필 위치를 확인하지 못했습니다.'}
   $serviceProfile=Join-Path $serviceHome '.zrok2'
   Install-Profile $SourceProfile $serviceProfile
   Write-Json (Join-Path $Root 'profile-path.json') @{path=$serviceProfile}
   if($PSCommandPath -ne (Join-Path $Root 'WINDOWS-ZROK.ps1')){Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $Root 'WINDOWS-ZROK.ps1')}
   $run=New-ScheduledTaskAction -Execute $Exe -Argument $Arguments -WorkingDirectory $Root
   $trigger=New-ScheduledTaskTrigger -AtStartup;$trigger.Delay='PT30S'
   $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
   $principal=New-ScheduledTaskPrincipal -UserId 'S-1-5-19' -LogonType ServiceAccount -RunLevel Limited
   $task=New-ScheduledTask -Action $run -Trigger $trigger -Settings $settings -Principal $principal -Description $Description
   Register-ScheduledTask -TaskPath '\' -TaskName $TaskName -InputObject $task -Force | Out-Null
   $saved=Read-Task
   $sid=if($saved.Principal.UserId -match '^S-1-'){ $saved.Principal.UserId }else{([Security.Principal.NTAccount]::new($saved.Principal.UserId)).Translate([Security.Principal.SecurityIdentifier]).Value}
   if($sid -ne 'S-1-5-19' -or $saved.Principal.LogonType -ne 'ServiceAccount' -or $saved.Principal.RunLevel -ne 'Limited' -or [Xml.XmlConvert]::ToTimeSpan($saved.Settings.ExecutionTimeLimit) -ne [TimeSpan]::Zero){throw '제한 계정/로그인 전 자동 실행/시간 설정의 저장값을 확인하지 못했습니다.'}
   $Action='Start'
  }
 }
 Check-Owner (Join-Path $Root 'owner.json');$task=Read-Task
 if(-not $task){throw '고정 주소 자동 실행 등록이 없습니다. Install을 먼저 실행하세요.'}
 if($Action -eq 'Stop'){
  Disable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
  Stop-ScheduledTask -TaskPath '\' -TaskName $TaskName
  Info '외부 자동 연결을 종료하고 다음 부팅의 외부 자동 시작을 해제했습니다. URS 본체/보고서 작업/고정 주소 예약은 유지합니다.'
 }else{
  if($Action -eq 'Start'){
   Start-Web
   Enable-ScheduledTask -TaskPath '\' -TaskName $TaskName | Out-Null
   if($task.State -ne 'Running'){Start-ScheduledTask -TaskPath '\' -TaskName $TaskName}
  }
  $watch=[Diagnostics.Stopwatch]::StartNew()
  do{
   $local=Health 'http://127.0.0.1:8795/';$public=Health $PublicUrl;$task=Read-Task
   if(($local.ready -and $public.ready -and $task.State -eq 'Running') -or $Action -eq 'Status'){break}
   Start-Sleep -Seconds 2
  }while($watch.Elapsed.TotalSeconds -lt 60)
  $text=State-Text $local $public ([string]$task.State)
  Write-Host $text
  if($local.ready -and $public.ready -and $task.State -eq 'Running'){
   Info ($text+"`r`n지금 접속은 확인됐습니다. 실제 로그인 전 자동 시작은 PC 재부팅 후 휴대폰 데이터로 별도 확인하세요. PC 전원·인터넷은 유지해야 합니다.")
  }else{Info ($text+"`r`n자동 연결 설정/접속 확인이 아직 끝나지 않았습니다. 이 상태 화면을 알려주세요. 토큰은 보내지 마세요.");exit 1}
 }
}catch{Write-Host ('고정 주소 자동 연결 미완료: '+$_.Exception.Message) -ForegroundColor Red;Info ('고정 주소 자동 연결 미완료: '+$_.Exception.Message);exit 1}

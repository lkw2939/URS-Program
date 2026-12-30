param(
 [Parameter(Mandatory=$true)][string]$SourceBase,
 [string]$AppRoot=(Join-Path $env:LOCALAPPDATA 'URS-Program'),
 [string]$OwnerSid=''
)
$ErrorActionPreference='Stop'
function Update-Names {
 return @('static/index.html','static/app.js','static/app.css','static/shared-library.js','urs/account_admin.py','urs/ai_settings.py','urs/workspace.py','urs/web.py','urs/publications.py','urs/unified_technical.py','urs/__main__.py','urs/analysis_email.py','urs/shared_technical.py','urs/email_translation.py','static/analysis-email.js','urs/customer_questions.py','urs/costing.py','urs/cost_settings.py','urs/usage_audit.py','urs/api_connection.py')
}
function Update-Target($entry){
 if($entry.area -eq 'host'){return (Join-Path $HostRoot $entry.path)}
 return (Join-Path $AppRoot $entry.path)
}
function Update-Key($entry){if($entry.area -eq 'host'){return ('host/'+$entry.path)};return $entry.path}
function Update-Staged($entry){return (Join-Path $stage ((Update-Key $entry).Replace('/','__')))}
function Read-UpdateTask {
 $marker=Join-Path $HostRoot 'owner.json'
 if(-not(Test-Path -LiteralPath $marker)){throw 'URS 자동 실행 소유 기록이 없습니다. 자동 실행 등록을 먼저 확인하세요.'}
 $owner=Get-Content -LiteralPath $marker -Raw -Encoding UTF8 | ConvertFrom-Json
 if($owner.OwnerSid -ne $OwnerSid -or $owner.AppRoot -ne $AppRoot){throw '다른 설치의 서버는 종료하거나 변경하지 않습니다.'}
 $task=Get-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795' -ErrorAction SilentlyContinue
 $expected='"'+(Join-Path $HostRoot 'windows_always_on.py')+'" --root "'+$AppRoot+'" --control "'+$Control+'" --port 8795'
 if(-not $task -or $task.Description -ne ('URS unattended LocalService host v1; owner='+$OwnerSid) -or $task.Actions.Execute -ne (Join-Path $AppRoot '.venv\Scripts\pythonw.exe') -or $task.Actions.Arguments -ne $expected){throw '소유한 URS 자동 실행 작업을 확인하지 못했습니다. 다른 서버를 종료하지 않았습니다.'}
 $sid=$task.Principal.UserId
 if($sid -notlike 'S-1-*'){$sid=([Security.Principal.NTAccount]::new($sid)).Translate([Security.Principal.SecurityIdentifier]).Value}
 if($sid -ne 'S-1-5-19' -or $task.Principal.LogonType -ne 'ServiceAccount' -or $task.Principal.RunLevel -ne 'Limited'){throw '제한된 LocalService 서버 작업이 아닙니다. 실행 권한을 바꾸거나 서버를 시작하지 않았습니다.'}
 return $task
}
function Update-Health([string]$url){
 try{
  if(([Uri]$url).IsLoopback){
   $request=[Net.HttpWebRequest]::Create($url);$request.Proxy=$null;$request.Timeout=5000
   $response=$request.GetResponse();$reader=$null
   try{$reader=[IO.StreamReader]::new($response.GetResponseStream());$content=$reader.ReadToEnd();return ([int]$response.StatusCode -eq 200 -and $content -match '<title>URS AI REPORT SYSTEM</title>')}finally{if($reader){$reader.Dispose()};$response.Close()}
  }
  $r=Invoke-WebRequest -UseBasicParsing $url -Headers @{'Cache-Control'='no-cache'} -TimeoutSec 5
  return ($r.StatusCode -eq 200 -and $r.Content -match '<title>URS AI REPORT SYSTEM</title>')
 }catch{return $false}
}
function Stop-UpdateWeb {
 $task=Read-UpdateTask
 if($task.State -ne 'Running' -and @(Get-NetTCPConnection -State Listen -LocalPort 8795 -ErrorAction SilentlyContinue).Count){throw '8795에서 별도 수동 서버가 실행 중입니다. 강제로 종료하지 않았습니다.'}
 Disable-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795' | Out-Null
 New-Item -ItemType File -Path (Join-Path $Control 'stop.requested') -Force | Out-Null
 Write-Host '진행 중인 작업의 정상 종료를 기다립니다. 유료 작업을 중단하거나 다시 실행하지 않습니다.'
 while((Read-UpdateTask).State -eq 'Running'){Start-Sleep -Seconds 2}
 if(@(Get-NetTCPConnection -State Listen -LocalPort 8795 -ErrorAction SilentlyContinue).Count){throw '기존 서버가 포트를 계속 사용하고 있습니다. 다른 프로세스를 종료하지 않았습니다.'}
 Write-Host '서버 정상 종료 확인.'
}
function Start-UpdateWeb {
 $task=Read-UpdateTask
 if($task.State -eq 'Running'){throw '서버 종료가 아직 끝나지 않아 새 실행을 겹치지 않았습니다.'}
 if(@(Get-NetTCPConnection -State Listen -LocalPort 8795 -ErrorAction SilentlyContinue).Count){throw '8795 포트를 다른 서버가 사용 중입니다. 다른 프로세스를 종료하지 않았습니다.'}
 Remove-Item -LiteralPath (Join-Path $Control 'stop.requested') -ErrorAction SilentlyContinue
 Remove-Item -LiteralPath (Join-Path $Control 'status.json') -ErrorAction SilentlyContinue
 Enable-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795' | Out-Null
 Start-ScheduledTask -TaskPath '\' -TaskName 'URS-Web-8795'
 Write-Host '감독 프로그램과 서버를 자동으로 다시 켜고 실제 실행을 확인하는 중…'
 $watch=[Diagnostics.Stopwatch]::StartNew()
 do{
  $task=Read-UpdateTask;$state=$null;$status=Join-Path $Control 'status.json'
  if(Test-Path -LiteralPath $status){try{$state=Get-Content -LiteralPath $status -Raw -Encoding UTF8 | ConvertFrom-Json}catch{$state=$null}}
  if($state -and $state.phase -eq 'blocked'){throw ('서버 시작 점검 실패: '+$state.reason)}
  $bound=$null;$boundPath=Join-Path $Control 'bound.json'
  if(Test-Path -LiteralPath $boundPath){try{$bound=Get-Content -LiteralPath $boundPath -Raw -Encoding UTF8 | ConvertFrom-Json}catch{$bound=$null}}
  if($task.State -eq 'Running' -and $state -and $bound -and $state.phase -in @('ready','starting') -and $state.instance -and $bound.instance -eq $state.instance -and $bound.port -eq 8795 -and $bound.pid -gt 0){
   $ports=@(Get-NetTCPConnection -State Listen -LocalPort 8795 -ErrorAction SilentlyContinue)
   $pidMatches=($state.phase -eq 'starting' -or $state.child_pid -eq $bound.pid)
   if($pidMatches -and @($ports | Where-Object {$_.OwningProcess -eq $bound.pid}).Count -and (Update-Health 'http://127.0.0.1:8795/')){
    Write-Host 'URS 서버 자동 재시작·실제 응답 확인 완료.' -ForegroundColor Green
    if($state.phase -eq 'starting'){Write-Host '이전 감독 코드의 starting 표시가 남아 있지만, 새 실행 식별값·서버 PID·포트·HTTP 일치를 확인했습니다.'}
    return
   }
  }
  Start-Sleep -Seconds 2
 }while($watch.Elapsed.TotalSeconds -lt 60)
 throw ('서버 시작 응답을 확인하지 못했습니다. 로그: '+(Join-Path $Control 'server.log'))
}
function Update-Workspace([string]$operation,[string]$value){
 Push-Location $AppRoot
 try{& $Python -m urs --data $Db $operation $value;if($LASTEXITCODE -ne 0){throw ('기존 데이터 '+$operation+' 확인에 실패했습니다.')}}finally{Pop-Location}
}
function Download-Update {
 Invoke-WebRequest -UseBasicParsing ($SourceBase+'/docs/sharing-patch.json') -OutFile (Join-Path $stage 'manifest.json')
 $manifest=Get-Content (Join-Path $stage 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
 $names=Update-Names
 if($manifest.files.Count -ne $names.Count -or @($manifest.host_files).Count -ne 1 -or $manifest.host_files[0].path -ne 'windows_always_on.py'){throw '웹/감독 프로그램 패치 목록을 확인하지 못했습니다.'}
 $all=@()
 foreach($name in $names){
  $entries=@($manifest.files | Where-Object {$_.path -eq $name});if($entries.Count -ne 1){throw '허용되지 않은 패치 파일입니다.'};$entry=$entries[0]
  $entry|Add-Member -NotePropertyName area -NotePropertyValue app -Force;$all+=,$entry
 }
 $hostEntry=$manifest.host_files[0];$hostEntry|Add-Member -NotePropertyName area -NotePropertyValue host -Force;$all+=,$hostEntry
 foreach($entry in $all){
  $name=$entry.path;$target=Update-Target $entry
  if(Test-Path -LiteralPath $target){$hash=(Get-FileHash -LiteralPath $target).Hash.ToLowerInvariant();if($hash -ne $entry.sha256 -and $entry.accepted_previous -notcontains $hash){throw ('로컬 수정이 있는 파일은 교체하지 않습니다: '+(Update-Key $entry))}}elseif(-not $entry.allow_missing){throw ('기존 파일이 없습니다: '+(Update-Key $entry))}
  $download=Update-Staged $entry
  Invoke-WebRequest -UseBasicParsing ($SourceBase+'/'+$name) -OutFile $download
  if((Get-FileHash $download).Hash.ToLowerInvariant() -ne $entry.sha256){throw ('다운로드 확인 실패: '+(Update-Key $entry))}
 }
 return $all
}
function Restore-UpdateCode($changed,$backups){
 foreach($entry in $changed){
  $name=Update-Key $entry;$target=Update-Target $entry
  if($backups[$name]){
   Copy-Item -LiteralPath $backups[$name] -Destination $target -Force
   if((Get-FileHash $target).Hash -ne (Get-FileHash $backups[$name]).Hash){throw ('이전 코드 복구 지문 확인 실패: '+$name)}
  }elseif(Test-Path -LiteralPath $target){Remove-Item -LiteralPath $target -ErrorAction Stop}
 }
 Write-Host '이전 웹 코드와 감독 코드 복구 완료. 문서 DB는 과거 백업으로 되돌리지 않았습니다.'
}
function Invoke-Update {
 [void](Read-UpdateTask)
 $entries=@(Download-Update);$changed=@();$backups=@{};$restartNeeded=$false
 $different=@($entries | Where-Object {-not(Test-Path -LiteralPath (Update-Target $_)) -or (Get-FileHash -LiteralPath (Update-Target $_)).Hash.ToLowerInvariant() -ne $_.sha256})
 if(-not $different.Count){
  Write-Host '이미 같은 수정 코드입니다. 불필요하게 서버를 종료하지 않습니다.'
  if(-not(Update-Health 'http://127.0.0.1:8795/')){Start-UpdateWeb}
  return
 }
 try{
  $restartNeeded=$true
  Stop-UpdateWeb
  $backup=Join-Path $AppRoot ('.runtime\sharing-backups\'+[guid]::NewGuid().ToString('N'));New-Item -ItemType Directory -Path $backup -Force | Out-Null
  Update-Workspace 'backup' (Join-Path $backup 'before.sqlite')
  foreach($entry in $entries){
   $name=Update-Key $entry;$target=Update-Target $entry;$saved=Join-Path $backup ($name.Replace('/','__'))
   if(Test-Path -LiteralPath $target){Copy-Item -LiteralPath $target -Destination $saved;$backups[$name]=$saved}else{$backups[$name]=$null}
  }
  foreach($entry in $different){
   $name=Update-Key $entry;$target=Update-Target $entry
   if(Test-Path -LiteralPath $target){$current=(Get-FileHash -LiteralPath $target).Hash.ToLowerInvariant();if($current -ne $entry.sha256 -and $entry.accepted_previous -notcontains $current){throw ('적용 중 로컬 파일이 변경됐습니다: '+$name)}}
   # Register before copying so a partially failed write is also rolled back.
   $changed+=,$entry
   Copy-Item -LiteralPath (Update-Staged $entry) -Destination $target -Force
   if((Get-FileHash $target).Hash.ToLowerInvariant() -ne $entry.sha256){throw ('파일 반영 확인 실패: '+$name)}
  }
  Update-Workspace 'ensure-account-admin' 'giwoonglee'
  Start-UpdateWeb
  $restartNeeded=$false
  Write-Host ('수정 반영·서버 재시작 완료. 이전 코드와 DB 백업: '+$backup) -ForegroundColor Green
 }catch{
  $failure=$_.Exception.Message;$restored=$false
  try{
   if((Read-UpdateTask).State -eq 'Running'){Stop-UpdateWeb}
   if($changed.Count){Restore-UpdateCode $changed $backups}
   if($restartNeeded){Start-UpdateWeb;$restored=$true}
  }catch{throw ('업데이트 미완료: '+$failure+' / 자동 복구 후 서버 응답도 미확인: '+$_.Exception.Message)}
  if($restored){throw ('업데이트 미완료: '+$failure+' / 이전 코드의 서버는 자동으로 다시 켰습니다.')}
  throw $failure
 }
}
function Resume-UpdateExternal {
 $url='https://woodo-urs-lkw2939.shares.zrok.io/'
 if(Update-Health $url){Write-Host ('외부 URS 접속 확인 완료: '+$url) -ForegroundColor Green;return $true}
 $task=Get-ScheduledTask -TaskPath '\' -TaskName 'URS-Zrok-8795' -ErrorAction SilentlyContinue
 if($task){
  $exe=Join-Path $env:ProgramData 'URS-Zrok\zrok2.exe'
  $agentArguments='agent start --console-address 127.0.0.1 --console-start-port 8899 --console-end-port 8899'
  if($task.Description -ne ('URS zrok LocalService agent v1; owner='+$OwnerSid+'; name=woodo-urs-lkw2939') -or $task.Actions.Execute -ne $exe -or $task.Actions.Arguments -ne $agentArguments){Write-Host '다른 외부 연결 작업은 변경하지 않았습니다.';return $false}
  Enable-ScheduledTask -TaskPath '\' -TaskName 'URS-Zrok-8795' | Out-Null
  if($task.State -ne 'Running'){Start-ScheduledTask -TaskPath '\' -TaskName 'URS-Zrok-8795'}
  Write-Host '등록된 외부 연결을 복구하고 접속을 확인하는 중…'
  $watch=[Diagnostics.Stopwatch]::StartNew()
  do{if(Update-Health $url){Write-Host ('외부 URS 접속 확인 완료: '+$url) -ForegroundColor Green;return $true};Start-Sleep -Seconds 2}while($watch.Elapsed.TotalSeconds -lt 30)
 }
 Write-Host 'PC 내부 URS는 다시 켜졌지만 외부 접속은 미확인입니다. 외부 자동 연결 등록/인터넷 상태를 확인하세요.' -ForegroundColor Yellow
 return $false
}
try{
 if($SourceBase -notmatch '^https://raw\.githubusercontent\.com/lkw2939/URS-Program/[0-9a-f]{40}$'){throw '정확한 URS 패치 버전 주소가 필요합니다.'}
 $AppRoot=[IO.Path]::GetFullPath($AppRoot)
 $Python=Join-Path $AppRoot '.venv\Scripts\python.exe';$Db=Join-Path $AppRoot '.runtime\workspace.sqlite'
 $HostRoot=Join-Path (Split-Path $AppRoot -Parent) 'URS-Host';$Control=Join-Path $HostRoot 'runtime'
 if(-not(Test-Path $Python) -or -not(Test-Path $Db) -or -not(Test-Path (Join-Path $HostRoot 'WINDOWS-AUTOSTART.ps1'))){throw '기존 URS 설치·데이터·자동 실행 도우미를 찾지 못했습니다.'}
 if($AppRoot -match '["\r\n]'){throw '설치 경로를 확인하세요.'}
 if(-not $OwnerSid){$OwnerSid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value}
 if($OwnerSid -notmatch '^S-1-[0-9]+(?:-[0-9]+)+$'){throw '설치 소유 계정을 확인하세요.'}
 $identity=[Security.Principal.WindowsIdentity]::GetCurrent();$admin=New-Object Security.Principal.WindowsPrincipal($identity)
 if(-not $admin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
  $argsLine='-NoProfile -ExecutionPolicy Bypass -File "'+$PSCommandPath+'" -SourceBase "'+$SourceBase+'" -AppRoot "'+$AppRoot+'" -OwnerSid "'+$OwnerSid+'"'
  $child=Start-Process powershell.exe -ArgumentList $argsLine -Verb RunAs -Wait -PassThru
  exit $child.ExitCode
 }
 $stage=Join-Path $env:TEMP ('URS-Sharing-'+[guid]::NewGuid().ToString('N'));New-Item -ItemType Directory $stage | Out-Null
 # Concurrent patch runs must not restore different code over one another.
 $lockPath=Join-Path $AppRoot '.runtime\update.lock'
 $lock=[IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
 Invoke-Update
 if(-not(Resume-UpdateExternal)){exit 2}
 Write-Host '업데이트와 접속 확인 완료. 웹에서 Ctrl+F5를 누르세요.' -ForegroundColor Green
}catch{Write-Host ('공유 문서 패치 미완료: '+$_.Exception.Message) -ForegroundColor Red;exit 1}
finally{
 if($lock){$lock.Dispose()}
 if($stage -and (Test-Path -LiteralPath $stage)){Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue}
}

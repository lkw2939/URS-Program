param([Parameter(Mandatory=$true)][string]$SourceBase,[string]$AppRoot=(Join-Path $env:LOCALAPPDATA 'URS-Program'))
$ErrorActionPreference='Stop'
$restartFailed=$false;$stopped=$false;$changed=@();$backups=@{}
try{
 if($SourceBase -notmatch '^https://raw\.githubusercontent\.com/lkw2939/URS-Program/[0-9a-f]{40}$'){throw '정확한 URS 패치 버전 주소가 필요합니다.'}
 $Python=Join-Path $AppRoot '.venv\Scripts\python.exe';$Db=Join-Path $AppRoot '.runtime\workspace.sqlite'
 $HostRoot=Join-Path (Split-Path $AppRoot -Parent) 'URS-Host';$Controller=Join-Path $HostRoot 'WINDOWS-AUTOSTART.ps1'
 if(-not(Test-Path $Python) -or -not(Test-Path $Db) -or -not(Test-Path $Controller)){throw '기존 URS 설치·데이터·자동 실행 도우미를 찾지 못했습니다.'}
 $stage=Join-Path $env:TEMP ('URS-Sharing-'+[guid]::NewGuid().ToString('N'));New-Item -ItemType Directory $stage | Out-Null
 Invoke-WebRequest -UseBasicParsing ($SourceBase+'/docs/sharing-patch.json') -OutFile (Join-Path $stage 'manifest.json')
 $manifest=Get-Content (Join-Path $stage 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
 $names=@('static/index.html','static/app.js','static/app.css','static/shared-library.js','urs/account_admin.py','urs/ai_settings.py','urs/workspace.py','urs/web.py','urs/publications.py','urs/unified_technical.py','urs/__main__.py','urs/analysis_email.py','urs/shared_technical.py','urs/email_translation.py','static/analysis-email.js')
 if($manifest.files.Count -ne $names.Count){throw '패치 파일 목록을 확인하지 못했습니다.'}
 foreach($name in $names){
  $entry=@($manifest.files | Where-Object {$_.path -eq $name});if($entry.Count -ne 1){throw '허용되지 않은 패치 파일입니다.'};$entry=$entry[0]
  $target=Join-Path $AppRoot $name
  if(Test-Path -LiteralPath $target){$hash=(Get-FileHash -LiteralPath $target).Hash.ToLowerInvariant();if($hash -ne $entry.sha256 -and $entry.accepted_previous -notcontains $hash){throw ('로컬 수정이 있는 파일은 교체하지 않습니다: '+$name)}}elseif(-not $entry.allow_missing){throw ('기존 파일이 없습니다: '+$name)}
  $download=Join-Path $stage ($name.Replace('/','__'))
  Invoke-WebRequest -UseBasicParsing ($SourceBase+'/'+$name) -OutFile $download
  if((Get-FileHash $download).Hash.ToLowerInvariant() -ne $entry.sha256){throw ('다운로드 확인 실패: '+$name)}
 }
 Write-Host '진행 중인 URS 작업이 끝날 때까지 정상 종료를 기다립니다. 강제로 종료하지 않습니다.'
 powershell.exe -NoProfile -ExecutionPolicy Bypass -File $Controller -Action Stop
 if($LASTEXITCODE -ne 0){throw '기존 URS 정상 종료를 확인하지 못했습니다.'}
 $stopped=$true
 if(@(Get-NetTCPConnection -State Listen -LocalPort 8795 -ErrorAction SilentlyContinue).Count){throw '8795에서 수동 URS가 실행 중입니다. 작업 종료 후 그 URS 창만 Ctrl+C로 닫고 다시 실행하세요. zrok 창과는 다릅니다.'}
 $backup=Join-Path $AppRoot ('.runtime\sharing-backups\'+[guid]::NewGuid().ToString('N'));New-Item -ItemType Directory -Path $backup -Force | Out-Null
 Push-Location $AppRoot
 try{& $Python -m urs --data $Db backup (Join-Path $backup 'before.sqlite');if($LASTEXITCODE -ne 0){throw '기존 데이터 백업에 실패해 패치하지 않았습니다.'}}finally{Pop-Location}
 foreach($name in $names){
  $target=Join-Path $AppRoot $name;$saved=Join-Path $backup ($name.Replace('/','__'))
  if(Test-Path -LiteralPath $target){Copy-Item -LiteralPath $target -Destination $saved;$backups[$name]=$saved}else{$backups[$name]=$null}
 }
 try{
  foreach($name in $names){
   $entry=@($manifest.files | Where-Object {$_.path -eq $name})[0];$target=Join-Path $AppRoot $name
   if(Test-Path -LiteralPath $target){$current=(Get-FileHash -LiteralPath $target).Hash.ToLowerInvariant();if($current -ne $entry.sha256 -and $entry.accepted_previous -notcontains $current){throw ('적용 중 로컬 파일이 변경됐습니다: '+$name)}}
   Copy-Item -LiteralPath (Join-Path $stage ($name.Replace('/','__'))) -Destination $target;$changed+=,$name
   if((Get-FileHash $target).Hash.ToLowerInvariant() -ne $entry.sha256){throw ('파일 반영 확인 실패: '+$name)}
  }
  Push-Location $AppRoot
  try{& $Python -m urs --data $Db ensure-account-admin giwoonglee;if($LASTEXITCODE -ne 0){throw '기존 관리자 권한을 확인하지 못했습니다. 다른 관리자를 덮어쓰지 않았습니다.'}}finally{Pop-Location}
 }catch{
  foreach($name in $changed){if($backups[$name]){Copy-Item -LiteralPath $backups[$name] -Destination (Join-Path $AppRoot $name)}else{Remove-Item -LiteralPath (Join-Path $AppRoot $name) -ErrorAction SilentlyContinue}}
  throw
 }
 Write-Host '공유 문서·게시 컨펌·관리자 설정 패치 파일 반영 완료.' -ForegroundColor Green
 Write-Host ('이전 코드와 데이터 백업: '+$backup)
} catch {Write-Host ('공유 문서 패치 미완료: '+$_.Exception.Message) -ForegroundColor Red;exit 1}
finally{
 if($stopped){powershell.exe -NoProfile -ExecutionPolicy Bypass -File $Controller -Action Start;if($LASTEXITCODE -ne 0){$restartFailed=$true}}
 if($stage -and (Test-Path -LiteralPath $stage)){Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue}
}
if($restartFailed){Write-Host '파일 반영 후 기존 서버 시작을 확인하지 못했습니다. 서버 상태를 확인하세요.' -ForegroundColor Red;exit 1}
Write-Host '웹에서 Ctrl+F5를 누르세요. 새 화면과 역할별 접근은 PC에서 확인해야 합니다.'

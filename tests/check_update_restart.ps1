param([int]$Pass=1)
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
$tokens=$null;$errors=$null;$ast=[Management.Automation.Language.Parser]::ParseFile((Join-Path $repo 'WINDOWS-SHARING-UPDATE.ps1'),[ref]$tokens,[ref]$errors)
if($errors -or -not $ast.ParamBlock){throw 'invalid updater parameter/syntax'}
foreach($fn in $ast.FindAll({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst]},$true)){Invoke-Expression $fn.Extent.Text}
function Assert($ok,[string]$why){if(-not $ok){throw $why}}
$temp=Join-Path ([IO.Path]::GetTempPath()) ('URS-Update-Fixture-'+[guid]::NewGuid().ToString('N'))
$script:SourceBase='https://raw.githubusercontent.com/lkw2939/URS-Program/'+('0'*40)
$script:OwnerSid='S-1-5-21-12345';$script:Events=@();$script:case=0
function Hash([string]$p){return (Get-FileHash -LiteralPath $p).Hash.ToLowerInvariant()}
function Fixture {
 $script:case++;$dir=Join-Path $temp ('case'+$script:case);$script:AppRoot=Join-Path $dir 'URS-Program';$script:HostRoot=Join-Path $dir 'URS-Host';$script:Control=Join-Path $HostRoot 'runtime';$script:stage=Join-Path $dir 'stage';$script:remote=Join-Path $dir 'remote';$script:Db=Join-Path $AppRoot '.runtime/workspace.sqlite';$script:Python='fixture-python'
 New-Item -ItemType Directory -Path (Split-Path $Db),$Control,$stage,(Join-Path $remote 'docs') -Force | Out-Null
 Set-Content $Db 'fixture private document database; must never be restored'
 $script:DbHash=Hash $Db;$script:Old=@{};$script:New=@{};$entries=@()
 foreach($name in (Update-Names)){
  $target=Join-Path $AppRoot $name;$file=Join-Path $remote $name;New-Item -ItemType Directory -Path (Split-Path $target),(Split-Path $file) -Force | Out-Null
  Set-Content $file ('new '+$name);$script:New[$name]=Hash $file
  $missing=$name -eq 'urs/shared_technical.py'
  if(-not $missing){Set-Content $target ('old '+$name);$script:Old[$name]=Hash $target}
  $entries+=@{path=$name;sha256=$script:New[$name];accepted_previous=@($script:Old[$name]);allow_missing=$missing}
 }
 @{files=$entries}|ConvertTo-Json -Depth 8|Set-Content (Join-Path $remote 'docs/sharing-patch.json')
 @{OwnerSid=$OwnerSid;AppRoot=$AppRoot}|ConvertTo-Json|Set-Content (Join-Path $HostRoot 'owner.json')
 $args='"'+(Join-Path $HostRoot 'windows_always_on.py')+'" --root "'+$AppRoot+'" --control "'+$Control+'" --port 8795'
 $script:Web=[pscustomobject]@{Description=('URS unattended LocalService host v1; owner='+$OwnerSid);Actions=[pscustomobject]@{Execute=(Join-Path $AppRoot '.venv\Scripts\pythonw.exe');Arguments=$args};State='Running';Enabled=$true;Principal=[pscustomobject]@{UserId='S-1-5-19';LogonType='ServiceAccount';RunLevel='Limited'}}
 $script:LegacyStarting=$false;
 $hostName='windows_always_on.py';Set-Content (Join-Path $remote $hostName) 'new fixture host supervisor';Set-Content (Join-Path $HostRoot $hostName) 'old fixture host supervisor';$script:Old['host/'+$hostName]=Hash (Join-Path $HostRoot $hostName);$script:New['host/'+$hostName]=Hash (Join-Path $remote $hostName)
 @{files=$entries;host_files=@(@{path=$hostName;sha256=$script:New['host/'+$hostName];accepted_previous=@($script:Old['host/'+$hostName]);allow_missing=$false})}|ConvertTo-Json -Depth 8|Set-Content (Join-Path $remote 'docs/sharing-patch.json')
 $script:Events=@();$script:Waits=0;$script:Drain=2;$script:BackupFail=$false;$script:CopyFail=$false;$script:NewStartFail=$false;$script:DisableFail=$false;$script:PublicReady=$true;$script:External=$null
 @{phase='ready';child_pid=4242;instance='fixture-launch'}|ConvertTo-Json|Set-Content (Join-Path $Control 'status.json');@{instance='fixture-launch';pid=4242;port=8795}|ConvertTo-Json|Set-Content (Join-Path $Control 'bound.json')
}
function Get-ScheduledTask {param($TaskPath,$TaskName,$ErrorAction)
 if($TaskName -eq 'URS-Zrok-8795'){return $script:External}
 if($script:Web.State -eq 'Running' -and (Test-Path (Join-Path $Control 'stop.requested'))){$script:Drain--;if($script:Drain -le 0){$script:Web.State='Ready'}}
 return $script:Web
}
function Disable-ScheduledTask {param($TaskPath,$TaskName) $script:Events+='disable';$script:Web.Enabled=$false;if($script:DisableFail){$script:DisableFail=$false;throw 'fixture partial stop failure'}}
function Enable-ScheduledTask {param($TaskPath,$TaskName) $script:Events+='enable';if($TaskName -eq 'URS-Web-8795'){$script:Web.Enabled=$true}}
function Start-ScheduledTask {param($TaskPath,$TaskName)
 $script:Events+=('start '+$TaskName)
 if($TaskName -eq 'URS-Zrok-8795'){$script:PublicReady=$true;return}
 Assert (-not(Test-Path (Join-Path $Control 'stop.requested'))) 'stop marker not cleared before restart'
 if($script:NewStartFail -and (Hash (Join-Path $AppRoot 'static/index.html')) -eq $script:New['static/index.html']){
  $script:Web.State='Ready';@{phase='blocked';reason='fixture new version startup fails'}|ConvertTo-Json|Set-Content (Join-Path $Control 'status.json');return
 }
 $script:Web.State='Running';$script:Drain=2;@{phase=$(if($script:LegacyStarting){'starting'}else{'ready'});child_pid=4242;instance='fixture-launch'}|ConvertTo-Json|Set-Content (Join-Path $Control 'status.json');@{instance='fixture-launch';pid=4242;port=8795}|ConvertTo-Json|Set-Content (Join-Path $Control 'bound.json')
}
function Get-NetTCPConnection {param($State,$LocalPort,$ErrorAction) if($script:Web.State -eq 'Running'){return [pscustomobject]@{OwningProcess=4242}}}
function Start-Sleep {param($Seconds) $script:Waits++}
function Update-Health([string]$url){if($url -match 'shares.zrok.io'){return $script:PublicReady};return $script:Web.State -eq 'Running'}
function Invoke-WebRequest {param([switch]$UseBasicParsing,$Uri,$OutFile,$Headers,$TimeoutSec)
 $relative=$Uri.Substring($SourceBase.Length).TrimStart('/');Microsoft.PowerShell.Management\Copy-Item -LiteralPath (Join-Path $remote $relative) -Destination $OutFile
}
function Update-Workspace([string]$operation,[string]$value){
 $script:Events+=('cli '+$operation)
 if($operation -eq 'backup'){if($script:BackupFail){throw 'fixture backup failure'};Microsoft.PowerShell.Management\Copy-Item -LiteralPath $Db -Destination $value}
}
function Copy-Item {param($LiteralPath,$Destination,[switch]$Force)
 if($script:CopyFail -and $Destination -eq (Join-Path $AppRoot 'static/analysis-email.js')){$script:CopyFail=$false;Set-Content $Destination 'partially corrupted fixture';throw 'fixture partial copy failure'}
 Microsoft.PowerShell.Management\Copy-Item -LiteralPath $LiteralPath -Destination $Destination -Force:$Force
}
function Fixture-Target([string]$name){if($name.StartsWith('host/')){return (Join-Path $HostRoot $name.Substring(5))};return (Join-Path $AppRoot $name)}
function Old-Preserved {
 foreach($name in $script:Old.Keys){Assert ((Hash (Fixture-Target $name)) -eq $script:Old[$name]) ('old code not restored '+$name)}
 Assert (-not(Test-Path (Join-Path $AppRoot 'urs/shared_technical.py'))) 'new file not removed on rollback'
 Assert ((Hash $Db) -eq $script:DbHash) 'database rolled back or changed'
}
try{
 Fixture;Invoke-Update
 Assert ($script:Waits -ge 1) 'did not wait for graceful drain'
 foreach($name in $script:New.Keys){Assert ((Hash (Fixture-Target $name)) -eq $script:New[$name]) ('new file missing '+$name)}
 Assert ((Hash $Db) -eq $script:DbHash) 'database changed';Assert (Update-Health 'http://127.0.0.1:8795/') 'success left server stopped'
 $count=$script:Events.Count;Invoke-Update;Assert ($script:Events.Count -eq $count) 'same patch unnecessarily restarted server'
 Fixture;$script:LegacyStarting=$true;Invoke-Update;Assert ((Get-Content (Join-Path $Control 'status.json') -Raw|ConvertFrom-Json).phase -eq 'starting') 'legacy readiness falsely rewritten';Assert ($script:Web.State -eq 'Running') 'valid nonce/worker/port legacy receipt rejected'
 Fixture;$script:BackupFail=$true;$failed=$false;try{Invoke-Update}catch{$failed=$true};Assert ($failed -and $script:Web.State -eq 'Running') 'backup failure left old server stopped';Old-Preserved
 Fixture;$script:CopyFail=$true;$failed=$false;try{Invoke-Update}catch{$failed=$true};Assert ($failed -and $script:Web.State -eq 'Running') 'partial copy failure not recovered';Old-Preserved
 Fixture;$script:NewStartFail=$true;$failed=$false;try{Invoke-Update}catch{$failed=$true};Assert ($failed -and $script:Web.State -eq 'Running') 'new startup failure not recovered';Old-Preserved
 Fixture;$script:DisableFail=$true;$failed=$false;try{Invoke-Update}catch{$failed=$true};Assert ($failed -and $script:Web.State -eq 'Running' -and $script:Web.Enabled) 'partial stop failure not recovered';Old-Preserved
 Fixture;Set-Content (Join-Path $remote 'static/app.js') 'untrusted bytes';$failed=$false;try{Invoke-Update}catch{$failed=$true};Assert ($failed -and $script:Events.Count -eq 0) 'bad download stopped server';Old-Preserved
 Fixture;$script:Web.Description='foreign task';$failed=$false;try{Invoke-Update}catch{$failed=$true};Assert ($failed -and $script:Events.Count -eq 0) 'foreign task changed'
 Fixture;$script:Web.Principal.UserId='S-1-5-18';$failed=$false;try{Invoke-Update}catch{$failed=$true};Assert ($failed -and $script:Events.Count -eq 0) 'unexpected privileged server started'
 Fixture;Assert (Resume-UpdateExternal) 'healthy public URI rejected';Assert ($script:Events.Count -eq 0) 'healthy tunnel changed'
 $script:PublicReady=$false;Assert (-not(Resume-UpdateExternal)) 'missing external registration claimed success'
 $env:ProgramData=Join-Path $temp 'fixture-programdata';$script:External=[pscustomobject]@{State='Ready';Description=('URS zrok LocalService agent v1; owner='+$OwnerSid+'; name=woodo-urs-lkw2939');Actions=[pscustomobject]@{Execute=(Join-Path $env:ProgramData 'URS-Zrok\zrok2.exe');Arguments='agent start --console-address 127.0.0.1 --console-start-port 8899 --console-end-port 8899'}}
 Assert (Resume-UpdateExternal) 'registered tunnel not resumed'
 Write-Output ('PASS '+$Pass+': real updater staging/hashes/backups/file copy/drain/restart/rollback with temporary fixtures; same patch no restart; backup/copy/new-start/partial-stop failures recover old code+server; database preserved; foreign task/bad download refused; registered external reconnect and missing registration distinguished. Windows tasks/processes/network/CLI mocked, no paid API.')
}finally{Remove-Item -LiteralPath $temp -Recurse -Force}

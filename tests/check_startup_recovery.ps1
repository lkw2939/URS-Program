param([int]$Pass=1)
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
function Assert($ok,[string]$message){if(-not $ok){throw $message}}
function Import-Function([string]$file,[string]$name){
 $tokens=$null;$errors=$null;$ast=[Management.Automation.Language.Parser]::ParseFile((Join-Path $repo $file),[ref]$tokens,[ref]$errors)
 Assert (-not $errors -and $ast.ParamBlock) ('bad script entry '+$file)
 $fn=$ast.Find({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name},$true)
 Assert ($null -ne $fn) ('missing function '+$name)
 return $fn.Extent.Text
}
Invoke-Expression (Import-Function 'WINDOWS-ZROK.ps1' 'Start-Web')
Invoke-Expression (Import-Function 'WINDOWS-AUTOSTART.ps1' 'Show-Status')
$temp=Join-Path ([IO.Path]::GetTempPath()) ('URS-Recovery-Fixture-'+[guid]::NewGuid().ToString('N'))
$AppRoot=Join-Path $temp 'URS-Program';$HostRoot=Join-Path $temp 'URS-Host';$Control=Join-Path $HostRoot 'runtime';$OwnerSid='S-1-5-21-fixture-only'
New-Item -ItemType Directory -Path $AppRoot,$Control -Force | Out-Null
$controller=Join-Path $HostRoot 'WINDOWS-AUTOSTART.ps1';Set-Content $controller '# fixture controller only'
$marker=Join-Path $HostRoot 'owner.json';@{OwnerSid=$OwnerSid;AppRoot=$AppRoot}|ConvertTo-Json|Set-Content $marker
$expected='"'+(Join-Path $HostRoot 'windows_always_on.py')+'" --root "'+$AppRoot+'" --control "'+$Control+'" --port 8795'
$script:core=[pscustomobject]@{State='Running';Settings=[pscustomobject]@{Enabled=$true};Actions=[pscustomobject]@{Execute=(Join-Path $AppRoot '.venv\Scripts\pythonw.exe');Arguments=$expected}}
$script:ready=$true;$script:invocations=0;$script:simulateFailure=$false;$script:lastArgs=@()
function Local-Task{return $script:core}
function Health([string]$url){return @{ready=$script:ready;code=200}}
function powershell.exe {
 param([Parameter(ValueFromRemainingArguments=$true)]$CommandArgs)
 $script:invocations++;$script:lastArgs=$CommandArgs
 if($script:simulateFailure){$global:LASTEXITCODE=5;return}
 Remove-Item -LiteralPath (Join-Path $Control 'stop.requested') -ErrorAction SilentlyContinue
 $script:ready=$true;$script:core.Settings.Enabled=$true;$global:LASTEXITCODE=0
}
try{
 Start-Web;Assert ($script:invocations -eq 0) 'healthy existing server restarted'
 $script:ready=$false;New-Item -ItemType File (Join-Path $Control 'stop.requested') | Out-Null
 Start-Web;Assert ($script:invocations -eq 1 -and -not(Test-Path (Join-Path $Control 'stop.requested'))) 'verified controller did not recover graceful stop marker'
 Assert ($script:lastArgs -contains 'Start' -and $script:lastArgs -contains $OwnerSid -and $script:lastArgs -contains $AppRoot) 'controller owner/root/action arguments missing'
 $script:core.Settings.Enabled=$false;Start-Web;Assert ($script:invocations -eq 2) 'disabled startup not re-enabled'
 $script:ready=$false;$script:core.Actions.Arguments='foreign';$blocked=$false;try{Start-Web}catch{$blocked=$true};Assert ($blocked -and $script:invocations -eq 2) 'foreign action executed';$script:core.Actions.Arguments=$expected
 @{OwnerSid='foreign';AppRoot=$AppRoot}|ConvertTo-Json|Set-Content $marker
 $blocked=$false;try{Start-Web}catch{$blocked=$true};Assert ($blocked -and $script:invocations -eq 2) 'foreign owner executed'
 @{OwnerSid=$OwnerSid;AppRoot=$AppRoot}|ConvertTo-Json|Set-Content $marker
 $script:simulateFailure=$true;$blocked=$false;try{Start-Web}catch{$blocked=$true};Assert $blocked 'controller failure accepted'
 # Check the actual host status function: an unrelated HTTP200 is not readiness.
 $script:body='provider notice';function Read-Task{return $script:core};function Invoke-WebRequest {param([switch]$UseBasicParsing,$Uri,$TimeoutSec) return [pscustomobject]@{StatusCode=200;Content=$script:body}}
 @{phase='ready';port=8795;updated='fixture'}|ConvertTo-Json|Set-Content (Join-Path $Control 'status.json')
 Assert (-not(Show-Status)) 'unrelated HTTP200 accepted'
 $script:body='<title>URS AI REPORT SYSTEM</title>';Assert (Show-Status) 'actual URS marker rejected'
 $source=Get-Content (Join-Path $repo 'WINDOWS-AUTOSTART.ps1') -Raw
 Assert ($source -match "else\{Show-Info \('아직 서버 실행을 확인하지 못했습니다\.[^\r\n]*;exit 1\}") 'startup timeout can return success'
 Assert ($source -match "로컬 응답을 확인하지 못했습니다\.[^\r\n]*;exit 1\}") 'status failure can return success'
 Write-Output ('PASS '+$Pass+': real Start-Web/Show-Status functions; healthy skip, owned controller resume/disabled recovery, foreign task/owner rejection, failed controller blocks, HTTP200 marker, honest failure exits. Scheduler/ACL/network/controller process mocked; native Windows boot unverified.')
}finally{Remove-Item -LiteralPath $temp -Recurse -Force}

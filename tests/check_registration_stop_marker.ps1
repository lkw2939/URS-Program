param([int]$Pass=1)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;$t=$null;$e=$null
$ast=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'WINDOWS-AUTOSTART.ps1'),[ref]$t,[ref]$e)
if($e){throw 'script syntax failed'}
$fn=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Enable-RegisteredHost'},$true);Invoke-Expression $fn.Extent.Text
$Control=Join-Path ([IO.Path]::GetTempPath()) ('URS-Marker-Fixture-'+[guid]::NewGuid().ToString('N'));$TaskName='URS-Web-8795';$script:enabled=0
New-Item -ItemType Directory $Control|Out-Null
function Enable-ScheduledTask {param($TaskPath,$TaskName) if($TaskPath -ne [string][char]92 -or $TaskName -ne 'URS-Web-8795'){throw 'wrong task'};$script:enabled++}
function Start-ScheduledTask {throw 'must not start active server'}
function Stop-ScheduledTask {throw 'must not stop active server'}
try{
 Set-Content (Join-Path $Control 'stop.requested') 'fixture old graceful stop'
 Set-Content (Join-Path $Control 'fixture-document') 'preserve fixture document'
 Enable-RegisteredHost
 if((Test-Path (Join-Path $Control 'stop.requested')) -or $script:enabled -ne 1 -or (Get-Content (Join-Path $Control 'fixture-document')) -ne 'preserve fixture document'){throw 'marker or preservation failed'}
 Enable-RegisteredHost;if($script:enabled -ne 2){throw 'repeat failed'}
 $branches=$ast.FindAll({param($n) $n -is [Management.Automation.Language.IfStatementAst] -and $n.Clauses[0].Item1.Extent.Text -match "Action -eq 'Register'"},$true)
 foreach($branch in $branches){if($branch.Clauses[0].Item2.Extent.Text -notmatch 'Enable-RegisteredHost'){throw 'registration branch leaves old stop marker'}}
 Write-Output 'PASS targeted marker correction: real helper clears only old stop marker, enables owned task, repeats safely, preserves fixture document, no start/stop; both Register branches invoke it. Native scheduler mocked.'
}finally{Remove-Item -LiteralPath $Control -Recurse -Force}

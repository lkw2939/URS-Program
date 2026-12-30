param([int]$Pass=1)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$t=$null;$e=$null;$ast=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'WINDOWS-AUTOSTART.ps1'),[ref]$t,[ref]$e)
if($e -or -not $ast.ParamBlock){throw 'bad host script entry'}
foreach($name in @('Register-HostTask','Read-Task')){
 $fn=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name},$true)
 if(-not $fn){throw ('missing '+$name)};Invoke-Expression $fn.Extent.Text
}
function Assert($v,[string]$m){if(-not $v){throw $m}}
$AppRoot='fixture-app';$PythonW='fixture-pythonw';$TaskName='URS-Web-8795';$Description='fixture owned task';$ExpectedArguments='fixture-helper --port 8795';$script:registered=$null;$script:calls=@();$script:bad=$false
function New-ScheduledTaskAction {param($Execute,$Argument,$WorkingDirectory) return [pscustomobject]@{Execute=$Execute;Arguments=$Argument;WorkingDirectory=$WorkingDirectory}}
function New-ScheduledTaskTrigger {param([switch]$AtStartup) Assert $AtStartup 'not boot trigger';return [pscustomobject]@{Delay='';AtStartup=$true}}
function New-ScheduledTaskSettingsSet {param([switch]$StartWhenAvailable,$ExecutionTimeLimit,$RestartCount,$RestartInterval,$MultipleInstances,[switch]$AllowStartIfOnBatteries,[switch]$DontStopIfGoingOnBatteries)
 Assert ($ExecutionTimeLimit -eq [TimeSpan]::Zero -and $RestartCount -eq 999 -and $RestartInterval -eq [TimeSpan]::FromMinutes(1) -and $MultipleInstances -eq 'IgnoreNew' -and $StartWhenAvailable -and $AllowStartIfOnBatteries -and $DontStopIfGoingOnBatteries) 'unsafe task settings'
 return [pscustomobject]@{ExecutionTimeLimit='PT0S';Enabled=$true}
}
function New-ScheduledTaskPrincipal {param($UserId,$LogonType,$RunLevel)
 Assert ($UserId -eq 'S-1-5-19' -and $LogonType -eq 'ServiceAccount' -and $RunLevel -eq 'Limited') 'wrong requested principal'
 return [pscustomobject]@{UserId=if($script:bad){'S-1-5-18'}else{$UserId};LogonType=$LogonType;RunLevel=$RunLevel}
}
function New-ScheduledTask {param($Action,$Trigger,$Settings,$Principal,$Description) return [pscustomobject]@{Actions=$Action;Triggers=@($Trigger);Settings=$Settings;Principal=$Principal;Description=$Description;State='Ready'}}
function Register-ScheduledTask {param($TaskPath,$TaskName,$InputObject,[switch]$Force)
 Assert ($TaskPath -eq [string][char]92 -and $TaskName -eq 'URS-Web-8795' -and $Force) 'wrong root path/name'
 $script:calls+='register';$script:registered=$InputObject
}
function Get-ScheduledTask {param($TaskPath,$TaskName,$ErrorAction) Assert ($TaskPath -eq [string][char]92) 'wrong root query';return $script:registered}
function Start-ScheduledTask {throw 'register-only started a process'}
function Stop-ScheduledTask {throw 'register-only stopped a process'}
function Disable-ScheduledTask {throw 'register-only disabled a process'}
$result=Register-HostTask
Assert ($script:calls.Count -eq 1 -and $result.Triggers[0].AtStartup -and $result.Triggers[0].Delay -eq 'PT20S') 'registration failed'
Assert ($result.Actions.Execute -eq $PythonW -and $result.Actions.Arguments -eq $ExpectedArguments -and $result.Principal.UserId -eq 'S-1-5-19') 'wrong saved executable/identity'
$script:bad=$true;$blocked=$false;try{Register-HostTask|Out-Null}catch{$blocked=$true};Assert $blocked 'bad returned principal accepted'
# Inspect the actual Register branches, including the early exit before $Action=Start.
$branches=$ast.FindAll({param($n) $n -is [Management.Automation.Language.IfStatementAst] -and $n.Clauses[0].Item1.Extent.Text -match "Action -eq 'Register'"},$true)
Assert ($branches.Count -eq 2) 'missing registration-only branch'
foreach($branch in $branches){
 $body=$branch.Clauses[0].Item2
 Assert ($body.FindAll({param($n) $n -is [Management.Automation.Language.ExitStatementAst]},$true).Count -eq 1) 'register falls through into start'
 $commands=$body.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)
 foreach($command in $commands){Assert ($command.GetCommandName() -notin @('Start-ScheduledTask','Stop-ScheduledTask','Disable-ScheduledTask','Register-HostTask')) 'registration branch interrupts active task'}
}
Write-Output ('PASS '+$Pass+': actual registration function saved boot/delay20/LocalService/limit0/retry/IgnoreNew/action and one-backslash root, refused unexpected saved principal; actual Register branches exit before starting/stopping. Windows task cmdlets mocked; active PC and reboot not verified.')

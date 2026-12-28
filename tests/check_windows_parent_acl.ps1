param([Parameter(Mandatory=$true)][string]$Controller)
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile($Controller,[ref]$tokens,[ref]$errors)
if($errors.Count){$errors | Format-List | Out-Host;throw 'PowerShell syntax failed'}
$function=$ast.FindAll({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Grant-ParentMetadata'},$true)
if($function.Count -ne 1){throw 'Metadata helper missing'}
# Run only this extracted helper with an ACL-command stub. No native ACL is changed.
Invoke-Expression $function[0].Extent.Text
$global:AclCalls=[Collections.Generic.List[object]]::new()
$global:AclExit=0
function global:icacls.exe {
    $global:AclCalls.Add(@{Path=$args[0];Arguments=@($args[1..($args.Count-1)])})
    $global:LASTEXITCODE=$global:AclExit
}
$fixtureHome=Join-Path ([IO.Path]::GetTempPath()) ('urs-acl-fixture-'+[guid]::NewGuid().ToString('N'))
try {
    $app=Join-Path $fixtureHome 'AppData/Local/URS-Program'
    $python=Join-Path $fixtureHome 'AppData/Local/Programs/Python/Python312'
    New-Item -ItemType Directory -Path $app,$python -Force | Out-Null
    Grant-ParentMetadata @($app,$python)
    if($AclCalls.Count -eq 0){throw 'No ACL calls'}
    if(@($AclCalls.Path | Select-Object -Unique).Count -ne $AclCalls.Count){throw 'Ancestors were not deduplicated'}
    if((Join-Path $fixtureHome 'AppData') -notin $AclCalls.Path){throw 'The reported AppData ancestor was missed'}
    foreach($call in $AclCalls){
        if($call.Arguments.Count -ne 3 -or $call.Arguments[0] -ne '/grant' -or $call.Arguments[1] -ne '*S-1-5-19:(RA,REA,X,S)' -or $call.Arguments[2] -ne '/Q'){throw 'Unexpected or broad ACL arguments'}
        if($call.Path -in @($app,$python)){throw 'Descendant subtree accidentally targeted'}
    }
    $AclCalls.Clear();$global:AclExit=5;$thrown=$false
    try{Grant-ParentMetadata @($app)}catch{$thrown=$true}
    if(-not $thrown -or $AclCalls.Count -ne 1){throw 'ACL error was not fail-fast'}
    Write-Output 'PASS: controller syntax, actual metadata helper calls, AppData ancestor, deduplication, exact-only RA/REA/X/S with no recursion/inheritance/content rights, fail-fast ACL failure. Native Windows ACL is not exercised.'
}finally{Remove-Item -LiteralPath $fixtureHome -Recurse -Force -ErrorAction SilentlyContinue}

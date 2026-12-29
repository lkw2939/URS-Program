param([int]$Pass=1)
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
$path=Join-Path $repo 'WINDOWS-ZROK.ps1'
$tokens=$null;$errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($path,[ref]$tokens,[ref]$errors)
if($errors){throw ($errors | Out-String)}
$functions=@('Write-Json','Check-Owner','New-ShareRegistry','Install-Profile','Read-Task','Local-Task','Health','State-Text')
foreach($name in $functions){$fn=$ast.Find({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name},$true);if(-not $fn){throw ('missing function '+$name)};Invoke-Expression $fn.Extent.Text}
function Assert($value,[string]$reason){if(-not $value){throw $reason}}
$OwnerSid='S-1-5-21-fixture';$ShareName='fixture-urs';$AppRoot='fixture-app';$PublicUrl='https://fixture-urs.shares.zrok.io/';$TaskName='URS-Zrok-8795';$Description="URS zrok LocalService agent v1; owner=$OwnerSid; name=$ShareName";$Exe='fixture-zrok.exe';$Arguments='agent start --console-address 127.0.0.1 --console-start-port 8899 --console-end-port 8899'
$temp=Join-Path ([IO.Path]::GetTempPath()) ('URS-Zrok-Fixture-'+[guid]::NewGuid().ToString('N'))
$source=Join-Path $temp 'source';$destination=Join-Path $temp 'service-profile';New-Item -ItemType Directory -Path (Join-Path $source 'identities') -Force | Out-Null
$script:aclCalls=@()
function Private-Path([string]$path,[string]$serviceRights){Assert (-not(Test-Path -LiteralPath (Join-Path $path 'environment.json'))) 'credentials copied before protection';$script:aclCalls+=@{path=$path;rights=$serviceRights}}
try{
 Write-Json (Join-Path $source 'metadata.json') @{v='v0.4'}
 Write-Json (Join-Path $source 'config.json') @{apiEndpoint='https://api-v2.zrok.io'}
 Write-Json (Join-Path $source 'environment.json') @{accountToken='fixture-private-token-only';zitiIdentity='fixture-id';apiEndpoint='https://api-v2.zrok.io'}
 Write-Json (Join-Path $source 'identities/fixture-id.json') @{identity='fixture-private-identity-only'}
 Write-Json (Join-Path $source 'agent-registry.json') @{v='3';public_shares=@(@{request=@{target='http://other.invalid'}})}
 $original=(Get-FileHash -LiteralPath (Join-Path $source 'environment.json')).Hash
 Install-Profile $source $destination
 Assert ($script:aclCalls.Count -eq 1 -and $script:aclCalls[0].rights -eq 'M') 'profile protection not applied'
 Assert ((Get-FileHash -LiteralPath (Join-Path $destination 'environment.json')).Hash -eq $original) 'existing account identity not preserved'
 $bytes=[IO.File]::ReadAllBytes((Join-Path $destination 'agent-registry.json'));Assert (-not($bytes[0] -eq 239 -and $bytes[1] -eq 187 -and $bytes[2] -eq 191)) 'Go JSON must not have UTF8 BOM'
 $registry=Get-Content -Raw (Join-Path $destination 'agent-registry.json') | ConvertFrom-Json
 Assert ($registry.v -eq '3' -and $registry.public_shares.Count -eq 1 -and $registry.private_accesses.Count -eq 0 -and $registry.private_shares.Count -eq 0) 'unexpected additional shares'
 $request=$registry.public_shares[0].request
 Assert ($request.target -eq 'http://127.0.0.1:8795' -and $request.backend_mode -eq 'proxy' -and $request.closed -eq $false -and $request.name_selections.Count -eq 1 -and $request.name_selections[0].namespace_token -eq 'public' -and $request.name_selections[0].name -eq $ShareName) 'reserved URS request mismatch'
 Assert (-not((Get-Content -Raw (Join-Path $destination 'agent-registry.json')) -match 'fixture-private')) 'account secret leaked into share registry'
 # Re-install preserves service-owned native agent state and original source identity.
 $saved=Join-Path $destination 'agent-registry.json';Write-Json $saved @{v='3';public_shares=@();fixture='saved native registry'};$savedHash=(Get-FileHash $saved).Hash
 Write-Json (Join-Path $destination 'identities/fixture-id.json') @{identity='service-generated-fixture-identity'};$serviceIdentity=(Get-FileHash (Join-Path $destination 'identities/fixture-id.json')).Hash
 Install-Profile $source $destination
 Assert ((Get-FileHash $saved).Hash -eq $savedHash) 'existing native registry overwritten'
 Assert ((Get-FileHash (Join-Path $destination 'identities/fixture-id.json')).Hash -eq $serviceIdentity) 'service identity overwritten'
 Assert ((Get-FileHash (Join-Path $source 'environment.json')).Hash -eq $original) 'original account changed'
 $foreign=Join-Path $temp 'foreign';New-Item -ItemType Directory $foreign | Out-Null
 $blocked=$false;try{Install-Profile $source $foreign}catch{$blocked=$true};Assert $blocked 'unknown profile accepted';Assert (-not(Test-Path (Join-Path $foreign 'environment.json'))) 'foreign profile modified'
 $broken=Join-Path $temp 'broken';New-Item -ItemType Directory $broken | Out-Null;$blocked=$false;try{Install-Profile $broken (Join-Path $temp 'never-created')}catch{$blocked=$true};Assert $blocked 'missing source accepted';Assert (-not(Test-Path (Join-Path $temp 'never-created'))) 'incomplete source created service profile'
 $script:fakeTask=[pscustomobject]@{Description=$Description;Actions=[pscustomobject]@{Execute=$Exe;Arguments=$Arguments}}
 function Get-ScheduledTask {param($TaskPath,$TaskName,$ErrorAction) return $script:fakeTask}
 Assert ((Read-Task).Description -eq $Description) 'own task rejected'
 $script:fakeTask.Description='someone else';$blocked=$false;try{Read-Task | Out-Null}catch{$blocked=$true};Assert $blocked 'foreign task accepted'
 $script:fakeTask.Description="URS unattended LocalService host v1; owner=$OwnerSid";Assert ((Local-Task).Description -match 'URS unattended') 'existing web task unavailable'
 $script:fakeTask.Description='someone else';$blocked=$false;try{Local-Task | Out-Null}catch{$blocked=$true};Assert $blocked 'foreign web task accepted'
 $script:mockHttp=200;$script:body='<title>URS AI REPORT SYSTEM</title>'
 class FixtureHttpError : System.Exception { [object]$Response;FixtureHttpError([int]$code){$this.Response=[pscustomobject]@{StatusCode=$code}} }
 function Invoke-WebRequest {param($UseBasicParsing,$Headers,$TimeoutSec,$Uri) if($script:mockHttp -ne 200){throw [FixtureHttpError]::new($script:mockHttp)};return [pscustomobject]@{StatusCode=200;Content=$script:body}}
 # Health calls use a switch parameter; stub faithfully accepts it.
 function Invoke-WebRequest {param([switch]$UseBasicParsing,$Headers,$TimeoutSec,$Uri) Assert ($TimeoutSec -eq 5) 'unbounded health probe';if($script:mockHttp -ne 200){throw [FixtureHttpError]::new($script:mockHttp)};return [pscustomobject]@{StatusCode=200;Content=$script:body}}
 $local=Health 'http://127.0.0.1:8795/';Assert $local.ready 'real URS marker rejected'
 $script:mockHttp=404;$public=Health $PublicUrl;Assert (-not $public.ready -and $public.code -eq 404) 'zrok missing share not distinguished'
 $text=State-Text $local $public 'Ready';Assert ($text -match 'PC 내부 URS: 응답 확인' -and $text -match '공유가 아직 연결되지 않음' -and $text -match 'HTTP 404') 'missing-share reason unclear'
 $script:mockHttp=502;$gateway=Health $PublicUrl;Assert (-not $gateway.ready -and $gateway.code -eq 502) 'gateway failure became ready'
 $script:mockHttp=200;$script:body='provider notice';$notice=Health $PublicUrl;Assert (-not $notice.ready) 'provider HTTP 200 mistaken for URS'
 $text=State-Text @{ready=$false;code=0} $notice 'Running';Assert ($text -match 'PC 내부 URS: 응답 확인 안 됨' -and $text -match 'URS 화면은 미확인') 'task running mistaken for complete'
 $sourceText=Get-Content $path -Raw
 Assert (-not($sourceText -match '\$env:(HOME|USERPROFILE)\s*=')) 'system home reassigned'
 Write-Output ('PASS '+$Pass+': PS syntax + actual profile-copy/ownership/registry-no-BOM/preservation + task guard + local/public health distinction. No token/API/Windows ACL or scheduler used. Native Windows boot remains unverified.')
}finally{Remove-Item -LiteralPath $temp -Recurse -Force}

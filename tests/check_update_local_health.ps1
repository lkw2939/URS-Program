param([Parameter(Mandatory=$true)][string]$Url)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;$t=$null;$e=$null
$ast=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'WINDOWS-SHARING-UPDATE.ps1'),[ref]$t,[ref]$e)
if($e){throw 'bad updater syntax'}
$fn=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Update-Health'},$true);Invoke-Expression $fn.Extent.Text
[Net.WebRequest]::DefaultWebProxy=[Net.WebProxy]::new('http://127.0.0.1:9')
if(-not(Update-Health $Url)){throw 'real local URS was not detected with broken default proxy'}
if(Update-Health ($Url+'not-a-urs-route')){throw 'non-URS HTTP response accepted'}
Write-Output 'PASS real HTTP: loopback bypasses only this process default proxy; URS marker required.'

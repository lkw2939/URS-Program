param(
    [Parameter(Mandatory=$true)][string]$SourceBase,
    [string]$AppRoot=(Join-Path $env:LOCALAPPDATA 'URS-Program')
)
$ErrorActionPreference='Stop'
try {
    if($SourceBase -notmatch '^https://raw\.githubusercontent\.com/lkw2939/URS-Program/[0-9a-f]{40}$'){throw '정확한 URS 패치 버전 주소가 필요합니다.'}
    if(-not(Test-Path -LiteralPath (Join-Path $AppRoot 'urs\workspace.py'))){throw '이 PC의 URS 설치 폴더를 찾지 못했습니다.'}
    $stage=Join-Path $env:TEMP ('URS-UI-'+[guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $stage | Out-Null
    Invoke-WebRequest -UseBasicParsing ($SourceBase+'/docs/woodo-ui-patch.json') -OutFile (Join-Path $stage 'manifest.json')
    $manifest=Get-Content -LiteralPath (Join-Path $stage 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $expected=@('static/index.html','static/app.js','static/app.css')
    if($manifest.files.Count -ne 3){throw 'UI 패치 파일 목록이 올바르지 않습니다.'}
    foreach($name in $expected){
        $item=@($manifest.files | Where-Object {$_.path -eq $name})
        if($item.Count -ne 1){throw '허용된 UI 파일만 패치할 수 있습니다.'}
        $target=Join-Path $AppRoot $name
        $original=(Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
        if($original -ne $item[0].sha256 -and $item[0].accepted_previous -notcontains $original){throw ('로컬 수정이 있는 파일은 교체하지 않았습니다: '+$name)}
        $download=Join-Path $stage ([IO.Path]::GetFileName($name))
        Invoke-WebRequest -UseBasicParsing ($SourceBase+'/'+$name) -OutFile $download
        if((Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash.ToLowerInvariant() -ne $item[0].sha256){throw ('다운로드 확인 실패: '+$name)}
    }
    $changed=@($manifest.files | Where-Object {(Get-FileHash -LiteralPath (Join-Path $AppRoot $_.path) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $_.sha256})
    if($changed.Count -eq 0){Write-Host '이미 같은 UI 패치가 적용돼 있습니다. 브라우저에서 Ctrl+F5를 누르세요.' -ForegroundColor Green;exit 0}
    $backup=Join-Path $AppRoot ('.runtime\ui-backups\'+[guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    foreach($name in $expected){Copy-Item -LiteralPath (Join-Path $AppRoot $name) -Destination (Join-Path $backup ([IO.Path]::GetFileName($name)))}
    $copied=@()
    try {
        foreach($name in $expected){
            # Recheck immediately before replacing; do not discard concurrent local edits.
            $item=@($manifest.files | Where-Object {$_.path -eq $name})[0]
            $current=(Get-FileHash -LiteralPath (Join-Path $AppRoot $name) -Algorithm SHA256).Hash.ToLowerInvariant()
            if($current -ne $item.sha256 -and $item.accepted_previous -notcontains $current){throw ('적용 중 파일이 변경됐습니다: '+$name)}
            Copy-Item -LiteralPath (Join-Path $stage ([IO.Path]::GetFileName($name))) -Destination (Join-Path $AppRoot $name)
            $copied+=,$name
            if((Get-FileHash -LiteralPath (Join-Path $AppRoot $name) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $item.sha256){throw ('적용 확인 실패: '+$name)}
        }
    }catch{
        foreach($name in $copied){Copy-Item -LiteralPath (Join-Path $backup ([IO.Path]::GetFileName($name))) -Destination (Join-Path $AppRoot $name)}
        throw
    }
    Write-Host 'WOODO 로고·정렬 UI 파일 적용 완료. 브라우저에서 Ctrl+F5를 누르세요.' -ForegroundColor Green
    Write-Host ('이전 UI 보관 위치: '+$backup)
    Write-Host '계정 권한·보고서·DB·프롬프트는 변경하지 않았습니다. 실제 웹 화면은 새로고침 후 확인해야 합니다.'
}catch{Write-Host ('UI 패치 미완료: '+$_.Exception.Message) -ForegroundColor Red;exit 1}
finally{if($stage -and (Test-Path -LiteralPath $stage)){Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue}}

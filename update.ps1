<#
  MeowD reader 업데이트 — GitHub 공개 repo에서 최신 파일을 받아 적용합니다.
  - 엔진(md_view.py) 등 변경분만 받아 덮어씀 (바이트 비교, 변경 없으면 건드리지 않음).
  - main 의 최신 커밋 하나를 정해 전부 그 커밋에서 받고, GitHub 이 알려준 git 해시와 대조함.
    하나라도 못 받거나 해시가 다르면 아무 파일도 바꾸지 않고 오류로 끝남.
  - 런처(.cs)나 아이콘이 바뀌었거나 exe 가 없거나 더 오래됐을 때만 자동 재빌드 + 아이콘 캐시 새로고침.
  - 파일 연결(register)은 건드리지 않음 → 사용자가 지정한 기본 연결 유지.
  - editor.txt 도 건드리지 않음 → 사용자가 고른 편집기 유지. 저장소에는 견본 editor.example.txt 만 둠
    (저장소에 editor.txt 가 있으면 예전 update.ps1 이 사용자의 것을 그것으로 덮어씀).
#>

$ErrorActionPreference = 'Stop'
$repo  = 'sooneeujuro/MeowD_reader'
$here  = $PSScriptRoot
$files = @('md_view.py','launcher.cs','md_edit.cs','build.ps1','register.ps1','unregister.ps1','update.ps1','editor.example.txt','icon.ico',
           'vendor/LICENSE-MathJax.txt','vendor/README.md')
$bundle = 'vendor/tex-svg.js'    # MathJax 번들(2MB): 없거나 저장소의 것과 다를 때만 받음

# git 이 파일 내용에 매기는 해시: SHA-1("blob <길이>\0" + 내용)
function Get-GitBlobHash([string]$path) {
    $body = [System.IO.File]::ReadAllBytes($path)
    $head = [System.Text.Encoding]::ASCII.GetBytes("blob $($body.Length)`0")
    $sha1 = [System.Security.Cryptography.SHA1]::Create()
    [void]$sha1.TransformBlock($head, 0, $head.Length, $null, 0)
    [void]$sha1.TransformFinalBlock($body, 0, $body.Length)
    return [System.BitConverter]::ToString($sha1.Hash).Replace('-', '').ToLowerInvariant()
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('meowd_upd_' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Force $tmp | Out-Null

$changed = @()
try {
    try {
        $commit = Invoke-RestMethod "https://api.github.com/repos/$repo/commits/main" -UseBasicParsing
        $tree   = Invoke-RestMethod "https://api.github.com/repos/$repo/git/trees/$($commit.commit.tree.sha)?recursive=1" -UseBasicParsing
        $expected = @{}
        foreach ($entry in $tree.tree) { $expected[$entry.path] = $entry.sha }
        if (-not $commit.sha -or -not $expected['update.ps1']) { throw 'GitHub 응답에서 파일 목록을 찾을 수 없습니다.' }

        $localBundle = Join-Path $here $bundle
        if (-not (Test-Path $localBundle) -or (Get-GitBlobHash $localBundle) -ne $expected[$bundle]) { $files += $bundle }
        $files = @($files | Where-Object { $expected[$_] })    # 저장소에서 없어진 파일은 제외
        foreach ($f in $files) {
            $dst = Join-Path $tmp $f
            New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
            Invoke-WebRequest "https://raw.githubusercontent.com/$repo/$($commit.sha)/$f" -OutFile $dst -UseBasicParsing
            if ((Get-GitBlobHash $dst) -ne $expected[$f]) { throw "$f 의 내용이 저장소의 해시와 다릅니다." }
        }
    } catch {
        $reason = $_.Exception.Message
        # GitHub 은 같은 IP 에서 온 익명 요청 수를 시간당으로 제한함
        if ($reason -match '\b(403|429)\b') { $reason += ' (GitHub 요청 한도일 수 있으니 한 시간쯤 뒤에 다시 실행해 보세요.)' }
        throw "업데이트 실패 — 아무 파일도 바꾸지 않았습니다. $reason"
    }

    foreach ($f in $files) {
        $dst = Join-Path $tmp $f
        $local = Join-Path $here $f
        $same = (Test-Path $local) -and ((Get-FileHash $dst).Hash -eq (Get-FileHash $local).Hash)
        if (-not $same) {
            New-Item -ItemType Directory -Force (Split-Path $local) | Out-Null
            Copy-Item $dst $local -Force
            $changed += $f
        }
    }
} finally {
    try { [System.IO.Directory]::Delete($tmp, $true) } catch {}
}

# 바뀐 파일이 있으면 exe 의 시각과 상관없이 빌드하고,
# 지난번 빌드가 실패했으면 이번에 바뀐 파일이 없어도 다시 빌드함
function Test-Stale([string]$exe, [string[]]$sources) {
    $exe = Join-Path $here $exe
    if (-not (Test-Path $exe)) { return $true }
    $built = (Get-Item $exe).LastWriteTimeUtc
    return [bool]($sources | ForEach-Object { Join-Path $here $_ } | Where-Object {
        (Test-Path $_) -and (Get-Item $_).LastWriteTimeUtc -gt $built })
}
$rebuild = [bool]($changed | Where-Object { $_ -in 'launcher.cs','md_edit.cs','icon.ico' }) -or
    (Test-Stale 'md_view.exe' 'launcher.cs','icon.ico') -or
    (Test-Stale 'md_edit.exe' 'md_edit.cs')

if ($changed.Count -eq 0 -and -not $rebuild) {
    Write-Host "✔ 이미 최신입니다." -ForegroundColor Green
    return
}
if ($changed.Count) { Write-Host ("↻ 갱신됨: " + ($changed -join ', ')) -ForegroundColor Cyan }

if ($rebuild) {
    Write-Host "런처/아이콘이 바뀌었거나 exe 가 없거나 오래됨 → 재빌드"
    & (Join-Path $here 'build.ps1')
    Add-Type -Namespace Win32 -Name Shell -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("shell32.dll")]
public static extern void SHChangeNotify(int eventId, int flags, System.IntPtr item1, System.IntPtr item2);
'@
    [Win32.Shell]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
    Start-Process ie4uinit.exe -ArgumentList '-show' -WindowStyle Hidden
}

Write-Host "✔ 업데이트 완료. .md 를 다시 열면 반영됩니다." -ForegroundColor Green

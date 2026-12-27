#requires -Version 5.1
<#
.SYNOPSIS
从 probe-classroom.mjs 生成的 probe.json 里挑选视频直链，下载后提取音轨，随后删除视频。

.DESCRIPTION
- 优先尝试 .mp4，其次 .m3u8；失败自动换下一条候选（最多 -MaxCandidates 条）。
- 没有系统 ffmpeg 时，用 Python 的 pip 把便携版 imageio-ffmpeg 安装到 <OutDir>\pylib。
- 成功后写出 <OutDir>\lecture_audio.m4a 和 <OutDir>\audio_ready.json，并删除临时视频。
- 输入 URL 含 auth_key，本脚本不会把它写进 audio_ready.json。

.EXAMPLE
& "<SKILL_DIR>\scripts\download-and-extract-audio.ps1" -ProbeJson "<work>\probe.json" -OutDir "<work>\course"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ProbeJson,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [int]$MaxCandidates = 4,
    [string]$FfmpegPath = ''
)

$ErrorActionPreference = 'Stop'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Protect-Secret {
    param([string]$Text)
    return [regex]::Replace($Text, '(?i)([?&](?:auth_key|jwt_token|token)=)[^&\s]+', '$1***')
}

function Get-PythonPath {
    $candidates = @()
    foreach ($name in @('python', 'python3', 'py')) {
        foreach ($cmd in @(Get-Command $name -All -ErrorAction SilentlyContinue)) {
            $exePath = if ($cmd.Source) { $cmd.Source } else { $cmd.Definition }
            if (-not $exePath) { continue }
            $extraArgs = @()
            if ($name -eq 'py') { $extraArgs = @('-3') }
            $candidates += @{ Exe = [string]$exePath; Args = $extraArgs }
        }
    }
    $fallbacks = @(
        (Join-Path $env:LOCALAPPDATA 'Python\bin\python.exe'),
        (Join-Path $env:USERPROFILE 'AppData\Local\Python\bin\python.exe')
    )
    foreach ($p in $fallbacks) {
        if ($p -and (Test-Path -LiteralPath $p)) { $candidates += @{ Exe = $p; Args = @() } }
    }

    $seen = @{}
    foreach ($cand in $candidates) {
        $exePath = [string]$cand.Exe
        if (-not $exePath -or $seen.ContainsKey($exePath)) { continue }
        $seen[$exePath] = $true
        if (-not (Test-Path -LiteralPath $exePath)) { continue }
        $extraArgs = @($cand.Args)
        $ver = & $exePath @extraArgs -c "import sys; print(sys.version_info[0])" 2>$null
        if ($LASTEXITCODE -eq 0 -and (($ver -join '') -match '^3')) {
            return @{ Exe = $exePath; Args = $extraArgs }
        }
    }
    return $null
}

function Get-Ffmpeg {
    param(
        [string]$Requested,
        [string]$WorkDir,
        [string]$PythonExe,
        [string[]]$PythonArgs
    )
    if ($Requested -and (Test-Path -LiteralPath $Requested)) {
        return (Resolve-Path -LiteralPath $Requested).Path
    }
    $cmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $pylib = Join-Path $WorkDir 'pylib'
    $existing = Get-ChildItem -Path $pylib -Recurse -Filter 'ffmpeg*.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($existing) { return $existing.FullName }
    if (-not $PythonExe) {
        throw '没有找到 ffmpeg，也没有找到 Python 来安装便携版；请先安装 ffmpeg，或用 -FfmpegPath 指定 ffmpeg.exe。'
    }

    New-Item -ItemType Directory -Force -Path $pylib | Out-Null
    $argsList = @($PythonArgs)
    $pipOut = & $PythonExe @argsList -m pip install --disable-pip-version-check --target $pylib imageio-ffmpeg -q 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw ("安装便携 ffmpeg 失败（pip exit $LASTEXITCODE）：" + ($pipOut -join ' '))
    }
    $ff = Get-ChildItem -Path $pylib -Recurse -Filter 'ffmpeg*.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $ff) { throw 'pip 安装完成，但未找到 imageio-ffmpeg 自带的 ffmpeg*.exe。' }
    return $ff.FullName
}

if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) {
    throw '找不到 curl.exe（Windows 10/11 通常自带）。请确认 PATH，或手动下载视频并转成 m4a。'
}
if (-not (Test-Path -LiteralPath $ProbeJson)) {
    throw "找不到 probe.json：$ProbeJson"
}

$OutDir = [System.IO.Path]::GetFullPath($OutDir)
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$probe = [System.IO.File]::ReadAllText($ProbeJson, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
$candidates = @($probe.candidates)
$mp4Candidates = @($candidates | Where-Object { $_.url -match '\.mp4(\?|$)' })
$hlsCandidates = @($candidates | Where-Object { $_.url -match '\.m3u8(\?|$)' })
$preferred = @($mp4Candidates + $hlsCandidates)
if ($preferred.Count -eq 0) {
    throw 'probe.json 里没有可下载的 .mp4 / .m3u8 候选。请重新运行 probe-classroom.mjs，确认视频页已打开并点击播放。'
}

$py = Get-PythonPath
$pyExe = $null
$pyArgs = @()
if ($py) {
    $pyExe = [string]$py.Exe
    $pyArgs = @($py.Args)
}
$ff = Get-Ffmpeg -Requested $FfmpegPath -WorkDir $OutDir -PythonExe $pyExe -PythonArgs $pyArgs
Write-Output "ffmpeg: $ff"

$videoPath = Join-Path $OutDir 'lecture.mp4'
$audioPath = Join-Path $OutDir 'lecture_audio.m4a'
$readyPath = Join-Path $OutDir 'audio_ready.json'
$limit = [Math]::Min($MaxCandidates, $preferred.Count)
if ($limit -lt 1) { $limit = 1 }

for ($i = 0; $i -lt $limit; $i++) {
    $cand = $preferred[$i]
    $url = [string]$cand.url
    if (-not $url) { continue }
    $isHls = ($url -match '\.m3u8(\?|$)')
    Write-Output ("尝试候选 {0}/{1}：score={2} duration={3} muted={4} type={5}" -f ($i + 1), $limit, $cand.score, $cand.duration, $cand.muted, $(if ($isHls) { 'hls' } else { 'mp4' }))

    foreach ($p in @($videoPath, $audioPath)) {
        if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force }
    }

    if ($isHls) {
        $ffErr = & $ff -hide_banner -loglevel error -y -i $url -vn -c:a copy $audioPath 2>&1
        if ($LASTEXITCODE -ne 0) { Write-Output ("HLS 直接提取失败：" + (Protect-Secret (($ffErr | Out-String).Trim()))) }
    } else {
        & curl.exe -L --fail --retry 3 --retry-delay 2 --connect-timeout 20 --speed-time 60 --speed-limit 1024 -sS -o $videoPath $url
        if ($LASTEXITCODE -ne 0) {
            Write-Output ("候选 {0} 下载失败（curl exit {1}），尝试下一条。" -f ($i + 1), $LASTEXITCODE)
            if (Test-Path -LiteralPath $videoPath) { Remove-Item -LiteralPath $videoPath -Force }
            continue
        }
        $videoFile = Get-Item -LiteralPath $videoPath -ErrorAction SilentlyContinue
        if (-not $videoFile -or $videoFile.Length -lt 4096) {
            Write-Output ("候选 {0} 文件不存在或小于 4KB，尝试下一条。" -f ($i + 1))
            if (Test-Path -LiteralPath $videoPath) { Remove-Item -LiteralPath $videoPath -Force }
            continue
        }
        Write-Output ("视频已下载：{0:N1} MB" -f ($videoFile.Length / 1MB))
        $ffErr = & $ff -hide_banner -loglevel error -y -i $videoPath -vn -c:a copy $audioPath 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Output ("直接复制音轨失败，将重编码：" + (Protect-Secret (($ffErr | Out-String).Trim())))
        }
    }

    $audioOk = (Test-Path -LiteralPath $audioPath) -and ((Get-Item -LiteralPath $audioPath).Length -gt 10240)
    if (-not $audioOk) {
        $source = if ($isHls) { $url } else { $videoPath }
        $ffErr = & $ff -hide_banner -loglevel error -y -i $source -vn -c:a aac -b:a 96k $audioPath 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Output ("重编码也失败：" + (Protect-Secret (($ffErr | Out-String).Trim())))
        }
        $audioOk = (Test-Path -LiteralPath $audioPath) -and ((Get-Item -LiteralPath $audioPath).Length -gt 10240)
    }

    if (-not $audioOk) {
        Write-Output ("候选 {0} 没有提取出可用音频，换下一条。" -f ($i + 1))
        foreach ($p in @($videoPath, $audioPath)) {
            if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force }
        }
        continue
    }

    $audioInfoText = (& $ff -hide_banner -i $audioPath 2>&1 | Out-String)
    if ($audioInfoText -notmatch 'Audio:') {
        Write-Output ("候选 {0} 的音频文件里没有 Audio 流，换下一条。" -f ($i + 1))
        foreach ($p in @($videoPath, $audioPath)) {
            if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force }
        }
        continue
    }

    if (Test-Path -LiteralPath $videoPath) { Remove-Item -LiteralPath $videoPath -Force }
    $audioFile = Get-Item -LiteralPath $audioPath
    $segment = 'mp4'
    if ($isHls) { $segment = 'hls' }
    $info = [ordered]@{
        audio_path      = $audioFile.FullName
        audio_bytes     = $audioFile.Length
        candidate_index = $i
        segment         = $segment
        created_at      = (Get-Date).ToString('s')
    }
    [System.IO.File]::WriteAllText($readyPath, ($info | ConvertTo-Json), $utf8NoBom)
    Write-Output ("AUDIO_OK: {0} ({1:N1} MB)" -f $audioFile.FullName, ($audioFile.Length / 1MB))
    exit 0
}

throw ("已尝试 {0} 条候选，均未成功提取音频。若为 403/直链过期，请重新运行 probe-classroom.mjs 后立刻重试；若全部无音轨，请让用户提供有声版本。" -f $limit)

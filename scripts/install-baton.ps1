<#
Installs or updates a BATON release on Windows in a folder of its own, after checking its SHA-256 (FIRST-SETUP-001).

  powershell -ExecutionPolicy Bypass -File .\install-baton.ps1

-Version v0.3.0   this release instead of the newest one
-From FOLDER      take the wheel and SHA256SUMS from this folder; nothing is downloaded
-Destination DIR  where to install (default: baton-app in your user folder)
-Path Yes|No      whether `baton` may be added to your PATH; without it you are asked
Your settings, approvals and records are kept elsewhere and are not touched.
#>
[CmdletBinding()]
param([string]$Version, [string]$From, [string]$Destination = (Join-Path $HOME 'baton-app'), [ValidateSet('Ask', 'Yes', 'No')][string]$Path = 'Ask')
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # the progress bar makes Windows PowerShell download many times slower
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
# A relative folder would be written to the PATH as it is.
$Destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Destination)
$windows = [Environment]::OSVersion.Platform -eq 'Win32NT'

# Python 3.11 or newer. Running it also tells the Microsoft Store placeholder from a real one.
$python = $null
foreach ($candidate in @(@('py', '-3'), @('python'), @('python3'))) {
    if (-not (Get-Command $candidate[0] -CommandType Application -ErrorAction SilentlyContinue)) { continue }
    $rest = @($candidate | Select-Object -Skip 1)
    try { $found = & $candidate[0] @rest -X utf8 -c 'import sys; print(sys.executable if sys.version_info >= (3, 11) else str())' 2>$null } catch { continue }
    if ($LASTEXITCODE -eq 0 -and $found) { $python = "$found".Trim(); break }
}
if (-not $python) { throw 'Python 3.11 이상이 없습니다. https://www.python.org/downloads/ 에서 설치하고 새 터미널에서 다시 실행해 주세요.' }
Write-Host "Python: $python"

$work = Join-Path ([IO.Path]::GetTempPath()) ('baton-install-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
try {
    # 1. Get the release and check it.
    $sums = Join-Path $work 'SHA256SUMS'
    $address = 'https://github.com/keulreobeu/baton_ai/releases/' + $(if ($Version) { "download/$Version" } else { 'latest/download' })
    if ($From) { Copy-Item -LiteralPath (Join-Path $From 'SHA256SUMS') -Destination $sums }
    else { Invoke-WebRequest -UseBasicParsing -Uri "$address/SHA256SUMS" -OutFile $sums }
    $lines = @(Get-Content -LiteralPath $sums | Where-Object { $_ -match '^([0-9a-fA-F]{64}) [ *](baton_ai-[0-9A-Za-z.]+-py3-none-any\.whl)$' })
    if ($lines.Count -ne 1) { throw 'SHA256SUMS에서 BATON 설치 파일 하나를 찾지 못했습니다.' }
    $null = $lines[0] -match '^([0-9a-fA-F]{64}) [ *](.+)$'
    $expected = $Matches[1]; $name = $Matches[2]
    $wheel = Join-Path $work $name
    if ($From) { Copy-Item -LiteralPath (Join-Path $From $name) -Destination $wheel }
    else { Write-Host "받는 중: $name"; Invoke-WebRequest -UseBasicParsing -Uri "$address/$name" -OutFile $wheel }
    # Not Get-FileHash: Windows PowerShell started from PowerShell 7 does not find it.
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $actual = [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($wheel))) -replace '-', '' } finally { $sha.Dispose() }
    if ($actual -ne $expected) { throw '받은 파일이 SHA256SUMS와 달라 설치하지 않았습니다. 다시 받아 보고, 또 다르면 설치하지 마세요.' }
    Write-Host '파일 확인: SHA-256이 같습니다.'

    # 2. Install it in an environment of its own.
    $scripts = Join-Path $Destination $(if ($windows) { 'Scripts' } else { 'bin' })
    $own = Join-Path $scripts $(if ($windows) { 'python.exe' } else { 'python' })
    # Only a folder that this script made is updated, never the environment of a project or a checkout.
    $mark = Join-Path $Destination 'installed-by-baton.txt'
    if (-not (Test-Path -LiteralPath $mark)) {
        if ((Test-Path -LiteralPath $Destination) -and (Get-ChildItem -LiteralPath $Destination -Force | Select-Object -First 1)) { throw "$Destination 폴더가 비어 있지 않고 이 스크립트가 만든 폴더도 아닙니다. -Destination으로 다른 폴더를 정해 주세요." }
        New-Item -ItemType Directory -Force -Path $Destination | Out-Null
        Set-Content -LiteralPath $mark -Value 'install-baton.ps1' -Encoding ascii
    }
    if (-not (Test-Path -LiteralPath $own)) {
        & $python -m venv $Destination
        if ($LASTEXITCODE -ne 0) { throw 'Python 가상환경을 만들지 못했습니다.' }
    }
    & $own -m pip install --quiet --disable-pip-version-check --no-deps --no-index --force-reinstall $wheel
    if ($LASTEXITCODE -ne 0) { throw '설치하지 못했습니다. BATON을 쓰는 창이 열려 있으면 닫고 다시 실행해 주세요.' }
    & $own -X utf8 -m baton --help | Out-Null
    if ($LASTEXITCODE -ne 0) { throw '설치했지만 baton이 실행되지 않습니다.' }
    Write-Host "설치: $Destination ($name)"

    # 3. Only `baton` goes on the PATH, not the Python of this environment.
    $program = Join-Path $scripts $(if ($windows) { 'baton.exe' } else { 'baton' })
    $commands = Join-Path $Destination 'command'
    New-Item -ItemType Directory -Force -Path $commands | Out-Null
    Copy-Item -LiteralPath $program -Destination $commands -Force
    $command = Join-Path $commands (Split-Path -Leaf $program)
    $ready = $false
    if ($windows) {
        $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
        try {
            $current = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
            $ready = ($current -split ';') -contains $commands
            if (-not $ready -and $Path -eq 'Ask') { $Path = if ((Read-Host '어느 폴더에서든 baton을 쓸 수 있게 사용자 PATH에 더할까요? (예/아니요)') -in '예', 'yes', 'y') { 'Yes' } else { 'No' } }
            if (-not $ready -and $Path -eq 'Yes') {
                $longer = (@($current.TrimEnd(';'), $commands) | Where-Object { $_ }) -join ';'
                $key.SetValue('Path', $longer, 'ExpandString')
                # Tells Windows about the change, so that a new terminal sees it.
                [Environment]::SetEnvironmentVariable('BATON_INSTALL', '1', 'User'); [Environment]::SetEnvironmentVariable('BATON_INSTALL', $null, 'User')
                $ready = $true
            }
        } finally { $key.Close() }
    }
    $run = if ($ready) { 'baton' } else { "& '$command'" }
    Write-Host ''
    $before = $ErrorActionPreference; $ErrorActionPreference = 'Continue'  # a message of the program is no error of this script
    & $own -X utf8 -m baton setup --help 2>$null | Out-Null
    $guided = $LASTEXITCODE -eq 0; $ErrorActionPreference = $before
    if ($guided) { Write-Host "다음: 새 터미널을 열고 BATON을 쓸 프로젝트 폴더에서 실행해 주세요: $run setup" }
    else { Write-Host '이 버전에는 첫 설정 안내가 없습니다. 이어서 할 일: https://github.com/keulreobeu/baton_ai/blob/main/SETUP.md' }
} finally { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue }

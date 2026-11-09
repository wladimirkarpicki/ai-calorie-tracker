# Блокировка раундов CalSnap: один писатель в дереве проекта за раз.
#
# Зачем: плановые раунды (scheduler, target=new) и основная сессия делят
# один checkout. Без блокировки два писателя дают гонки git index.lock,
# перемежающиеся правки файлов и коммиты чужой незавершённой работы.
#
# Использование ( pwsh ):
#   .\scripts\round_lock.ps1 acquire round   # взять; exit 0 - взял, 1 - занято
#   .\scripts\round_lock.ps1 status          # кто держит и сколько
#   .\scripts\round_lock.ps1 release         # снять (idempotent)
#
# Протокол для любого пишущего агента (раунд, аудит, основная сессия):
#   1. acquire СВОЙ_ТИП. Если занято - выйти немедленно, ничего не писать.
#   2. ... работа ...
#   3. release ВСЕГДА на выходе, в том числе при ошибке.
# Занятый lock старше STALE_MINUTES (сессия-держатель умерла посреди
# раунда) отбирается: новый держатель обязан триажировать дерево перед
# работой (git status; грязное дерево - спасать по docs/26).
#
# Только чтение сессии (разбор issues, чтение файлов) lock НЕ берут:
# им писать некуда, gh работает вне дерева.

param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("acquire", "release", "status")]
    [string]$Action,
    [string]$Holder = "round"
)

$ErrorActionPreference = "Stop"
$LockDir = Join-Path $PSScriptRoot ".." | ForEach-Object { Join-Path (Resolve-Path $_) ".calsnap-round.lock" }
$StaleMinutes = 180

function Get-LockAgeMinutes {
    $file = Join-Path $LockDir "started-utc.txt"
    if (-not (Test-Path $file)) { return $null }
    $raw = Get-Content $file -Raw
    try { $started = [DateTime]::Parse($raw.Trim(), $null, [System.Globalization.DateTimeStyles]::RoundtripKind) }
    catch { return $null }
    return (( [DateTime]::UtcNow) - $started).TotalMinutes
}

function New-Lock {
    New-Item -ItemType Directory -Path $LockDir -ErrorAction Stop | Out-Null
}

switch ($Action) {
    "acquire" {
        $got = $false
        try {
            New-Lock
            $got = $true
        }
        catch {
            $age = Get-LockAgeMinutes
            if ($age -eq $null) { $age = 9999 }   # битый lock: считаем stale
            if ($age -gt $StaleMinutes) {
                Write-Host "lock stale after $([int]$age) min - stealing"
                Remove-Item $LockDir -Recurse -Force -ErrorAction SilentlyContinue
                try { New-Lock; $got = $true } catch { $got = $false }
            }
        }
        if (-not $got) {
            $holder = ""
            $hfile = Join-Path $LockDir "holder.txt"
            if (Test-Path $hfile) { $holder = Get-Content $hfile -Raw }
            $age = Get-LockAgeMinutes
            Write-Host "BUSY: held by $holder for $([int]$age) min"
            exit 1
        }
        [DateTime]::UtcNow.ToString("o") | Set-Content (Join-Path $LockDir "started-utc.txt")
        $Holder | Set-Content (Join-Path $LockDir "holder.txt")
        Write-Host "GOT lock as $Holder"
        exit 0
    }
    "release" {
        Remove-Item $LockDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "RELEASED"
        exit 0
    }
    "status" {
        if (-not (Test-Path $LockDir)) { Write-Host "FREE"; exit 0 }
        $holder = ""
        $hfile = Join-Path $LockDir "holder.txt"
        if (Test-Path $hfile) { $holder = (Get-Content $hfile -Raw).Trim() }
        $age = Get-LockAgeMinutes
        Write-Host "HELD by $holder for $([int]$age) min (stale limit $StaleMinutes)"
        exit 0
    }
}

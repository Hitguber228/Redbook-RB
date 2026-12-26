param(
    [string]$Tag = "v1.0.1",
    [string]$Repo = "Hitguber228/Redbook-RB",
    [string]$NotesFile = "",
    [string]$Title = "",
    [switch]$WindowsOnly
)

$ErrorActionPreference = "Stop"

# Подхват стандартного пути GitHub CLI, если терминал не был перезапущен после установки
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    $ghDefault = "C:\Program Files\GitHub CLI"
    if (Test-Path (Join-Path $ghDefault "gh.exe")) {
        $env:PATH = "$ghDefault;$env:PATH"
    } else {
        Write-Error "GitHub CLI (gh) не найден. Установите его: winget install --id GitHub.cli -e"
    }
}

gh auth status | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Сначала выполните вход в GitHub CLI:" -ForegroundColor Yellow
    Write-Host "  gh auth login --web" -ForegroundColor Cyan
    exit 1
}

if ($WindowsOnly) {
    $assets = @(
        "dist\windows\RedBookBelarus.exe",
        "dist\SHA256SUMS.txt"
    )
    if (-not $Title) {
        $Title = "RedBook Belarus $Tag — Windows Patch (Embedded GIS Map)"
    }
} else {
    $assets = @(
        "dist\windows\RedBookBelarus.exe",
        "dist\android\redbook-arm64-v8a.apk",
        "dist\android\redbook-x86_64.apk",
        "dist\SHA256SUMS.txt"
    )
    if (-not $Title) {
        $Title = "RedBook Belarus $Tag — Windows, Android & Emulator"
    }
}

if (-not $NotesFile) {
    $NotesFile = "docs\RELEASE_NOTES_$Tag.md"
}
if (-not (Test-Path $NotesFile)) {
    Write-Error "Не найден файл описания релиза: $NotesFile"
}

foreach ($file in $assets) {
    if (-not (Test-Path $file)) {
        Write-Error "Не найден файл релиза: $file"
    }
}

$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
gh release view $Tag --repo $Repo *> $null
$releaseExists = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $prevEap

if ($releaseExists) {
    Write-Host "Релиз $Tag уже существует — обновляю описание и загружаю ассеты..." -ForegroundColor Yellow
    gh release edit $Tag --repo $Repo --title $Title --notes-file $NotesFile
    gh release upload $Tag @assets --repo $Repo --clobber
} else {
    Write-Host "Создание релиза $Tag и загрузка сборок..." -ForegroundColor Green
    gh release create $Tag @assets `
        --repo $Repo `
        --title $Title `
        --notes-file $NotesFile `
        --latest
}

if ($LASTEXITCODE -ne 0) {
    Write-Error "Ошибка при публикации релиза $Tag."
}

Write-Host "Готово! Релиз опубликован:" -ForegroundColor Green
gh release view $Tag --repo $Repo --json url,tagName,isLatest,assets --jq '{tag: .tagName, isLatest: .isLatest, url: .url, assets: [.assets[] | {name: .name, sizeMB: ((.size / 1048576 * 10 | round) / 10)}]}'

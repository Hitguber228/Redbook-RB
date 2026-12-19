param(
    [string]$Tag = "v1.0.0",
    [string]$Repo = "Hitguber228/Redbook-RB"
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

$assets = @(
    "dist\windows\RedBookBelarus.exe",
    "dist\android\redbook-arm64-v8a.apk",
    "dist\android\redbook-x86_64.apk",
    "dist\SHA256SUMS.txt"
)

foreach ($file in $assets) {
    if (-not (Test-Path $file)) {
        Write-Error "Не найден файл релиза: $file"
    }
}

Write-Host "Обновление описания и тегов репозитория $Repo..." -ForegroundColor Green
gh repo edit $Repo `
    --description "Интерактивный офлайн-атлас Красной книги Республики Беларусь (515 видов): ГИС-карта, локальный ИИ-определитель, календарь природы, викторины и дневник (Windows / Android / Web)" `
    --add-topic "python,flet,flutter,sqlite,onnxruntime,leaflet,gis,belarus,red-book,android,desktop-app,offline-first,computer-vision"

if ($LASTEXITCODE -ne 0) {
    Write-Error "Не удалось обновить метаданные репозитория."
}

$notesFile = "docs\RELEASE_NOTES_v1.0.0.md"
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
gh release view $Tag --repo $Repo *> $null
$releaseExists = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $prevEap

if ($releaseExists) {
    Write-Host "Релиз $Tag уже существует — обновляю описание и загружаю ассеты..." -ForegroundColor Yellow
    gh release edit $Tag --repo $Repo --title "RedBook Belarus $Tag — Windows, Android & Emulator" --notes-file $notesFile
    gh release upload $Tag @assets --repo $Repo --clobber
} else {
    Write-Host "Создание релиза $Tag и загрузка сборок (~562 МБ)..." -ForegroundColor Green
    gh release create $Tag @assets `
        --repo $Repo `
        --title "RedBook Belarus $Tag — Windows, Android & Emulator" `
        --notes-file $notesFile `
        --latest
}

if ($LASTEXITCODE -ne 0) {
    Write-Error "Ошибка при публикации релиза $Tag."
}

Write-Host "Готово! Релиз опубликован:" -ForegroundColor Green
gh release view $Tag --repo $Repo --json url,tagName,assets --jq '{tag: .tagName, url: .url, assets: [.assets[] | {name: .name, sizeMB: ((.size / 1048576 * 10 | round) / 10)}]}'

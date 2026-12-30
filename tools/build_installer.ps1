# Builds the app, its installer and the update files. Run build_installer.bat.
# Every run is a new build number, which is how installed copies know there is
# something newer. The version people see (1.0) does not change.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 is missing. Install it with: winget install JRSoftware.InnoSetup' }

# The key that proves an update is ours. Its public half is UPDATE_KEY in noris_setup.py.
$keyFile = "$env:USERPROFILE\.norisvue\update_key.xml"
if (-not (Test-Path $keyFile)) { throw "The update signing key is missing: $keyFile. Restore it from your backup." }
$rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider
$rsa.PersistKeyInCsp = $false
$rsa.FromXmlString([IO.File]::ReadAllText($keyFile))
$public = ($rsa.ExportParameters($false).Modulus | ForEach-Object { $_.ToString('x2') }) -join ''
if (-not ([IO.File]::ReadAllText("$PSScriptRoot\noris_setup.py") -replace '\s', '').Contains($public)) {
    throw 'The signing key does not match UPDATE_KEY in noris_setup.py: installed apps would refuse this update.'
}

$numberFile = "$PSScriptRoot\build_number.txt"
$before = [IO.File]::ReadAllText($numberFile)
$build = [int]$before.Trim() + 1
$finished = $false
try {
    [IO.File]::WriteAllText($numberFile, "$build`n")
    Write-Host "Building the app (build $build)..."
    python -m PyInstaller --noconfirm --log-level WARN NorisVue.spec
    if ($LASTEXITCODE) { throw 'The app did not build.' }

    Write-Host 'Checking that it opens...'
    $exe = "$PSScriptRoot\dist\NorisVue.exe"
    $layer = $env:__COMPAT_LAYER
    $env:__COMPAT_LAYER = 'RunAsInvoker'        # no administrator prompt for the check
    try { $p = Start-Process $exe '--self-test' -PassThru } finally { $env:__COMPAT_LAYER = $layer }
    $null = $p.Handle                           # or ExitCode stays empty
    if (-not $p.WaitForExit(120000)) { taskkill /pid $p.Id /t /f | Out-Null; throw 'The app did not open.' }
    if ($p.ExitCode) { throw 'The app opened with an error.' }

    Write-Host 'Building the installer...'
    & $iscc /Qp NorisVue.iss
    if ($LASTEXITCODE) { throw 'The installer did not build.' }

    # dist\upload mirrors the website's root folder.
    $up = "$PSScriptRoot\dist\upload"
    New-Item -ItemType Directory -Force "$up\downloads" | Out-Null
    Remove-Item "$up\downloads\NorisVue-build-*.exe"
    Copy-Item $exe "$up\downloads\NorisVue-build-$build.exe"
    Copy-Item "$PSScriptRoot\dist\NorisVue-Setup.exe" "$up\NorisVue.exe" -Force
    $sha = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
    $sig = $rsa.SignData([Text.Encoding]::ASCII.GetBytes("NorisVue update $build $sha"), 'SHA256')
    $hex = ($sig | ForEach-Object { $_.ToString('x2') }) -join ''
    [IO.File]::WriteAllText("$up\downloads\update.json",
        "{`"build`": $build, `"sha256`": `"$sha`", `"signature`": `"$hex`"}`n")
    $finished = $true
}
finally {
    if (-not $finished) { [IO.File]::WriteAllText($numberFile, $before) }
}

Write-Host ''
Write-Host "Done: build $build."
Write-Host '  Installer:  dist\NorisVue-Setup.exe'
Write-Host '  To release it, upload what is inside dist\upload to the website''s root folder:'
Write-Host "    1. downloads\NorisVue-build-$build.exe"
Write-Host '    2. NorisVue.exe   (the installer, under the name the website links to)'
Write-Host '    3. downloads\update.json   - last: installed apps start updating once it is there'

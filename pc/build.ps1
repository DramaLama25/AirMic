# Start from a clean Python 3.12 virtual environment with requirements.txt installed.
param(
    [string]$Python = 'python',
    [string]$Apk = "$PSScriptRoot\AirMic.apk",
    [string]$UsbHelper = '',
    [string]$DenoiseHelper = ''
)
$ErrorActionPreference = 'Stop'
$usbArgs = @()
if ($UsbHelper) {
    $helper = Get-Item -LiteralPath $UsbHelper
    if ($helper.PSIsContainer -or $helper.Name -ne 'airmic-usb.exe') {
        throw 'Pass -UsbHelper with the path to the built airmic-usb.exe.'
    }
    $usbArgs = @('--add-binary', "$($helper.FullName):.")
}
if ($DenoiseHelper) {
    $denoiser = Get-Item -LiteralPath $DenoiseHelper
    if ($denoiser.PSIsContainer -or $denoiser.Name -ne 'airmic-denoise.exe') {
        throw 'Pass -DenoiseHelper with the path to the built airmic-denoise.exe.'
    }
    if (!(Test-Path -LiteralPath "$PSScriptRoot\licenses\DeepFilterNet.txt" -PathType Leaf)) {
        throw 'Generate pc\licenses\DeepFilterNet.txt using experiments\denoise\notices.py.'
    }
    $usbArgs += @('--add-binary', "$($denoiser.FullName):.")
}
Push-Location $PSScriptRoot
try {
    if (!(Test-Path -LiteralPath $Apk)) { throw 'Build Android first, then pass -Apk with its absolute path.' }
    if ((Resolve-Path $Apk).Path -ne "$PSScriptRoot\AirMic.apk") {
        Copy-Item -LiteralPath $Apk -Destination "$PSScriptRoot\AirMic.apk"
    }

    # The wheel supplies a compiled copy of Xiph RNNoise. We only extract the
    # native library, so none of PyRNNoise's media or plotting dependencies run.
    if (!(Test-Path rnnoise.dll)) {
        & $Python -m pip download --only-binary=:all: --no-deps pyrnnoise==0.4.6 -d .
        if ($LASTEXITCODE) { throw 'Cannot fetch RNNoise' }
        $wheel = 'pyrnnoise-0.4.6-py3-none-win_amd64.whl'
        if ((Get-FileHash $wheel).Hash -ne 'F34C07815581E110A84E820E7ABF452578AD6D2D8AF4B4178E2541D247E2D634') {
            throw 'Unexpected RNNoise wheel checksum'
        }
        & $Python -c "import zipfile; z=zipfile.ZipFile('$wheel'); open('rnnoise.dll','wb').write(z.read(next(x for x in z.namelist() if x.endswith('rnnoise.dll'))))"
    }
    if ((Get-FileHash rnnoise.dll).Hash -ne '2ED431C1E2924D7F8C0E2B785D8F3A55A84B9CDDA649B0E7A82392636244EC1D') {
        throw 'Unexpected RNNoise library checksum'
    }
    if (!(Test-Path opus.dll) -or !(Test-Path licenses\Opus.txt)) {
        throw 'Build pc\opus.dll with experiments\opus-windows\build.ps1 before packaging Studio.'
    }
    & $Python icon.py
    if ($LASTEXITCODE) { throw 'Could not create icons' }
    & $Python -m PyInstaller --noconfirm --clean --windowed --onefile --name AirMic --icon AirMic.ico --collect-data customtkinter --additional-hooks-dir hooks --add-data 'logo.png:.' --add-data 'AirMic.ico:.' --add-data 'AirMic.apk:.' --add-data 'licenses:licenses' --add-binary 'rnnoise.dll:.' --add-binary 'opus.dll:.' @usbArgs app.py
    if ($LASTEXITCODE) { throw 'Windows build failed' }
    Get-FileHash dist\AirMic.exe
} finally {
    Pop-Location
}


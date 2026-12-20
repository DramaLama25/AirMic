# Windows host. Extract the official Android NDK, install CMake and Ninja first.
param(
    [Parameter(Mandatory=$true)][string]$Ndk,
    [string]$CMake = 'cmake',
    [string]$Ninja = 'ninja',
    [string]$WorkDir = "$PSScriptRoot\..\..\build\opus-android"
)
$ErrorActionPreference = 'Stop'
$toolchain = (Resolve-Path "$Ndk\build\cmake\android.toolchain.cmake").Path
$builder = (Get-Command $Ninja -CommandType Application | Select-Object -First 1).Source
New-Item $WorkDir -ItemType Directory -Force | Out-Null
$WorkDir = (Resolve-Path $WorkDir).Path
$tarball = Join-Path $WorkDir 'opus-1.6.1.tar.gz'
if (!(Test-Path -LiteralPath $tarball)) {
    Invoke-WebRequest 'https://downloads.xiph.org/releases/opus/opus-1.6.1.tar.gz' -OutFile $tarball
}
if ((Get-FileHash $tarball).Hash -ne '6FFCB593207BE92584DF15B32466ED64BBEC99109F007C82205F0194572411A1') {
    throw 'Unexpected Xiph Opus source checksum'
}
$src = Join-Path $WorkDir 'opus-1.6.1'
tar.exe -xf $tarball -C $WorkDir
if ($LASTEXITCODE) {throw 'Could not extract Opus'}
foreach ($abi in 'arm64-v8a','armeabi-v7a','x86_64','x86') {
    $out = Join-Path $WorkDir $abi
    & $CMake -G Ninja "-DCMAKE_MAKE_PROGRAM=$builder" "-DCMAKE_TOOLCHAIN_FILE=$toolchain" "-DANDROID_ABI=$abi" -DANDROID_PLATFORM=android-26 -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON -DCMAKE_BUILD_TYPE=Release "-DOPUS_SRC=$src" -S $PSScriptRoot -B $out
    if ($LASTEXITCODE) {throw "Configuration failed for $abi"}
    & $CMake --build $out --parallel 12 --target airmic_opus
    if ($LASTEXITCODE) {throw "Compile failed for $abi"}
    $lib = "$PSScriptRoot\..\deps\opus\lib\$abi"
    New-Item $lib -ItemType Directory -Force | Out-Null
    Copy-Item -LiteralPath "$out\libairmic_opus.so" -Destination $lib
    Get-FileHash "$lib\libairmic_opus.so"
}

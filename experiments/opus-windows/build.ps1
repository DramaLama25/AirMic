# Build the Windows x64 DLL from the source published by Xiph.Org.
param([string]$WorkDir = "$PSScriptRoot\..\..\build\opus")
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath "$PSScriptRoot\..\..").Path
$work = [System.IO.Directory]::CreateDirectory($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($WorkDir)).FullName
$archive = Join-Path $work 'opus-1.6.1.tar.gz'
$sha256 = '6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1'

$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$cmake = & $vswhere -latest -products * -version '[17.0,18.0)' -find 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe' |
    Select-Object -First 1
if (!$cmake) { throw 'Install C++ CMake tools in Visual Studio 2022.' }
if (!(Test-Path -LiteralPath $archive)) {
    & curl.exe -fsSL --proto '=https' --proto-redir '=https' --retry 2 -o $archive 'https://downloads.xiph.org/releases/opus/opus-1.6.1.tar.gz'
    if ($LASTEXITCODE) { throw 'Cannot download libopus from Xiph.Org.' }
}
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $sha256) {
    throw 'Unexpected libopus source checksum.'
}

# Only reuse the verified archive. Extract into a fresh source tree each time.
$dir = (New-Item -ItemType Directory -Path (Join-Path $work ([guid]::NewGuid().ToString('N')))).FullName
& tar.exe -xzf $archive -C $dir
if ($LASTEXITCODE) { throw 'Cannot extract libopus.' }
$src = Join-Path $dir 'opus-1.6.1'
$build = Join-Path $dir 'build'
if ([IO.File]::ReadAllText("$root\pc\licenses\Opus.txt").Replace("`r`n", "`n") -cne
    [IO.File]::ReadAllText("$src\COPYING").Replace("`r`n", "`n")) {
    throw 'Opus.txt must match upstream COPYING.'
}

# Remap __FILE__ in hardening diagnostics. Use the x64 SSE2 baseline.
$flags = "/MP12 /experimental:deterministic /pathmap:`"$dir`"=src"
& $cmake -S $src -B $build -G 'Visual Studio 17 2022' -A x64 `
    -DOPUS_BUILD_SHARED_LIBRARY=ON -DOPUS_STATIC_RUNTIME=ON `
    -DOPUS_X86_MAY_HAVE_SSE4_1=OFF -DOPUS_X86_MAY_HAVE_AVX2=OFF `
    "-DCMAKE_C_FLAGS=$flags" -DCMAKE_SHARED_LINKER_FLAGS=/Brepro
if ($LASTEXITCODE) { throw 'Cannot configure libopus.' }
& $cmake --build $build --target opus --config Release --parallel 12
if ($LASTEXITCODE) { throw 'Cannot build libopus.' }

$dll = "$build\Release\opus.dll"
$binary = [IO.File]::ReadAllBytes($dll)
foreach ($encoding in @([Text.Encoding]::UTF8, [Text.Encoding]::Unicode)) {
    $text = $encoding.GetString($binary).Replace('/', '\')
    foreach ($path in @($dir, $env:USERPROFILE)) {
        if ($text.IndexOf($path, [StringComparison]::OrdinalIgnoreCase) -ge 0) {
            throw 'Private build path found in opus.dll.'
        }
    }
}
Copy-Item -LiteralPath $dll -Destination "$root\pc\opus.dll" -Force
Get-FileHash -LiteralPath "$root\pc\opus.dll" -Algorithm SHA256

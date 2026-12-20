# Run from PowerShell 7 or Windows PowerShell. All tools live outside the source tree.
# Point the parameters at your local Android SDK and JDK if using a different layout.
param(
    [string]$Jdk = "$PSScriptRoot\..\jdk\jdk-17.0.21.1+2",
    [string]$Tools = "$PSScriptRoot\..\build\android-15",
    [string]$Platform = "$PSScriptRoot\..\platform\android-35\android.jar",
    [string]$Signing = "$PSScriptRoot\..\airmic-private",
    [string]$Output = "$PSScriptRoot\..\..\outputs\AirMic.apk"
)
$ErrorActionPreference = 'Stop'
function Invoke-BuildTool([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "$program failed (exit code $LASTEXITCODE)" }
}
Push-Location $PSScriptRoot
try {
    # Never package a private key with the source or the public APK.
    New-Item -ItemType Directory -Force $Signing, deps, (Split-Path -Parent $Output) | Out-Null
    $key = Join-Path $Signing 'AirMic.p12'
    $password = Join-Path $Signing 'password.txt'
    if (!(Test-Path -LiteralPath $key)) {
        $random = New-Object byte[] 32
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        $rng.GetBytes($random)
        $rng.Dispose()
        [IO.File]::WriteAllText($password, [Convert]::ToBase64String($random))
        Invoke-BuildTool "$Jdk\bin\keytool.exe" @('-genkeypair','-keystore',$key,'-storetype','PKCS12',
            '-storepass:file',$password,'-alias','airmic','-keyalg','RSA','-keysize','3072',
            '-validity','10000','-dname','CN=AirMic Local Build')
    }
    # ZXing reads the QR directly from preview frames, with no external service.
    if (!(Test-Path -LiteralPath deps\zxing.jar)) {
        Invoke-WebRequest 'https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar' -OutFile deps\zxing.jar
    }
    if ((Get-FileHash deps\zxing.jar).Hash -ne '8D8064C1636FDAEF7189DD9055C7D59950A8940A12F2293956446EC3C109FD82') {
        throw 'Unexpected ZXing checksum.'
    }
    # Use a fresh directory so removed source files can never leak into a later build.
    $tmp = Join-Path $Signing ("build-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force "$tmp\gen","$tmp\classes","$tmp\assets" | Out-Null
    Copy-Item ZXING-LICENSE.txt,NOTICES.txt "$tmp\assets"
    Invoke-BuildTool "$Tools\aapt2.exe" @('compile','--dir','res','-o',"$tmp\res.zip")
    # Keep resource IDs in the Java namespace. Install Studio beside the stable app.
    Invoke-BuildTool "$Tools\aapt2.exe" @('link','-o',"$tmp\raw.apk",'-I',$Platform,
        '--rename-manifest-package','local.airmic.phone.studio',
        '--manifest','AndroidManifest.xml','--java',"$tmp\gen",'-A',"$tmp\assets","$tmp\res.zip")
    $sources = (Get-ChildItem src,"$tmp\gen" -Filter '*.java' -Recurse).FullName
    Invoke-BuildTool "$Jdk\bin\javac.exe" (@('-encoding','UTF-8','-source','8','-target','8',
        '-bootclasspath',"$Tools\core-lambda-stubs.jar;$Platform",'-classpath','deps\zxing.jar','-d',"$tmp\classes") + $sources)
    Invoke-BuildTool "$Jdk\bin\jar.exe" @('cf',"$tmp\app.jar",'-C',"$tmp\classes",'.')
    Invoke-BuildTool "$Jdk\bin\java.exe" @('-cp',"$Tools\lib\d8.jar",'com.android.tools.r8.D8',
        '--release','--min-api','26','--lib',$Platform,'--output',$tmp,"$tmp\app.jar",'deps\zxing.jar')
    Invoke-BuildTool "$Jdk\bin\jar.exe" @('uf',"$tmp\raw.apk",'-C',$tmp,'classes.dex')
    foreach ($abi in 'arm64-v8a','armeabi-v7a','x86_64','x86') {
        $lib = "lib/$abi/libairmic_opus.so"
        if (!(Test-Path "deps/opus/$lib")) { throw 'Build all four Opus libraries with android\opus\build.ps1 first.' }
        # Optimized and stripped C objects may retain assertion paths.
        $binary = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes((Resolve-Path "deps/opus/$lib").Path))
        if ($binary -match '(?i)[a-z]:[\\/]Users[\\/]' -or $binary -match '/(?:home|Users)/[^/]+/') {
            throw "Local profile path found in $abi encoder. Rebuild with the CMake prefix maps."
        }
        Invoke-BuildTool "$Jdk\bin\jar.exe" @('uf',"$tmp\raw.apk",'-C','deps/opus',$lib)
    }
    Invoke-BuildTool "$Tools\zipalign.exe" @('-P','16','4',"$tmp\raw.apk","$tmp\aligned.apk")
    Invoke-BuildTool "$Jdk\bin\java.exe" @('-jar',"$Tools\lib\apksigner.jar",'sign','--ks',$key,
        '--ks-pass',"file:$password",'--v4-signing-enabled','false','--out',$Output,"$tmp\aligned.apk")
    Invoke-BuildTool "$Jdk\bin\java.exe" @('-jar',"$Tools\lib\apksigner.jar",'verify','--verbose','--print-certs',$Output)
    Get-FileHash $Output
} finally {
    Pop-Location
}

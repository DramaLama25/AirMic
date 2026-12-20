param([string]$Jdk = "$PSScriptRoot\..\jdk\jdk-17.0.21.1+2")
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    # This disposable test certificate is unrelated to the APK signing key.
    $build = Join-Path $PSScriptRoot "..\airmic-private\test-$([guid]::NewGuid().ToString('N'))"
    New-Item -ItemType Directory -Force $build | Out-Null
    & "$Jdk\bin\keytool.exe" -genkeypair -keystore "$build\dummy.p12" -storepass test-only -alias test -keyalg EC -validity 1 -dname CN=Test
    if ($LASTEXITCODE) {throw 'Could not generate test certificate.'}
    & "$Jdk\bin\javac.exe" -encoding UTF-8 -cp deps\zxing.jar -d $build src\Pairing.java test\ProtocolTest.java `
        src\MicGain.java src\StudioPcm.java test\MicGainTest.java test\StudioPcmTest.java `
        src\PcmOutput.java test\PcmOutputTest.java `
        src\InputChoice.java src\SessionControls.java test\ControlTest.java `
        src\ShortcutPolicy.java test\ShortcutPolicyTest.java
    if ($LASTEXITCODE) {throw 'Could not compile tests.'}
    & "$Jdk\bin\java.exe" -cp "$build;deps\zxing.jar" local.airmic.phone.ProtocolTest "$build\dummy.p12"
    if ($LASTEXITCODE) {throw 'Test failure.'}
    & "$Jdk\bin\java.exe" -cp $build local.airmic.phone.MicGainTest
    if ($LASTEXITCODE) {throw 'Microphone level test failed.'}
    & "$Jdk\bin\java.exe" -cp $build local.airmic.phone.StudioPcmTest
    if ($LASTEXITCODE) {throw 'Studio audio format test failed.'}
    & "$Jdk\bin\java.exe" -cp $build local.airmic.phone.PcmOutputTest
    if ($LASTEXITCODE) {throw 'PCM transport test failed.'}
    & "$Jdk\bin\java.exe" -cp $build local.airmic.phone.ControlTest
    if ($LASTEXITCODE) {throw 'Microphone control test failed.'}
    & "$Jdk\bin\java.exe" -cp $build local.airmic.phone.ShortcutPolicyTest
    if ($LASTEXITCODE) {throw 'Shortcut privacy test failed.'}
} finally {
    Pop-Location
}

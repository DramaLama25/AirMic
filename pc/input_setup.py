"""Opt-in USBip client setup for a private Windows Studio build.

Inspection is local and read-only. Only install(), called by a worker after
the user approves setup, may download anything or open the vendor wizard.
"""
import _winapi
import ctypes
import hashlib
from http.client import HTTPException
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler
import winreg

import psutil

# Official release metadata, pinned independently of the download response.
URL = ("https://github.com/vadimgrn/usbip-win2/releases/download/"
       "v.0.9.8.1/USBip-0.9.8.1-x64.exe")
SIZE = 26083632
SHA256 = "38cad6d4432b52d5bb9409d9ad03b72fdffc4ada4cd3a48fbeca1a2752a8518a"
# Cloudyne Systems (Scheibling Consulting AB) signing certificate.
SIGNER = "9AC56B6C76141395D74FFF6652818376E80B9C95"
_UNINSTALL = (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
              r"\{199505b0-b93d-4521-a8c7-897818e0205a}_is1")
_DRIVERS = ("usbip2_ude", "usbip2_filter")
_lock = threading.Lock()


class SetupError(OSError):
    """No automatic repair, upgrade or retry on a failed setup."""


class Cancelled(SetupError):
    """User declined elevation or cancelled the installer."""


def _supported():
    if sys.maxsize <= 2**32 or sys.getwindowsversion().build < 18362:
        return False
    # In particular, x64 Python under emulation cannot load x64 kernel drivers.
    process, native = ctypes.c_ushort(), ctypes.c_ushort()
    ok = ctypes.windll.kernel32.IsWow64Process2(
        ctypes.c_void_p(-1), ctypes.byref(process), ctypes.byref(native))
    return bool(ok) and native.value == 0x8664  # IMAGE_FILE_MACHINE_AMD64


def _key(root, name, view=winreg.KEY_WOW64_64KEY):
    try:
        with winreg.OpenKey(root, name, 0, winreg.KEY_READ | view):
            return True
    except FileNotFoundError:
        return False


def _system():
    path = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(path, len(path))
    if not 0 < length < len(path):
        raise SetupError("Windows system directory unavailable.")
    return Path(path.value)


def _needs_runtime():
    system = _system()
    return not all((system / name).is_file() for name in (
        "msvcp140.dll", "msvcp140_atomic_wait.dll", "vcruntime140.dll", "vcruntime140_1.dll"))


def status(*, pending_restart=False):
    """Only 'missing' is safe for a fresh setup. Never replace another install."""
    if not _supported():
        return "unsupported"
    base = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles")
    if not base:
        return "unsupported"
    folder = Path(base) / "USBip"
    try:
        drivers = [_key(winreg.HKEY_LOCAL_MACHINE, "SYSTEM\\CurrentControlSet\\Services\\" + name)
                   for name in _DRIVERS]
        files = ("usbip.exe", "libusbip.dll", "resources.dll")
        if all(drivers) and all((folder / f).is_file() for f in files) and not _needs_runtime():
            services = [psutil.win_service_get(name) for name in _DRIVERS]
            states = {service.status() for service in services}
            if states == {"running"}:
                return "present"
            # Only a successful wizard explicitly requesting a restart may
            # defer device activation. The client and both enabled driver
            # registrations must already exist before reporting success.
            if (pending_restart and states <= {"running", "stopped", "start_pending"}
                    and all(service.start_type() != "disabled" for service in services)):
                return "restart"
        if any(drivers) or folder.exists():
            return "partial"
        # This version's PrepareToInstall automatically uninstalls an older
        # package, even at a custom path. Check every registry view it reads.
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                if _key(root, _UNINSTALL, view):
                    return "partial"
        return "missing"
    except (OSError, psutil.Error):
        return "partial"


def available():
    return status() == "missing"


class _ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc != "release-assets.githubusercontent.com":
            raise SetupError("Unexpected USBip download location.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(path):
    deadline = time.monotonic() + 180
    with build_opener(_ReleaseRedirect()).open(URL, timeout=15) as response:
        if response.status != 200 or response.headers.get("Content-Length") != str(SIZE):
            raise SetupError("Unexpected USBip download size.")
        with path.open("xb") as target:
            remaining = SIZE
            while remaining:
                if time.monotonic() > deadline:
                    raise SetupError("USBip download timed out.")
                chunk = response.read1(min(remaining, 128 * 1024))
                if not chunk:
                    raise SetupError("Incomplete USBip download.")
                target.write(chunk)
                remaining -= len(chunk)
            if response.read(1):
                raise SetupError("Unexpected data after USBip download.")


def _read_lock(path):
    # FILE_SHARE_READ allows Authenticode and the wizard to read the exact
    # file we hash, denying writes and replacement until the wizard exits.
    handle = _winapi.CreateFile(str(path), _winapi.FILE_GENERIC_READ, 1, 0, _winapi.OPEN_EXISTING, 0, 0)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        _winapi.CloseHandle(handle)
        raise
    return os.fdopen(fd, "rb")


def _powershell(path, script, *, timeout=None):
    # Use the system binary and modules. The temporary filename is data,
    # never interpolated into a command or passed to a shell for parsing.
    system = _system()
    tools = system / "WindowsPowerShell" / "v1.0"
    env = dict(os.environ, AIRMIC_SETUP=str(path), PSMODULEPATH=str(tools / "Modules"))
    return subprocess.run(
        [str(tools / "powershell.exe"), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
        cwd=system, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout)


def _verify(path, locked):
    if os.fstat(locked.fileno()).st_size != SIZE or hashlib.file_digest(locked, "sha256").hexdigest() != SHA256:
        raise SetupError("USBip installer checksum mismatch.")
    result = _powershell(path, """
        $ErrorActionPreference = 'Stop'
        $signature = Get-AuthenticodeSignature -LiteralPath $env:AIRMIC_SETUP
        if ($signature.Status -ne 'Valid') { exit 1 }
        $signature.SignerCertificate.Thumbprint
    """, timeout=60)
    if result.returncode or result.stdout.strip() != SIGNER.encode("ascii"):
        raise SetupError("USBip installer signature or publisher mismatch.")


def _wizard(path):
    # Only the Windows PowerShell console is suppressed. The UAC prompt
    # and interactive vendor wizard remain visible. Wait through elevation.
    tasks = "/TASKS=vcredist" if _needs_runtime() else "/TASKS=!vcredist,!desktopicon"
    result = _powershell(path, """
        $ErrorActionPreference = 'Stop'
        $options = @('/NORESTART', '/RESTARTEXITCODE=3010', '/NOCLOSEAPPLICATIONS',
                     '/NORESTARTAPPLICATIONS', '/COMPONENTS=main,client', 'TASK_SELECTION')
        try {
            $params = @{
                FilePath = $env:AIRMIC_SETUP
                WorkingDirectory = [Environment]::SystemDirectory
                ArgumentList = $options
            }
            $process = Start-Process @params -Verb RunAs -WindowStyle Normal -Wait -PassThru
            exit $process.ExitCode
        } catch {
            $errorInfo = $_.Exception
            while ($errorInfo) {
                if ($errorInfo.NativeErrorCode -eq 1223) { exit 1223 }
                $errorInfo = $errorInfo.InnerException
            }
            exit 1
        }
    """.replace("TASK_SELECTION", tasks))
    if result.returncode in (2, 5, 1223):
        raise Cancelled("USBip setup was cancelled.")
    if result.returncode not in (0, 3010):
        raise SetupError("USBip setup did not complete.")
    return result.returncode


def install():
    """Run on a non-daemon worker after confirmation. Never restart Windows."""
    if not _lock.acquire(blocking=False):
        raise SetupError("USBip setup is already in progress.")
    try:
        if not available():
            raise SetupError("USBip setup needs a clean, supported PC.")
        with tempfile.TemporaryDirectory(prefix="airmic-usbip-") as folder:
            path = Path(folder) / "USBip-0.9.8.1-x64.exe"
            _download(path)
            with _read_lock(path) as locked:
                _verify(path, locked)
                if not available():
                    raise SetupError("The USBip installation changed during download.")
                code = _wizard(path)
        if status(pending_restart=code == 3010) not in ("present", "restart"):
            raise SetupError("USBip client unavailable. Restart Windows and check setup.")
    except SetupError:
        raise
    except (OSError, ValueError, HTTPException, subprocess.SubprocessError) as exc:
        raise SetupError("Unable to download, verify or start USBip setup.") from exc
    finally:
        _lock.release()

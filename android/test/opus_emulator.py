"""Run a synthetic JNI + UDP audio check on an explicitly selected emulator."""
import argparse
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import ipaddress
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
from unittest.mock import patch
import uuid
import zipfile

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "pc"))
from receiver import Receiver
from test_usb_hardware import check_stereo, SILENCE
import wireless


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("adb", "jdk", "platform", "tools", "apk"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--port", type=int, default=5037)
    parser.add_argument("--serial", required=True)
    a = parser.parse_args()
    adb = [a.adb, "-P", str(a.port), "-s", a.serial]

    def shell(*args, data=None):
        return subprocess.check_output([*adb, "shell", "-T", *args], input=data, timeout=25).strip()

    if not a.serial.startswith("emulator-") or shell("getprop", "ro.kernel.qemu") != b"1":
        parser.error("Choose an Android emulator. This test never runs on a physical phone.")
    if shell("getprop", "ro.product.cpu.abi") != b"x86_64":
        parser.error("Use an x86_64 Android emulator.")
    src = root / "android" / "src"
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        # javac needs these dependencies, but the only test bytecode in
        # probe.jar is OpusProbe. Runtime classes load directly from the APK.
        subprocess.run([a.jdk / "bin/javac.exe", "-encoding", "UTF-8", "--release", "8",
                        "-d", out, src / "Pairing.java", src / "OpusOutput.java",
                        src / "OpusEncoder.java", src / "SessionControls.java",
                        root / "android/test/OpusProbe.java"], check=True)
        probe = out / "probe.jar"
        subprocess.run([a.jdk / "bin/java.exe", "-cp", a.tools / "lib/d8.jar",
                        "com.android.tools.r8.D8", "--min-api", "26", "--lib", a.platform,
                        "--classpath", out, "--output", probe,
                        out / "local/airmic/phone/OpusProbe.class"], check=True)
        lib = out / "libairmic_opus.so"
        with zipfile.ZipFile(a.apk) as apk:
            lib.write_bytes(apk.read("lib/x86_64/libairmic_opus.so"))
        place = "/data/local/tmp/airmic-" + uuid.uuid4().hex
        shell("mkdir", place)
        files = [place + "/" + name for name in ("app.apk", "probe.jar", lib.name)]
        try:
            for local, remote in zip((a.apk, probe, lib), files):
                subprocess.run([*adb, "push", local, remote], check=True, stdout=subprocess.DEVNULL)
            shell("chmod", "444", *files)
            packets = []

            class ObservedReader(wireless.PacketReader):
                def open(self, packet):
                    message = super().open(packet)
                    if message is not None:
                        packets.append(message[:2])  # Authenticated mode and sequence gap.
                    return message

            with patch.object(wireless, "PacketReader", ObservedReader), \
                    closing(Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.0/8"), 0)) as pc:
                frames = queue.Queue()
                pc.listeners.add(frames)
                # The emulator's host alias tunnels to the PC's loopback.
                # Supply the temporary credential on stdin, never in arguments.
                qr = pc.pair.replace("127.0.0.1", "10.0.2.2")
                blocks, readings = [], []
                with ThreadPoolExecutor(1) as pool:
                    run = pool.submit(shell, "dalvikvm", "-Djava.library.path=" + place, "-cp",
                                      ":".join(files[:2]), "local.airmic.phone.OpusProbe",
                                      data=(qr + "\n").encode("ascii"))
                    # Mute and unmute on the real PC listener. The sender
                    # must pick up the fresh TLS binding and reset libopus.
                    while not run.done() or not frames.empty():
                        try:
                            blocks.append(frames.get(timeout=.1))
                            readings.append(pc.stats.snapshot())
                        except queue.Empty:
                            continue
                        if len(blocks) == 30:
                            pc.set_muted(True)
                        elif len(blocks) == 55:
                            pc.set_muted(False)
                    result = run.result()
                if b"PASS:" not in result:
                    raise RuntimeError("Emulator probe did not finish")
                if not 240 <= len(blocks) <= 252:
                    raise AssertionError(f"Unexpected packet count {len(blocks)}")
                check_stereo(b"".join(blocks[8:28] + blocks[69:97]), (1000, 1500), b"", False, "Android Opus")
                check_stereo(b"".join(blocks[132:211]), (1500, 1000), b"", False, "Android swapped")
                if any(b != SILENCE for b in blocks[33:53] + blocks[108:115] + blocks[230:237]):
                    raise AssertionError("Unexpected sound during silence")
                # The last two active-to-silent transitions are the two
                # forced phone mutes. Only the already sealed packet consumes
                # an extra sequence. The first resumed frame has no old copy.
                mutes = [i for i in range(1, len(packets)) if packets[i - 1][0] and not packets[i][0]]
                if [packets[i][1] for i in mutes[-2:]] != [0, 1]:
                    raise AssertionError("Late mute did not preserve the expected Opus sequence")
                first, last = mutes[-2:]
                if packets[first - 2:first] != [(3, 0), (3, 0)]:
                    raise AssertionError("Natural zeroes reset the Opus stream")
                if (not all(mode == 0 for mode, _ in packets[first:first + 20] + packets[last:]) or
                        packets[first + 20] != (1, 0)):
                    raise AssertionError("Opus sent old audio during or immediately after mute")
                if not any(ch == 2 and rtt is not None and loss is not None for ch, rtt, loss in readings):
                    raise AssertionError("Missing Opus channel, RTT or loss telemetry")
                print(f"PASS: Opus telemetry and {len(blocks)} Android Opus frames including both late mutes.")
        finally:
            shell("rm", "-f", *files)
            shell("rmdir", place)


if __name__ == "__main__":
    main()

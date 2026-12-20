"""Check the real phone pairing code against a local copy of the PC receiver.
Run with the receiver's Python environment. No LAN exposure, hardware or mic needed.
"""
from pathlib import Path
import ipaddress
import queue
import struct
import subprocess
import sys
import tempfile
import threading
import time

import qrcode

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "pc"))
sys.dont_write_bytecode = True
from receiver import Invitation, Receiver
from nearby import Nearby

jdk = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "jdk" / "jdk-17.0.21.1+2"
src = root / "android"
jar = src / "deps" / "zxing.jar"

with tempfile.TemporaryDirectory() as classes:
    subprocess.run([jdk / "bin/javac.exe", "-encoding", "UTF-8", "-cp", jar, "-d", classes,
                    src / "src/Pairing.java", src / "src/StudioPcm.java",
                    src / "src/MicGain.java", src / "src/PcmOutput.java", src / "test/PcClient.java"], check=True)
    pc = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.1/32"), port=0)
    try:
        # Keep the TLS pin and authentication token, substitute a sample home IP
        # and redirect the socket inside the test client only.
        qr = qrcode.make(pc.pair.replace("127.0.0.1", "192.168.50.10")).convert("L")
        at_end = threading.Event()

        class Observed(queue.Queue):
            def put_nowait(self, block):
                super().put_nowait((block, pc.stream_bits, *pc.stats.snapshot()))
                if self.qsize() == 16:
                    at_end.set()

        received = Observed()
        pc.listeners.add(received)
        # Test PIN redemption over real TLS without sending UDP on the LAN.
        pc.discovery = invite = Invitation(pc.pair)
        # Exercise the actual Android companion exchange on loopback.
        # Only the test fixture simulates an operator comparing both displays.
        pc.nearby = Nearby(pc)

        def confirm():
            end = time.monotonic() + 16
            while not pc.closed and time.monotonic() < end:
                request = pc.nearby.pending
                if request and request.checked:
                    pc.nearby.decide(request, True)
                    return
                time.sleep(.01)

        def resume():
            if at_end.wait(12):
                pc.set_muted(True)
                pc.set_muted(False)

        threading.Thread(target=resume, daemon=True).start()
        threading.Thread(target=confirm, daemon=True).start()
        subprocess.run([jdk / "bin/java.exe", "-cp", f"{classes};{jar}", "local.airmic.phone.PcClient"],
                       check=True, input=struct.pack(">I", qr.width) + qr.tobytes() + invite.pin.encode(),
                       timeout=18)
        for i in range(10):
            expected = b"".join(struct.pack("<ff", .25 + (i*480 + f) * 2**-24,
                                            -((i+f) % 31 + 1) * 2**-25) for f in range(480))
            block, bits, channels, rtt, loss = received.get(timeout=2)
            if (bits, channels, loss) != (32, 2, None) or (i == 9 and rtt is None):
                raise AssertionError("Invalid live PCM statistics")
            if block != expected:
                raise AssertionError(f"Float32 stereo mismatch in block {i}")
        for bits in (16, 24, 32):
            left = .25 if bits == 16 else .25 + 2**-20
            for channels in (1, 2):
                expected = struct.pack("<ff", left, left if channels == 1 else -.5) * 480
                block, depth, count, rtt, loss = received.get(timeout=2)
                if (block, depth, count, loss) != (expected, bits, channels, None) or rtt is None:
                    raise AssertionError(f"Incorrect PCM{bits} {channels}-channel audio or link data")
        while True:
            block = received.get(timeout=2)[0]
            if block != bytes(3840):
                break
        if block != struct.pack("<f", .125) * 960:
            raise AssertionError("Stale samples after PC unmute")
        print("PASS: QR, PIN, nearby approval, remote noise, stale session rejection, fresh PCM resume, RTT, "
              "4,800 bit-exact stereo frames and live PCM16/24/Float32 mono/stereo changes.")
    finally:
        pc.close()

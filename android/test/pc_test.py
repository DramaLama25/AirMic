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
                    src / "src/MicGain.java", src / "test/PcClient.java"], check=True)
    pc = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.1/32"), port=0)
    try:
        # Keep the TLS pin and authentication token, substitute a sample home IP
        # and redirect the socket inside the test client only.
        qr = qrcode.make(pc.pair.replace("127.0.0.1", "192.168.50.10")).convert("L")
        received = queue.Queue()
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

        threading.Thread(target=confirm, daemon=True).start()
        subprocess.run([jdk / "bin/java.exe", "-cp", f"{classes};{jar}", "local.airmic.phone.PcClient"],
                       check=True, input=struct.pack(">I", qr.width) + qr.tobytes() + invite.pin.encode(),
                       timeout=18)
        for i in range(10):
            expected = b"".join(struct.pack("<ff", .25 + (i*480 + f) * 2**-24,
                                            -((i+f) % 31 + 1) * 2**-25) for f in range(480))
            if received.get(timeout=2) != expected:
                raise AssertionError(f"Float32 stereo mismatch in block {i}")
        print("PASS: QR, PIN, nearby approval, remote noise control, stale session rejection and 4,800 bit-exact stereo frames.")
    finally:
        pc.close()

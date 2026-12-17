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

import qrcode

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "pc"))
sys.dont_write_bytecode = True
from receiver import Receiver

jdk = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "jdk" / "jdk-17.0.21.1+2"
src = root / "android"
jar = src / "deps" / "zxing.jar"

with tempfile.TemporaryDirectory() as classes:
    subprocess.run([jdk / "bin/javac.exe", "-encoding", "UTF-8", "-cp", jar, "-d", classes,
                    src / "src/Pairing.java", src / "test/PcClient.java"], check=True)
    pc = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.1/32"), port=0)
    try:
        # Keep the TLS pin and authentication token, substitute a sample home IP
        # and redirect the socket inside the test client only.
        qr = qrcode.make(pc.pair.replace("127.0.0.1", "192.168.50.10")).convert("L")
        pc.controls.noise = pc.controls.rumble = False
        received = queue.Queue()
        pc.listeners.add(received)
        subprocess.run([jdk / "bin/java.exe", "-cp", f"{classes};{jar}", "local.airmic.phone.PcClient"],
                       check=True, input=struct.pack(">I", qr.width) + qr.tobytes(), timeout=12)
        for i in range(10):
            assert received.get(timeout=2) == bytes(958) + struct.pack("<h", i)
        print("PASS: Java scanner and pairing -> Windows receiver, 10 PCM blocks match.")
    finally:
        pc.close()

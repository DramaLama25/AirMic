"""Studio companion discovery and confirmation using only local test sockets."""
import hashlib
import ipaddress
import socket
import ssl
import time
import unittest
from unittest.mock import patch

from nearby import JOIN, QUERY, Nearby
from receiver import Invitation, Receiver, read_exact


class NearbyTests(unittest.TestCase):
    def setUp(self):
        self.pc = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.0/8"), 0)
        self.addCleanup(self.pc.close)
        self.near = self.pc.nearby = Nearby(self.pc)

    def test_only_public_address_on_selected_network(self):
        peer = ("127.0.0.2", 51000)
        for packet, origin in [(QUERY, ("192.168.10.3", 51000)), (QUERY, (peer[0], 53)),
                               (QUERY, ("127.255.255.255", 5000)), (QUERY + b"x", peer)]:
            self.assertIsNone(self.near.reply(packet, origin))
        public = self.near.reply(QUERY, peer)
        self.assertEqual(public, self.pc.pair.rsplit("|", 1)[0].encode())
        self.assertNotIn(self.pc.token.encode(), public)
        self.assertTrue(public.decode().upper().endswith(self.near.tag))
        self.assertIsNone(self.near.reply(QUERY, peer))

    def test_two_phones_searching_at_once(self):
        with patch("nearby.time.monotonic") as clock:
            for i in range(19):
                for ip in (2, 3):
                    clock.return_value = i * 1.05 + ip * .07
                    peer = (f"127.0.0.{ip}", 5010)
                    self.assertEqual(self.near.reply(QUERY, peer), self.near.public)
                    self.assertIsNone(self.near.reply(QUERY, peer))

    def test_real_udp_discovery_and_shutdown(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.bind(("127.0.0.1", 0))
            sender.settimeout(.1)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as temp:
                temp.bind(("127.0.0.1", 0))
                port = temp.getsockname()[1]
            with patch("nearby.PORT", port):
                self.near.start()
                for _ in range(10):
                    sender.sendto(QUERY, ("127.0.0.1", port))
                    try:
                        packet, peer = sender.recvfrom(1024)
                        break
                    except (TimeoutError, ConnectionResetError, ConnectionRefusedError):
                        # First datagram can precede the worker binding.
                        time.sleep(.025)
                else:
                    self.fail("No answer to local phone")
                self.assertEqual(packet, self.near.public)
                self.assertEqual(peer[0], self.pc.address)
            self.near.close()
            self.assertFalse(self.near.worker.is_alive())

    def open(self):
        sock = socket.create_connection((self.pc.address, self.pc.port), timeout=2)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        phone = ctx.wrap_socket(sock)
        self.addCleanup(phone.close)
        self.assertEqual(hashlib.sha256(phone.getpeercert(binary_form=True)).hexdigest(),
                         self.pc.pair.split("|")[3])
        phone.sendall(JOIN)
        return phone

    def begin(self):
        phone = self.open()
        self.assertEqual(phone.recv(1), b"V")
        code = read_exact(phone, 6)
        request = self.near.pending
        self.assertEqual(code.decode(), request.code)
        self.assertTrue(code.isdigit())
        return phone, request

    def wait(self, check):
        for _ in range(150):
            if check():
                return
            time.sleep(.01)
        self.fail("Pairing state did not update")

    def test_both_approvals_and_exact_session_required(self):
        phone, request = self.begin()
        self.assertEqual(self.open().recv(1), b"N")
        self.near.decide(request, True)
        self.assertFalse(request.approved)
        phone.sendall(b"Y")
        self.wait(lambda: request.checked)
        self.near.decide(object(), True)
        self.assertFalse(request.approved)
        self.near.decide(request, True)
        self.assertEqual(read_exact(phone, 33), b"P" + self.pc.token.encode())
        self.assertIsNone(self.near.pending)
        self.assertIsNone(self.pc.phone)

    def test_client_abandons(self):
        phone, _ = self.begin()
        phone.close()
        self.wait(lambda: self.near.pending is None)

    def test_decline(self):
        phone, request = self.begin()
        self.near.decide(request, False)
        self.assertEqual(phone.recv(1), b"N")
        self.assertEqual(self.open().recv(1), b"N")

        self.assertIsNone(self.near.reply(QUERY, (request.source, 5000)))
        self.assertEqual(self.near.reply(QUERY, ("127.0.0.2", 5001)), self.near.public)

    def test_expired_request_never_yields_token(self):
        phone, request = self.begin()
        phone.sendall(b"Y")
        self.wait(lambda: request.checked)
        request.deadline = time.monotonic() - 1
        self.near.decide(request, True)
        self.assertEqual(phone.recv(1), b"N")
        self.assertIsNone(self.near.pending)

    def test_manual_pin_or_active_stream_takes_priority(self):
        phone, _ = self.begin()
        self.pc.discovery = Invitation(self.pc.pair)
        self.assertEqual(phone.recv(1), b"N")
        self.near.retry_after = 0
        self.assertEqual(self.open().recv(1), b"N")
        self.pc.discovery = None
        self.pc.phone = object()
        try:
            self.assertEqual(self.open().recv(1), b"N")
        finally:
            self.pc.phone = None

    def test_disabled(self):
        self.pc.nearby = None
        self.assertEqual(self.open().recv(1), b"N")


if __name__ == "__main__":
    unittest.main()

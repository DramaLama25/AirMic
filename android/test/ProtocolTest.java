package local.airmic.phone;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;
import java.util.concurrent.*;
import javax.net.ssl.*;
import com.google.zxing.*;
import com.google.zxing.common.*;
import com.google.zxing.qrcode.*;

/** Host test, no Android device, microphone or Wi-Fi required. */
public class ProtocolTest {
    private static final String token = "7ac4".repeat(8);
    private static String pin;
    private static SSLContext server;

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private static void checkCode(String data) throws Exception {
        // Encode into a grayscale camera buffer and rotate it 90 degrees to match a phone.
        int n = 640;
        BitMatrix symbol = new QRCodeWriter().encode(data, BarcodeFormat.QR_CODE, n, n);
        byte[] frame = new byte[n*n];
        for (int y=0; y<n; ++y) for (int x=0; x<n; ++x)
            frame[x*n + n-1-y] = (byte)(symbol.get(x,y) ? 0 : 255);
        LuminanceSource image = new PlanarYUVLuminanceSource(frame,n,n,0,0,n,n,false);
        String decoded = new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(image))).getText();
        check(decoded.equals(data));
        new Pairing(decoded);
        try {
            new Pairing(decoded.replace("AirMic2|", "AirMic1|"));
            throw new AssertionError("Accepted a legacy QR");
        } catch (IOException expected) {}
        for (String invalid : List.of("127.0.0.1", "8.8.8.8", "192.168.01.4", "10.0.0.256", "172.32.0.1", "host")) {
            try {
                new Pairing(decoded.replace("192.168.50.10",invalid));
                throw new AssertionError(invalid);
            } catch (IOException expected) {}
        }
    }

    private static void exchange(char reply, boolean wrongPin) throws Exception {
        exchange(reply, wrongPin, false);
    }

    private static void exchange(char reply, boolean wrongPin, boolean wireless) throws Exception {
        InetAddress local = InetAddress.getLoopbackAddress();
        try (SSLServerSocket listener = (SSLServerSocket)server.getServerSocketFactory()
                .createServerSocket(0, 1, local)) {
            listener.setSoTimeout(5000);
            CompletableFuture<Boolean> peer = CompletableFuture.supplyAsync(() -> {
                try (SSLSocket child = (SSLSocket)listener.accept()) {
                    child.setSoTimeout(5000);
                    byte[] auth = child.getInputStream().readNBytes(33);
                    check(!wrongPin);
                    check(new String(auth, StandardCharsets.US_ASCII).equals(token+(wireless ? "U" : "\n")));
                    child.getOutputStream().write(reply);
                    if (!wireless && reply == 'F') {
                        child.getOutputStream().write(new byte[16]);
                        byte[] audio = child.getInputStream().readNBytes(3840);
                        check(audio.length == 3840 && audio[3839] == 101);
                    }
                    return true;
                } catch (IOException e) {
                    if (wrongPin) return true;
                    throw new RuntimeException(e);
                }
            });
            Pairing pairing = new Pairing("AirMic2|10.1.1.2|" + listener.getLocalPort()
                    + "|" + (wrongPin ? "0".repeat(64) : pin) + "|" + token);
            // The real parser only accepts private IPs. Route this test connection
            // to our own machine without changing or bypassing the TLS logic.
            try (Socket outer = new Socket() {
                @Override public void connect(SocketAddress host, int timeout) throws IOException {
                    super.connect(new InetSocketAddress(local, listener.getLocalPort()), timeout);
                }
            }; SSLSocket tls = pairing.connect(outer, wireless)) {
                check(!wrongPin && !wireless && reply == 'F');
                byte[] audio = new byte[3840];
                audio[3839] = 101;
                tls.getOutputStream().write(audio);
            } catch (SSLHandshakeException expected) {
                check(wrongPin);
            } catch (Pairing.Rejected expected) {
                check(reply == 'B' || reply == 'N' || reply == 'Y' || (wireless ? reply == 'F' : reply == 'U'));
            }
            check(peer.get(7, TimeUnit.SECONDS));
        }
    }

    private static void declineBeforePhoneApproval() throws Exception {
        InetAddress local = InetAddress.getLoopbackAddress();
        try (SSLServerSocket listener = (SSLServerSocket)server.getServerSocketFactory()
                .createServerSocket(0, 1, local)) {
            listener.setSoTimeout(3000);
            CompletableFuture<Void> pc = CompletableFuture.runAsync(() -> {
                try (SSLSocket child = (SSLSocket)listener.accept()) {
                    child.setSoTimeout(3000);
                    byte[] auth = child.getInputStream().readNBytes(33);
                    check(new String(auth, StandardCharsets.US_ASCII).equals("J" + " ".repeat(32)));
                    child.getOutputStream().write("V020304N".getBytes(StandardCharsets.US_ASCII));
                } catch (IOException e) {
                    throw new RuntimeException(e);
                }
            });
            String endpoint = "AirMic2|10.1.1.2|" + listener.getLocalPort() + "|" + pin;
            Socket outer = new Socket() {
                @Override public void connect(SocketAddress host, int timeout) throws IOException {
                    super.connect(new InetSocketAddress(local, listener.getLocalPort()), timeout);
                }
            };
            List<String> shown = new ArrayList<>();
            long start = System.nanoTime();
            try {
                Pairing.join(endpoint, outer, shown::add, () -> false);
                throw new AssertionError("Unexpected approval");
            } catch (IOException decline) {
                check(shown.equals(List.of("020304")));
                check(outer.isClosed() && System.nanoTime() - start < 3_000_000_000L);
            }
            pc.get(3, TimeUnit.SECONDS);
        }
    }

    private static void localizedPins() throws Exception {
        for (String code : List.of("01234567", "٠١٢٣٤٥٦٧", "۰۱۲۳۴۵۶۷", "০১২৩৪৫৬৭", "०१२३४५६७",
                "０１２３４５６７", "𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟", "0١২३4５𝟞7")) {
            check("01234567".equals(Pairing.pinDigits(code)));
        }
        check("".equals(Pairing.pinDigits(""))); // Deleting digits.
        check("02".equals(Pairing.pinDigits("٠२"))); // Partial keyboard input.
        for (String bad : List.of("0 1234567", "0123456A", "0123456²", "٠١٢٣٤٥٦٧٨"))
            check(Pairing.pinDigits(bad) == null);
        for (String bad : List.of("1234567", "123456789", "٠١٢٣٤٥٦٧")) {
            try {
                Pairing.redeem("AirMic2|10.1.1.2|48765|" + pin, bad, new Socket() {
                    @Override public void connect(SocketAddress host, int timeout) {
                        throw new AssertionError("Invalid PIN reached the wire");
                    }
                });
                throw new AssertionError("Invalid wire PIN");
            } catch (IOException expected) { }
        }
    }

    private static void cancelDiscovery() throws Exception {
        try (Pairing.Search old = new Pairing.Search(new Socket());
             Pairing.Search retry = new Pairing.Search(new Socket())) {
            DatagramSocket first = old.listen(0);
            int port = first.getLocalPort();
            old.close();
            check(first.isClosed() && old.request.isClosed());
            try {
                old.listen(port);
                throw new AssertionError("Cancelled worker reclaimed the port");
            } catch (SocketException expected) { }
            DatagramSocket second = retry.listen(port);
            old.close(); // Delayed cancellation must not affect a newer search.
            check(!second.isClosed());
            retry.stopListening();
            check(second.isClosed() && !retry.request.isClosed());
        }

        // Stall the handshake after receiving the client's first TLS byte.
        // Closing the search must interrupt the pending PIN exchange promptly.
        InetAddress local = InetAddress.getLoopbackAddress();
        try (ServerSocket pc = new ServerSocket(0, 1, local);
             Pairing.Search search = new Pairing.Search(new Socket() {
                 @Override public void connect(SocketAddress host, int timeout) throws IOException {
                     super.connect(new InetSocketAddress(local, pc.getLocalPort()), timeout);
                 }
             })) {
            pc.setSoTimeout(5000);
            CompletableFuture<Boolean> cancelled = CompletableFuture.supplyAsync(() -> {
                try {
                    Pairing.redeem("AirMic2|10.1.1.2|48765|" + pin, "01234567", search.request);
                    return false;
                } catch (IOException expected) {
                    return search.request.isClosed();
                } catch (GeneralSecurityException error) {
                    throw new RuntimeException(error);
                }
            });
            try (Socket client = pc.accept()) {
                client.setSoTimeout(5000);
                check(client.getInputStream().read() >= 0);
                search.close();
                check(cancelled.get(2, TimeUnit.SECONDS));
            }
        }
    }

    public static void main(String[] args) throws Exception {
        KeyStore keys = KeyStore.getInstance(new File(args[0]), "test-only".toCharArray());
        byte[] der = keys.getCertificate("test").getEncoded();
        pin = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(der));
        KeyManagerFactory managers = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
        managers.init(keys, "test-only".toCharArray());
        server = SSLContext.getInstance("TLS");
        server.init(managers.getKeyManagers(), null, null);
        checkCode("AirMic2|192.168.50.10|48765|" + pin + "|" + token);
        localizedPins();
        cancelDiscovery();
        declineBeforePhoneApproval();
        exchange('F', false);
        exchange('Y', false);  // Legacy receiver must fail closed.
        exchange('B', false);
        exchange('N', false);
        exchange('F', true);
        exchange('U', false);
        exchange('F', false, true);
        exchange('Y', false, true);
        exchange('N', false, true);
        System.out.println("PASS: QR rotation, private address validation, localized PINs, discovery cancellation, pinned TLS, auth, busy, denied, legacy rejection and Studio transfer.");
    }
}

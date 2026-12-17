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
        for (String invalid : List.of("127.0.0.1", "8.8.8.8", "192.168.01.4", "10.0.0.256", "172.32.0.1", "host")) {
            try {
                new Pairing(decoded.replace("192.168.50.10",invalid));
                throw new AssertionError(invalid);
            } catch (IOException expected) {}
        }
    }

    private static void exchange(char reply, boolean wrongPin) throws Exception {
        InetAddress local = InetAddress.getLoopbackAddress();
        try (SSLServerSocket listener = (SSLServerSocket)server.getServerSocketFactory()
                .createServerSocket(0, 1, local)) {
            listener.setSoTimeout(5000);
            CompletableFuture<Boolean> peer = CompletableFuture.supplyAsync(() -> {
                try (SSLSocket child = (SSLSocket)listener.accept()) {
                    child.setSoTimeout(5000);
                    byte[] auth = child.getInputStream().readNBytes(33);
                    check(!wrongPin);
                    check(new String(auth, StandardCharsets.US_ASCII).equals(token+"\n"));
                    child.getOutputStream().write(reply);
                    if (reply == 'Y') {
                        byte[] audio = child.getInputStream().readNBytes(960);
                        check(audio.length == 960 && audio[959] == 101);
                    }
                    return true;
                } catch (IOException e) {
                    if (wrongPin) return true;
                    throw new RuntimeException(e);
                }
            });
            Pairing pairing = new Pairing("AirMic1|10.1.1.2|" + listener.getLocalPort()
                    + "|" + (wrongPin ? "0".repeat(64) : pin) + "|" + token);
            // The real parser only accepts private IPs. Route this test connection
            // to our own machine without changing or bypassing the TLS logic.
            try (Socket outer = new Socket() {
                @Override public void connect(SocketAddress host, int timeout) throws IOException {
                    super.connect(new InetSocketAddress(local, listener.getLocalPort()), timeout);
                }
            }; SSLSocket tls = pairing.connect(outer)) {
                check(!wrongPin && reply == 'Y');
                byte[] audio = new byte[960];
                audio[959] = 101;
                tls.getOutputStream().write(audio);
            } catch (SSLHandshakeException expected) {
                check(wrongPin);
            } catch (Pairing.Rejected expected) {
                check(reply == 'B' || reply == 'N');
            }
            check(peer.get(7, TimeUnit.SECONDS));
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
        checkCode("AirMic1|192.168.50.10|48765|" + pin + "|" + token);
        exchange('Y', false);
        exchange('B', false);
        exchange('N', false);
        exchange('Y', true);
        System.out.println("PASS: QR rotation, private address validation, pinned TLS, auth, busy, denied and PCM transfer.");
    }
}

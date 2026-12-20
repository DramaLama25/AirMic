package local.airmic.phone;

import java.io.*;
import java.net.*;
import javax.net.ssl.*;
import com.google.zxing.*;
import com.google.zxing.common.*;
import com.google.zxing.qrcode.*;

/** Reads the Windows receiver's QR from stdin and sends distinct stereo samples through the real Studio encoder.
 * Run through pc_test.py, which starts a test receiver bound only to loopback. */
public class PcClient {
    private static Socket loopback(int port) {
        return new Socket() {
            @Override public void connect(SocketAddress host, int timeout) throws IOException {
                super.connect(new InetSocketAddress("127.0.0.1", port), timeout);
            }
        };
    }

    public static void main(String[] args) throws Exception {
        DataInputStream input = new DataInputStream(System.in);
        int size = input.readInt();
        byte[] image = input.readNBytes(size * size);
        LuminanceSource source = new PlanarYUVLuminanceSource(image, size,size,0,0,size,size,false);
        BinaryBitmap bitmap = new BinaryBitmap(new HybridBinarizer(source));
        String code;
        try {
            code = new QRCodeReader().decode(bitmap).getText();
        } catch (ReaderException firstPass) {
            // This fixture is a perfectly aligned, isolated QR. Some random
            // payloads confuse the position finder at one exact pixel scale.
            // The camera gets new preview frames, but this test has only one.
            System.out.println("Retrying aligned test image with PURE_BARCODE.");
            code = new QRCodeReader().decode(bitmap, java.util.Map.of(
                    DecodeHintType.PURE_BARCODE, true)).getText();
        }
        Pairing pairing = new Pairing(code).newSession();
        String endpoint = code.substring(0, code.lastIndexOf('|'));
        Pairing.offer(endpoint, pairing.host);
        try {
            Pairing.offer(endpoint, InetAddress.getLoopbackAddress());
            throw new AssertionError("Mismatched discovery address accepted");
        } catch (IOException expected) {}
        String pin = new String(input.readNBytes(8), java.nio.charset.StandardCharsets.US_ASCII);
        Pairing found = Pairing.redeem(endpoint, pin, loopback(pairing.port));
        Pairing nearby = Pairing.join(endpoint, loopback(pairing.port), digits -> {
            if (!digits.matches("[0-9]{6}")) throw new AssertionError("Confirmation code");
        }, () -> true);
        pairing = nearby.newSession();
        try (Socket outer = loopback(pairing.port); SSLSocket tls = pairing.connect(outer)) {
            if (pairing.noise(null, loopback(pairing.port))
                    || !pairing.noise(true, loopback(pairing.port))
                    || !pairing.noise(null, loopback(pairing.port))
                    || pairing.noise(false, loopback(pairing.port)))
                throw new AssertionError("Remote filter did not follow phone commands");
        }
        Pairing next = found.newSession();
        try (Socket outer = loopback(next.port); SSLSocket tls = next.connect(outer)) {
            if (next.noise(null, loopback(next.port))) throw new AssertionError("Unexpected noise state");
            try {
                pairing.noise(true, loopback(pairing.port));
                throw new AssertionError("Stale settings request accepted");
            } catch (IOException expected) {}
            StudioPcm pcm = new StudioPcm(StudioPcm.Format.STEREO_FLOAT);
            for (int i=0; i<10; i++) {
                // Both signals vary below one PCM16 step. The first takes
                // values adjacent to 0.25, the second is close to silence.
                for (int f = 0; f < StudioPcm.FRAMES; f++) {
                    pcm.samples[2*f] = .25f + (i*480 + f) * 0x1.0p-24f;
                    pcm.samples[2*f+1] = -((i+f) % 31 + 1) * 0x1.0p-25f;
                }
                pcm.append(pcm.remaining(), true);
                pcm.encode(true, false, 0);
                tls.getOutputStream().write(pcm.packet, 0, 17);
                tls.getOutputStream().write(pcm.packet, 17, pcm.packet.length - 17);
                Thread.sleep(10);
            }
        }
    }
}

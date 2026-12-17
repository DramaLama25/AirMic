package local.airmic.phone;

import java.io.*;
import java.net.*;
import javax.net.ssl.*;
import com.google.zxing.*;
import com.google.zxing.common.*;
import com.google.zxing.qrcode.*;

/** Reads the Windows receiver's QR from stdin and sends stereo-free sample blocks.
 * Run through pc_test.py, which starts a test receiver bound only to loopback. */
public class PcClient {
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
        Pairing pairing = new Pairing(code);
        try (Socket outer = new Socket() {
            @Override public void connect(SocketAddress host, int timeout) throws IOException {
                super.connect(new InetSocketAddress("127.0.0.1", pairing.port), timeout);
            }
        }; SSLSocket tls = pairing.connect(outer)) {
            for (int i=0; i<10; i++) {
                byte[] audio = new byte[960];
                audio[958] = (byte)i;
                tls.getOutputStream().write(audio);
                Thread.sleep(10);
            }
        }
    }
}

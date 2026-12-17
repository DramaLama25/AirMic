package local.airmic.phone;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.*;
import java.util.regex.*;
import javax.net.ssl.*;

/**
 * The QR is the trust anchor. Pinning verifies that the peer presents the
 * certificate from that code. Anyone who can replace the QR can substitute
 * another receiver, so scan directly from the intended PC and keep it private.
 */
final class Pairing {
    private static final Pattern CODE = Pattern.compile(
        "AirMic1\\|([0-9]{1,3}(?:\\.[0-9]{1,3}){3})\\|([1-9][0-9]{0,4})\\|([a-f0-9]{64})\\|([a-f0-9]{32})");
    final InetAddress host;
    final int port;
    private final byte[] fingerprint;
    private final byte[] password;

    Pairing(String content) throws IOException {
        Matcher m = CODE.matcher(content);
        if (!m.matches()) throw new IOException("Scan the AirMic pairing QR on the PC.");
        // Parse a numeric private address without DNS. A private address can
        // still be reachable via a VPN, so the certificate check remains essential.
        byte[] address = new byte[4];
        String[] parts = m.group(1).split("\\.");
        for (int i = 0; i < 4; i++) {
            int value = Integer.parseInt(parts[i]);
            if (value > 255 || !Integer.toString(value).equals(parts[i])) throw new IOException("Invalid IP");
            address[i] = (byte)value;
        }
        host = InetAddress.getByAddress(address);
        port = Integer.parseInt(m.group(2));
        if (!host.isSiteLocalAddress() || port > 65535) throw new IOException("Use a private Wi-Fi address.");

        fingerprint = new byte[32];
        for (int i = 0; i < fingerprint.length; i++) {
            fingerprint[i] = (byte)Integer.parseInt(m.group(3).substring(2*i, 2*i+2), 16);
        }
        password = (m.group(4) + "\n").getBytes(StandardCharsets.US_ASCII);
    }

    /** The receiver makes its own certificate. Trust that exact certificate for this
     * session only. We never install new roots or weaken the phone's other connections. */
    private final class CertificatePin implements X509TrustManager {
        public void checkServerTrusted(X509Certificate[] chain, String authType) throws CertificateException {
            try {
                byte[] actual = MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded());
                if (MessageDigest.isEqual(actual, fingerprint)) return;
            } catch (NoSuchAlgorithmException e) {
                throw new CertificateException(e);
            }
            throw new CertificateException("The PC identity changed. Scan its new QR.");
        }
        public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException {
            throw new CertificateException("This app only connects as a client.");
        }
        public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
    }

    SSLSocket connect(Socket socket) throws IOException, GeneralSecurityException {
        socket.connect(new InetSocketAddress(host, port), 6000);
        // Deliver small audio blocks immediately rather than batching TCP writes.
        socket.setTcpNoDelay(true);
        socket.setSoTimeout(6000);
        SSLContext context = SSLContext.getInstance("TLS");
        context.init(null, new TrustManager[] {new CertificatePin()}, null);
        SSLSocket tls = (SSLSocket)context.getSocketFactory().createSocket(
            socket, host.getHostAddress(), port, true);
        // Verify the pin before disclosing the token. The single-byte reply
        // must arrive before StreamService opens any recording device.
        tls.startHandshake();
        tls.getOutputStream().write(password);
        int reply = tls.getInputStream().read();
        if (reply != 'Y') throw new Rejected(reply == 'B');
        return tls;
    }

    static class Rejected extends IOException {
        // Keep this protocol class usable by the host JDK. Android's service
        // converts the rejection reason into a localized message.
        final boolean busy;
        Rejected(boolean busy) { this.busy = busy; }
    }
}

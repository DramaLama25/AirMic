package local.airmic.phone;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.*;
import java.util.function.IntSupplier;
import java.util.regex.*;
import javax.net.ssl.*;

/**
 * The QR is the trust anchor. Pinning verifies that the peer presents the
 * certificate from that code. Anyone who can replace the QR can substitute
 * another receiver, so scan directly from the intended PC and keep it private.
 */
final class Pairing {
    private static final Pattern CODE = Pattern.compile(
        "AirMic2\\|([0-9]{1,3}(?:\\.[0-9]{1,3}){3})\\|([1-9][0-9]{0,4})\\|([a-f0-9]{64})\\|([a-f0-9]{32})");
    final InetAddress host;
    final int port;
    private final byte[] fingerprint;
    private final byte[] password;
    private volatile byte[] controlKey;

    // Sharing a QR across successive calls must never share control keys.
    private Pairing(Pairing qr) {
        host = qr.host;
        port = qr.port;
        fingerprint = qr.fingerprint;
        password = qr.password;
    }

    Pairing newSession() { return new Pairing(this); }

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

    private SSLSocket secure(Socket socket) throws IOException, GeneralSecurityException {
        socket.connect(new InetSocketAddress(host, port), 6000);
        // Deliver small audio blocks immediately rather than batching TCP writes.
        socket.setTcpNoDelay(true);
        socket.setSoTimeout(6000);
        SSLContext context = SSLContext.getInstance("TLS");
        context.init(null, new TrustManager[] {new CertificatePin()}, null);
        SSLSocket tls = (SSLSocket)context.getSocketFactory().createSocket(
            socket, host.getHostAddress(), port, true);
        // Verify the exact certificate before disclosing any credentials.
        tls.startHandshake();
        return tls;
    }

    SSLSocket connect(Socket socket) throws IOException, GeneralSecurityException {
        return connect(socket, false);
    }

    SSLSocket connect(Socket socket, boolean wireless) throws IOException, GeneralSecurityException {
        return connect(socket, wireless ? 'U' : 'F');
    }

    SSLSocket connectPcm(Socket socket) throws IOException, GeneralSecurityException {
        return connect(socket, 'X');
    }

    private SSLSocket connect(Socket socket, char mode) throws IOException, GeneralSecurityException {
        controlKey = null;
        SSLSocket tls = secure(socket);
        byte[] auth = password.clone();
        if (mode != 'F') auth[32] = (byte)mode;
        if (mode == 'X') {
            // Complete a 49-byte control message even for a pre-0.4.1 PC. It
            // will explicitly decline, never treating framed PCM as Float32.
            auth = java.util.Arrays.copyOf(auth, 49);
            byte[] marker = "AirMic PCM v2   ".getBytes(StandardCharsets.US_ASCII);
            System.arraycopy(marker, 0, auth, 33, marker.length);
        }
        tls.getOutputStream().write(auth);
        int reply = tls.getInputStream().read();
        // A legacy 'Y' receiver would interpret float bytes as loud PCM16.
        if (reply != mode) throw new Rejected(reply == 'B');
        byte[] key = new byte[16];
        new DataInputStream(tls.getInputStream()).readFully(key);
        controlKey = key;
        return tls;
    }

    // A separate pinned connection lets the PC measure a round trip without
    // inserting probes into the audio stream or blocking a capture callback.
    void reportLink(Socket socket, IntSupplier channels) throws IOException, GeneralSecurityException {
        byte[] key = controlKey;
        if (key == null) return;
        try (SSLSocket tls = secure(socket)) {
            tls.setSoTimeout(4500);
            DataInputStream input = new DataInputStream(tls.getInputStream());
            OutputStream output = tls.getOutputStream();
            byte[] auth = java.util.Arrays.copyOf(password, 49);
            auth[32] = 'L';
            System.arraycopy(key, 0, auth, 33, key.length);
            output.write(auth);
            byte[] reply = new byte[6];
            reply[0] = 'L';
            while (key == controlKey) {
                int command = input.read();
                if (command < 0) throw new EOFException();
                if (command == 'B') throw new IOException("Previous link still closing");
                if (command != 'Q') return;
                input.readFully(reply, 1, 4);
                reply[5] = (byte)channels.getAsInt();
                output.write(reply);
            }
        }
    }

    // Discovery advertises a public endpoint, never the secret from the QR.
    // Compare the receiver tag on both screens before entering the PIN.
    static Pairing offer(String endpoint, InetAddress source) throws IOException {
        Pairing candidate = new Pairing(endpoint + "|00000000000000000000000000000000");
        if (!candidate.host.equals(source)) throw new IOException("Wrong source");
        return candidate;
    }

    // The UI can cancel before the listener starts, during receive, or during
    // TLS setup. Serialize binding with cancellation so an old worker can't
    // take the port back after the user immediately reopens Find PC.
    static final class Search implements AutoCloseable {
        private DatagramSocket listener;
        private boolean stopped;
        final Socket request;

        Search(Socket request) { this.request = request; }

        synchronized DatagramSocket listen(int port) throws SocketException {
            if (stopped || listener != null) throw new SocketException("Discovery stopped");
            return listener = new DatagramSocket(port);
        }

        synchronized void stopListening() {
            stopped = true;
            if (listener != null) listener.close();
        }

        @Override public void close() {
            stopListening();
            try { request.close(); } catch (IOException ignored) { }
        }
    }

    // Accept decimal digits from localized keyboards, preserving leading
    // zeroes. The protocol itself always takes exactly eight ASCII digits.
    static String pinDigits(CharSequence input) {
        StringBuilder digits = new StringBuilder(8);
        for (int i = 0; i < input.length();) {
            int cp = Character.codePointAt(input, i);
            int digit = Character.digit(cp, 10);
            if (digit < 0 || digits.length() == 8) return null;
            digits.append((char)('0' + digit));
            i += Character.charCount(cp);
        }
        return digits.toString();
    }

    // Discovery supplies a public certificate pin. The user must verify its
    // suffix AND this request's code on both screens before accepting.
    static Pairing join(String endpoint, Socket outer, java.util.function.Consumer<String> display,
                        java.util.function.BooleanSupplier confirmed)
            throws IOException, GeneralSecurityException {
        try (Socket socket = outer) {
            if (socket.isClosed()) throw new SocketException("Pairing cancelled");
            Pairing offer = new Pairing(endpoint + "|00000000000000000000000000000000");
            try (SSLSocket tls = offer.secure(socket)) {
                byte[] request = new byte[33];
                java.util.Arrays.fill(request, (byte)' ');
                request[0] = 'J';
                tls.getOutputStream().write(request);
                DataInputStream response = new DataInputStream(tls.getInputStream());
                if (response.read() != 'V') throw new IOException("Pairing unavailable");
                byte[] digits = new byte[6];
                response.readFully(digits);
                String code = new String(digits, StandardCharsets.US_ASCII);
                if (!code.matches("[0-9]{6}")) throw new IOException("Invalid pairing response");
                long end = System.nanoTime() + 30_000_000_000L;
                display.accept(code);
                tls.setSoTimeout(200);
                // Remain responsive to a PC decline or network change while
                // the phone is still showing its comparison prompt.
                while (!confirmed.getAsBoolean()) {
                    if (socket.isClosed() || System.nanoTime() >= end)
                        throw new IOException("Pairing expired");
                    try {
                        response.read();
                        throw new IOException("Pairing ended");
                    } catch (SocketTimeoutException waiting) { /* Check the dialog again. */ }
                }
                int remaining = (int)((end - System.nanoTime()) / 1_000_000L);
                if (remaining <= 0 || socket.isClosed()) throw new IOException("Pairing expired");
                tls.setSoTimeout(remaining);
                tls.getOutputStream().write('Y');
                if (response.read() != 'P') throw new IOException("Pairing declined");
                byte[] token = new byte[32];
                for (int offset = 0; offset < token.length;) {
                    remaining = (int)((end - System.nanoTime()) / 1_000_000L);
                    if (remaining <= 0) throw new IOException("Pairing expired");
                    tls.setSoTimeout(remaining);
                    int n = response.read(token, offset, token.length - offset);
                    if (n < 0) throw new EOFException();
                    offset += n;
                }
                return new Pairing(endpoint + "|" + new String(token, StandardCharsets.US_ASCII));
            }
        }
    }

    static Pairing redeem(String endpoint, String pin, Socket outer)
            throws IOException, GeneralSecurityException {
        try (Socket socket = outer) {
            if (socket.isClosed()) throw new SocketException("Pairing cancelled");
            if (!pin.matches("[0-9]{8}")) throw new IOException("Invalid PIN");
            Pairing offer = new Pairing(endpoint + "|00000000000000000000000000000000");
            try (SSLSocket tls = offer.secure(socket)) {
                byte[] request = new byte[33];
                java.util.Arrays.fill(request, (byte)' ');
                request[0] = 'P';
                System.arraycopy(pin.getBytes(StandardCharsets.US_ASCII), 0, request, 1, 8);
                if (socket.isClosed()) throw new SocketException("Pairing cancelled");
                tls.getOutputStream().write(request);
                DataInputStream response = new DataInputStream(tls.getInputStream());
                if (response.read() != 'P') throw new IOException("Pairing refused");
                byte[] token = new byte[32];
                response.readFully(token);
                return new Pairing(endpoint + "|" + new String(token, StandardCharsets.US_ASCII));
            }
        }
    }

    // Keep settings requests off the audio socket and recorder thread. A
    // delayed command from an older call cannot change the new call.
    boolean noise(Boolean desired) throws IOException, GeneralSecurityException {
        return noise(desired, new Socket());
    }

    boolean noise(Boolean desired, Socket socket) throws IOException, GeneralSecurityException {
        byte[] key = controlKey;
        try (Socket outer = socket) {
            if (key == null) throw new IOException("Session has ended");
            try (SSLSocket tls = secure(outer)) {
                byte[] request = new byte[49];
                System.arraycopy(password, 0, request, 0, 32);
                request[32] = (byte)(desired == null ? '?' : desired ? '1' : '0');
                System.arraycopy(key, 0, request, 33, key.length);
                tls.getOutputStream().write(request);
                int reply = tls.getInputStream().read();
                if (reply != '0' && reply != '1') throw new IOException("Control unavailable");
                return reply == '1';
            }
        }
    }

    static class Rejected extends IOException {
        // Keep this protocol class usable by the host JDK. Android's service
        // converts the rejection reason into a localized message.
        final boolean busy;
        Rejected(boolean busy) { this.busy = busy; }
    }
}

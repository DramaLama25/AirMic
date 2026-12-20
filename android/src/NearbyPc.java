package local.airmic.phone;

import android.app.AlertDialog;
import android.os.SystemClock;
import android.view.View;
import android.widget.Toast;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.HashSet;
import java.util.Locale;
import java.util.function.BiConsumer;

/** Short foreground companion discovery. Never request capture permissions here. */
final class NearbyPc {
    private final MainActivity activity;
    private final Pairing.Search discovery = new Pairing.Search(new Socket());
    private boolean closed;
    private Attempt attempt;

    NearbyPc(MainActivity activity) { this.activity = activity; }

    void start(BiConsumer<String, String> row) {
        new Thread(() -> listen(row), "Studio nearby").start();
    }

    private boolean active() {
        return !closed && !activity.isFinishing() && !activity.isDestroyed()
                && StreamService.current == null && StreamService.pairing == null;
    }

    private static String tag(String endpoint) {
        return endpoint.substring(endpoint.length() - 12).toUpperCase(Locale.ROOT);
    }

    private void listen(BiConsumer<String, String> row) {
        byte[] query = "AirMic2?".getBytes(StandardCharsets.US_ASCII);
        byte[] buffer = new byte[160];
        HashSet<String> seen = new HashSet<>();
        try (DatagramSocket socket = discovery.listen(0)) {
            socket.setBroadcast(true);
            socket.setSoTimeout(350);
            InetAddress local = InetAddress.getByAddress(new byte[]{-1, -1, -1, -1});
            DatagramPacket request = new DatagramPacket(query, query.length, local, 48767);
            long next = 0, end = SystemClock.elapsedRealtime() + 20000;
            while (!socket.isClosed() && SystemClock.elapsedRealtime() < end && seen.size() < 3) {
                long now = SystemClock.elapsedRealtime();
                if (now >= next) {
                    socket.send(request);
                    next = now + 1000;
                }
                DatagramPacket reply = new DatagramPacket(buffer, buffer.length);
                try { socket.receive(reply); }
                catch (SocketTimeoutException retry) { continue; }
                String endpoint = new String(buffer, 0, reply.getLength(), StandardCharsets.US_ASCII);
                try { Pairing.offer(endpoint, reply.getAddress()); }
                catch (IOException invalid) { continue; }
                if (!seen.add(endpoint)) continue;
                String label = "AirMic Studio · " + tag(endpoint) + "\n" + reply.getAddress().getHostAddress();
                activity.runOnUiThread(() -> {
                    if (active() && attempt == null) row.accept(endpoint, label);
                });
            }
        } catch (IOException | SecurityException unavailable) {
            // Wi-Fi isolation and network permissions vary. QR is independent.
        }
    }

    void close() {
        closed = true;
        discovery.close();
        if (attempt != null) attempt.cancel();
    }

    void choose(String endpoint) {
        if (!active() || attempt != null) return;
        discovery.stopListening();
        attempt = new Attempt(endpoint);
        attempt.start();
    }

    private final class Attempt {
        final String endpoint;
        final Socket socket = new Socket();
        volatile boolean accepted;
        String comparison;
        AlertDialog dialog;

        Attempt(String endpoint) { this.endpoint = endpoint; }

        void start() {
            dialog = new AlertDialog.Builder(activity)
                    .setTitle(tag(endpoint)).setMessage(R.string.connecting)
                    .setPositiveButton(R.string.ok, null)
                    .setNegativeButton(R.string.cancel, (d, i) -> cancel())
                    .setOnCancelListener(d -> cancel()).show();
            View ok = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
            ok.setVisibility(View.GONE);
            ok.setOnClickListener(v -> {
                if (!visible()) return;
                v.setVisibility(View.GONE);
                dialog.setMessage(activity.getString(R.string.connecting) + comparison);
                accepted = true;
            });
            new Thread(this::connect, "Studio pairing").start();
        }

        boolean visible() {
            return attempt == this && active() && dialog.isShowing();
        }

        void cancel() {
            if (attempt != this) return;
            attempt = null;
            dialog.dismiss();
            if (!closed) activity.retryNearby(NearbyPc.this);
            try { socket.close(); } catch (IOException ignored) { }
        }

        void confirm(String code) {
            activity.runOnUiThread(() -> {
                if (!visible()) return;
                comparison = "\n\n" + MicSettings.leftToRight(activity, tag(endpoint) + "   ·   " + code);
                dialog.setMessage(activity.getString(R.string.pair_compare) + comparison);
                dialog.getButton(AlertDialog.BUTTON_POSITIVE).setVisibility(View.VISIBLE);
            });
        }

        void connect() {
            try {
                Pairing pair = Pairing.join(endpoint, socket, this::confirm, () -> accepted);
                activity.runOnUiThread(() -> {
                    if (!visible()) return;
                    StreamService.setPairing(activity, pair);
                    cancel();
                    StreamService.message = 0;
                });
            } catch (IOException | GeneralSecurityException | RuntimeException error) {
                activity.runOnUiThread(() -> {
                    if (!visible()) return;
                    cancel();
                    Toast.makeText(activity, R.string.pair_failed, Toast.LENGTH_LONG).show();
                });
            }
        }
    }
}

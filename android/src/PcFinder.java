package local.airmic.phone;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.net.wifi.WifiManager;
import android.os.SystemClock;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.Toast;
import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.ArrayList;
import java.util.Locale;

/** Only listen while the user is looking for a PC. Discovery never starts capture. */
final class PcFinder {
    private final Activity activity;
    private final ArrayList<String> endpoints = new ArrayList<>();
    private final ArrayAdapter<String> names;
    private final Pairing.Search search = new Pairing.Search(new Socket());
    private AlertDialog dialog;
    private boolean chosen;

    PcFinder(Activity activity) {
        this.activity = activity;
        names = new ArrayAdapter<>(activity, android.R.layout.simple_list_item_1);
    }

    void start() {
        dialog = new AlertDialog.Builder(activity)
                .setTitle(R.string.find_instruction)
                .setAdapter(names, (d, i) -> enterPin(endpoints.get(i)))
                .setOnCancelListener(d -> close())
                .setNegativeButton(R.string.cancel, (d, i) -> close()).show();
        new Thread(this::listen, "AirMic discovery").start();
    }

    void close() {
        search.close();
        if (dialog != null) {
            dialog.dismiss();
            dialog = null;
        }
    }

    // Called only on the UI thread. A queued result can run after the dialog
    // has disappeared but before Android delivers its cancellation callback.
    private boolean visible() {
        return dialog != null && dialog.isShowing() && !activity.isFinishing() && !activity.isDestroyed();
    }

    private void listen() {
        WifiManager wifi = (WifiManager)activity.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        WifiManager.MulticastLock lock = null;
        try (DatagramSocket socket = search.listen(48767)) {
            // Some Wi-Fi chipsets filter broadcast traffic while in low power mode.
            if (wifi != null) {
                try {
                    lock = wifi.createMulticastLock("AirMic:find");
                    lock.acquire();
                } catch (RuntimeException unavailable) {
                    lock = null; // USB networking works without a Wi-Fi lock.
                }
            }
            socket.setSoTimeout(350);
            long end = SystemClock.elapsedRealtime() + 12000;
            byte[] data = new byte[160];
            java.util.HashSet<String> seen = new java.util.HashSet<>();
            while (!socket.isClosed() && seen.size() < 12 && SystemClock.elapsedRealtime() < end) {
                DatagramPacket p = new DatagramPacket(data, data.length);
                try { socket.receive(p); }
                catch (SocketTimeoutException retry) { continue; }
                String endpoint = new String(data, 0, p.getLength(), StandardCharsets.US_ASCII);
                try { Pairing.offer(endpoint, p.getAddress()); }
                catch (IOException invalid) { continue; }
                if (!seen.add(endpoint)) continue;
                String row = tag(endpoint) + "   ·   " + p.getAddress().getHostAddress();
                activity.runOnUiThread(() -> {
                    if (!visible() || chosen) return;
                    endpoints.add(endpoint);
                    names.add(row);
                });
            }
        } catch (IOException | SecurityException unavailable) {
            // QR is independent of multicast and broadcast support.
        } finally {
            if (lock != null && lock.isHeld()) lock.release();
        }
        activity.runOnUiThread(() -> {
            if (visible() && !chosen && endpoints.isEmpty()) {
                close();
                Toast.makeText(activity, R.string.find_empty, Toast.LENGTH_LONG).show();
            }
        });
    }

    private static String tag(String endpoint) {
        return endpoint.substring(endpoint.length() - 12).toUpperCase(Locale.ROOT);
    }

    private void enterPin(String endpoint) {
        if (!visible() || chosen || StreamService.current != null) return;
        chosen = true;
        search.stopListening();
        EditText pin = new EditText(activity);
        pin.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        pin.setTextDirection(View.TEXT_DIRECTION_LTR);
        pin.setSaveEnabled(false);
        // Normalize before Android's numeric key listener can discard non-ASCII
        // input. Reject overlong pastes instead of submitting a truncated PIN.
        pin.setFilters(new InputFilter[]{(src, start, end, dest, first, last) -> {
            CharSequence entered = src.subSequence(start, end);
            String digits = Pairing.pinDigits(entered);
            if (digits == null || dest.length() - (last - first) + digits.length() > 8)
                return dest.subSequence(first, last);
            return digits.contentEquals(entered) ? null : digits;
        }});
        dialog = new AlertDialog.Builder(activity).setTitle(tag(endpoint))
                .setMessage(R.string.pin_instruction).setView(pin)
                .setOnCancelListener(d -> close())
                .setNegativeButton(R.string.cancel, (d, i) -> close())
                .setPositiveButton(android.R.string.ok, null).show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (!visible() || !v.isEnabled() || StreamService.current != null) return;
            String code = pin.getText().toString();
            if (!code.matches("[0-9]{8}")) {
                pin.setError(activity.getString(R.string.pin_instruction));
                return;
            }
            pin.setEnabled(false);
            v.setEnabled(false);
            dialog.setMessage(activity.getString(R.string.connecting));
            new Thread(() -> {
                try {
                    Pairing pair = Pairing.redeem(endpoint, code, search.request);
                    activity.runOnUiThread(() -> {
                        if (!visible()) return;
                        close();
                        if (StreamService.current != null) return;
                        StreamService.setPairing(activity, pair);
                        StreamService.message = 0;
                    });
                } catch (IOException | GeneralSecurityException | RuntimeException error) {
                    activity.runOnUiThread(() -> {
                        if (!visible()) return;
                        close();
                        if (StreamService.current != null) return;
                        Toast.makeText(activity, R.string.pin_error, Toast.LENGTH_LONG).show();
                    });
                }
            }, "AirMic pairing").start();
        });
    }
}

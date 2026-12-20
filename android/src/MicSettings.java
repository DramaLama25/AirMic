package local.airmic.phone;

import android.content.Context;
import android.content.SharedPreferences;

/** Immutable snapshot shared between the settings screen and audio thread. */
final class MicSettings {
    // The numeric preset IDs are stored on disk and index the UI's labels and
    // hints. Changing their order requires a migration for existing installs.
    static final int HANDS_FREE = 0, NATURAL = 1, STANDARD = 2;
    static final int[] NAMES = {R.string.hands_free, R.string.natural, R.string.standard};
    static volatile MicSettings active;
    // The encoder reads this once per frame. Changing it never reopens a mic.
    static volatile int streamBits = 32;
    final int mode, db;
    final boolean automatic, mono;

    MicSettings(int mode, boolean automatic, int db, boolean mono) {
        this.mode = mode >= 0 && mode < NAMES.length ? mode : NATURAL;
        this.automatic = automatic;
        this.db = Math.max(0, Math.min(30, db));
        this.mono = mono;
    }

    static MicSettings preset(int mode, boolean mono) {
        return mode == HANDS_FREE ? new MicSettings(mode, true, 24, mono)
                                  : new MicSettings(mode, false, 0, mono);
    }

    // Gain changes apply on the next block. Only source and channel changes
    // require a new AudioRecord and a fresh route check.
    boolean sameCapture(MicSettings other) {
        return mode == other.mode && mono == other.mono;
    }

    static MicSettings load(Context context) {
        if (active == null) {
            SharedPreferences p = context.getSharedPreferences("mic", Context.MODE_PRIVATE);
            streamBits = depth(p.getInt("streamBits", 32));
            MicSettings defaults = preset(p.getInt("mode", NATURAL), p.getBoolean("mono", false));
            active = new MicSettings(defaults.mode, p.getBoolean("auto", defaults.automatic),
                    p.getInt("db", defaults.db), defaults.mono);
        }
        return active;
    }

    void save(Context context) {
        // Publish all fields together. The audio thread can take a
        // consistent snapshot for the next block without waiting on disk I/O.
        active = this;
        context.getSharedPreferences("mic", Context.MODE_PRIVATE).edit()
                .putInt("mode", mode).putBoolean("auto", automatic).putInt("db", db)
                .putBoolean("mono", mono).apply();
    }

    private static int depth(int bits) {
        return bits == 16 || bits == 24 ? bits : 32;
    }

    static void setDepth(Context c, int bits) {
        streamBits = depth(bits);
        c.getSharedPreferences("mic", Context.MODE_PRIVATE).edit().putInt("streamBits", streamBits).apply();
    }

    static String depthLabel() {
        int bits = streamBits;
        return bits == 32 ? "Float32" : "PCM" + bits;
    }

    // Transport is negotiated once per connection, independent of live gain,
    // input and channel settings. Existing installs keep uncompressed audio.
    static boolean wireless(Context c) {
        return c.getSharedPreferences("mic", Context.MODE_PRIVATE).getBoolean("opus", false);
    }

    static void setWireless(Context c, boolean enabled) {
        c.getSharedPreferences("mic", Context.MODE_PRIVATE).edit().putBoolean("opus", enabled).apply();
    }

    // Keep the sign next to its value inside right-to-left labels. Addresses
    // use the same isolation so the octets are always in network order.
    static String leftToRight(Context c, String text) {
        return c.getResources().getConfiguration().getLayoutDirection() == android.view.View.LAYOUT_DIRECTION_RTL
                ? "\u2066" + text + "\u2069" : text;
    }

    static String decibels(Context c, int value, boolean showZeroSign) {
        String sign = value > 0 || (showZeroSign && value == 0) ? "+" : "";
        return leftToRight(c, sign + value + " dB");
    }

    String summary(Context c) {
        return c.getString(NAMES[mode]) + "   •   " +
                (automatic ? c.getString(R.string.auto_level) : decibels(c, db, true))
                + (mono ? "   •   " + c.getString(R.string.mono_input) : "")
                + "   •   " + (wireless(c) ? "Opus" : depthLabel());
    }
}

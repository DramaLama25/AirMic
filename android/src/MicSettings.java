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
    final int mode, db;
    final boolean automatic;

    MicSettings(int mode, boolean automatic, int db) {
        this.mode = mode >= 0 && mode < NAMES.length ? mode : NATURAL;
        this.automatic = automatic;
        this.db = Math.max(0, Math.min(30, db));
    }

    static MicSettings preset(int mode) {
        return mode == HANDS_FREE ? new MicSettings(mode, true, 24)
                                  : new MicSettings(mode, false, 0);
    }

    static MicSettings load(Context context) {
        if (active == null) {
            SharedPreferences p = context.getSharedPreferences("mic", Context.MODE_PRIVATE);
            MicSettings defaults = preset(p.getInt("mode", NATURAL));
            active = new MicSettings(defaults.mode, p.getBoolean("auto", defaults.automatic),
                    p.getInt("db", defaults.db));
        }
        return active;
    }

    void save(Context context) {
        // Publish all three fields together. The audio thread can take a
        // consistent snapshot for the next block without waiting on disk I/O.
        active = this;
        context.getSharedPreferences("mic", Context.MODE_PRIVATE).edit()
                .putInt("mode", mode).putBoolean("auto", automatic).putInt("db", db).apply();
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
                (automatic ? c.getString(R.string.auto_level) : decibels(c, db, true));
    }
}

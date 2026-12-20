package local.airmic.phone;

import android.Manifest;
import android.app.Activity;
import android.app.KeyguardManager;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.PowerManager;
import android.widget.TextView;
import java.util.UUID;

/**
 * A fresh, visible activity starts microphone services from a tile or widget.
 * The private request expires on pause, even if Android delays service startup.
 * No saved state, intent or launcher widget ever contains the PC credentials.
 */
public final class ShortcutActivity extends Activity {
    private static ShortcutActivity pending;
    private final String request = UUID.randomUUID().toString();
    private Pairing target;
    private boolean fresh;

    static Intent intent(Context context) {
        return new Intent(context, ShortcutActivity.class).setAction(ShortcutPolicy.shortcutStart())
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_HISTORY);
    }

    static PendingIntent button(Context context) {
        return PendingIntent.getActivity(context, 0, intent(context), PendingIntent.FLAG_IMMUTABLE);
    }

    static boolean unlocked(Context context) {
        KeyguardManager keyguard = context.getSystemService(KeyguardManager.class);
        PowerManager power = context.getSystemService(PowerManager.class);
        return power != null && power.isInteractive() && keyguard != null
                && !keyguard.isKeyguardLocked() && !keyguard.isDeviceLocked();
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        target = StreamService.pairing;
        fresh = state == null
                && (getIntent().getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) == 0;
        TextView status = new TextView(this);
        int inset = (int)(24 * getResources().getDisplayMetrics().density);
        status.setPadding(inset, inset, inset, inset);
        status.setText(R.string.notification_connecting);
        setContentView(status);
    }

    private boolean notificationsVisible() {
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager == null || !manager.areNotificationsEnabled()) return false;
        android.app.NotificationChannel channel = manager.getNotificationChannel(StreamService.CHANNEL);
        return channel == null || channel.getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    private boolean allowed(boolean tap) {
        return ShortcutPolicy.start(tap && ShortcutPolicy.shortcutStart().equals(getIntent().getAction()), unlocked(this),
                target != null && target == StreamService.pairing,
                checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                        && notificationsVisible(),
                StreamService.current == null);
    }

    @Override protected void onPostResume() {
        super.onPostResume();
        boolean tap = fresh;
        fresh = false;
        if (pending == null && allowed(tap)) {
            pending = this;
            try {
                // This activity is visible. The service promotes immediately
                // on acceptance, but a delayed request can still be cancelled.
                startService(new Intent(this, StreamService.class).setAction(request));
                return;
            } catch (RuntimeException denied) {
                pending = null;
            }
        }
        openApp();
    }

    @Override protected void onPause() {
        if (pending == this) pending = null;
        super.onPause();
    }

    private void openApp() {
        startActivity(new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        finish();
    }

    // Both activities and the service dispatch lifecycle callbacks on the main thread.
    static boolean accepts(String action) {
        return pending != null && pending.request.equals(action) && pending.allowed(!pending.isFinishing());
    }

    static void complete(String action) {
        if (pending == null || !pending.request.equals(action)) return;
        ShortcutActivity caller = pending;
        pending = null;
        if (StreamService.current == null) caller.openApp();
        else caller.finish();
    }
}

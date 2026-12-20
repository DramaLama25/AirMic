package local.airmic.phone;

import java.util.UUID;

/** A shortcut can open the app without starting a microphone. */
final class ShortcutPolicy {
    private ShortcutPolicy() {}

    // Widget PendingIntents can survive a process restart. Change the action
    // on every pairing and accepted start, never putting credentials in it.
    // All reads and writes happen on the Android main thread.
    private static String idle = UUID.randomUUID().toString();

    static void invalidateStarts() {
        idle = UUID.randomUUID().toString();
    }

    static String shortcutStart() {
        return "local.airmic.phone.SHORTCUT_TAP." + idle;
    }

    static String appStart() {
        return SessionControls.START + "." + idle;
    }

    static String dialogAction(SessionControls owner, boolean live) {
        return owner == null ? null : live ? owner.muteAction() : owner.stop;
    }

    static boolean stopOnTaskRemoval(String removedClass, String shortcutClass) {
        // The short-lived task that launched the service finishes immediately.
        // Every other removal, including an unknown root, still stops capture.
        return !shortcutClass.equals(removedClass);
    }

    static boolean start(boolean freshTap, boolean unlocked, boolean paired,
                         boolean permitted, boolean idle) {
        return freshTap && unlocked && paired && permitted && idle;
    }

    static boolean changeMute(SessionControls controls, String action, boolean unlocked) {
        // Mute and Stop remain available on a locked device. Resuming live
        // audio always requires an unlocked device and the current revision.
        return (!controls.muted() || unlocked) && controls.applyMute(action);
    }
}

package local.airmic.phone;

/** Reproduce locked, stale and simultaneous surface actions on the host JDK. */
public final class ShortcutPolicyTest {
    private static void check(boolean ok, String detail) {
        if (!ok) throw new AssertionError(detail);
    }

    public static void main(String[] args) {
        String shortcutTask = "local.airmic.phone.ShortcutActivity";
        check(!ShortcutPolicy.stopOnTaskRemoval(shortcutTask, shortcutTask),
                "Closing the temporary start task stopped the new microphone.");
        check(ShortcutPolicy.stopOnTaskRemoval("local.airmic.phone.MainActivity", shortcutTask),
                "Swiping away the main task did not stop the microphone.");
        check(ShortcutPolicy.stopOnTaskRemoval(null, shortcutTask), "An unknown task kept recording.");

        String oldWidget = ShortcutPolicy.shortcutStart();
        String oldApp = ShortcutPolicy.appStart();
        check(!oldWidget.equals(oldApp), "A shortcut action could bypass the visible activity.");
        check(ShortcutPolicy.shortcutStart().equals(oldWidget), "A redraw invalidated the idle widget.");
        ShortcutPolicy.invalidateStarts(); // Re-pair.
        String currentWidget = ShortcutPolicy.shortcutStart();
        check(!currentWidget.equals(oldWidget) && !oldApp.equals(ShortcutPolicy.appStart()),
                "A start request survived a pairing change.");
        ShortcutPolicy.invalidateStarts(); // Start, then stop.
        check(!currentWidget.equals(ShortcutPolicy.shortcutStart()),
                "A delayed idle tap can start a second call.");

        for (int states = 0; states < 32; states++) {
            boolean fresh = (states & 1) != 0;
            boolean unlocked = (states & 2) != 0;
            boolean paired = (states & 4) != 0;
            boolean allowed = (states & 8) != 0;
            boolean idle = (states & 16) != 0;
            check(ShortcutPolicy.start(fresh, unlocked, paired, allowed, idle) == (states == 31),
                    "Incorrect startup decision for state " + states);
        }

        SessionControls controls = new SessionControls();
        String connecting = ShortcutPolicy.dialogAction(controls, false);
        String live = ShortcutPolicy.dialogAction(controls, true);
        check(!connecting.equals(live), "A connecting dialog survived the first live input.");
        String widgetMute = controls.muteAction();
        check(ShortcutPolicy.changeMute(controls, widgetMute, false), "Locked mute failed.");
        check(!live.equals(ShortcutPolicy.dialogAction(controls, true)), "The live dialog survived mute.");
        String notificationUnmute = controls.muteAction();
        check(!ShortcutPolicy.changeMute(controls, notificationUnmute, false), "Locked unmute accepted.");
        check(controls.muted(), "Audio resumed while locked.");
        check(!ShortcutPolicy.changeMute(controls, widgetMute, true), "Stale mute reversed itself.");
        check(ShortcutPolicy.changeMute(controls, notificationUnmute, true), "Unlocked unmute failed.");
        check(!controls.muted(), "Still muted after unmute.");
        check(ShortcutPolicy.changeMute(controls, controls.muteAction(), true), "Tile mute failed.");
        check(!ShortcutPolicy.changeMute(controls, notificationUnmute, true), "Stale action resumed audio.");

        SessionControls next = new SessionControls();
        check(!live.equals(ShortcutPolicy.dialogAction(next, true))
                && !connecting.equals(ShortcutPolicy.dialogAction(next, false)),
                "An old tile dialog matched a replacement session.");
        check(!ShortcutPolicy.changeMute(next, widgetMute, true), "Stale widget affected the next call.");
        check(ShortcutPolicy.changeMute(next, next.muteAction(), true), "New session failed to mute.");
        check(!ShortcutPolicy.changeMute(next, notificationUnmute, true), "Old notification resumed a new call.");
        check(next.muted(), "A delayed action unmuted the current call.");
        System.out.println("PASS: shortcut task removal, idle starts, tile state, lock screen and stale controls.");
    }
}

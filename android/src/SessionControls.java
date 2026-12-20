package local.airmic.phone;

import java.util.UUID;

/**
 * Commands are part of the Intent action so Android treats each one as a
 * distinct PendingIntent. A stopped service's notification must never affect
 * its replacement, even after process recreation. Only the UI thread writes
 * this state. The recorder snapshots the revision for each 10 ms block.
 */
final class SessionControls {
    static final String START = "local.airmic.phone.START";
    private static final String MUTE = "local.airmic.phone.MUTE.";
    private static final String UNMUTE = "local.airmic.phone.UNMUTE.";
    private final String session = UUID.randomUUID().toString();
    final String stop = "local.airmic.phone.STOP." + session;
    private volatile int revision;

    boolean muted() {
        return (revision & 1) != 0;
    }

    int revision() {
        return revision;
    }

    // Drop a block spanning mute and unmute even if both happened during
    // one blocking read. Revisions alternate between live (even) and muted.
    boolean canSend(int startRevision) {
        return (startRevision & 1) == 0 && startRevision == revision;
    }

    // A recorder may have accumulated samples during a mute, even when
    // both taps happened while a socket write was blocked. Never re-label
    // buffered audio with a newer live revision.
    boolean needsFreshRecorder(int opened) {
        int now = revision;
        return now != opened && (now & 1) == 0;
    }

    String muteAction() {
        return (muted() ? UNMUTE : MUTE) + session + "." + revision;
    }

    // Both buttons send the intent that matched their label when rendered.
    // Once either button succeeds, ignore duplicate taps and old notifications.
    boolean applyMute(String action) {
        if (!muteAction().equals(action)) return false;
        revision++;
        return true;
    }
}

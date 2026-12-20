package local.airmic.phone;

import java.util.Arrays;
import java.util.List;

/** Reproduce delayed taps and audio port changes without Android hardware. */
public final class ControlTest {
    private static void check(boolean ok, String detail) {
        if (!ok) throw new AssertionError(detail);
    }

    private static void commands() {
        SessionControls session = new SessionControls();
        int live = session.revision();
        check(session.canSend(live), "New session started muted.");
        String appMute = session.muteAction();
        String notificationMute = session.muteAction();
        check(session.applyMute(appMute) && session.muted(), "First tap must mute.");
        int muted = session.revision();
        check(!session.canSend(live) && !session.canSend(muted), "Mute leaked a capture block.");
        check(!session.applyMute(notificationMute) && session.muted(), "Duplicate tap unmuted the mic.");

        String unmute = session.muteAction();
        check(session.applyMute(unmute) && !session.muted(), "Unmute failed.");
        check(!session.canSend(live) && !session.canSend(muted) && session.canSend(session.revision()),
                "A block spanning a short mute was accepted.");
        check(!session.applyMute(unmute) && !session.muted(), "Duplicate unmute changed state.");
        check(!session.applyMute(appMute), "First mute was accepted after a full cycle.");
        check(session.applyMute(session.muteAction()), "Fresh mute failed.");
        check(!session.applyMute(unmute) && session.muted(), "Stale unmute reopened audio.");

        SessionControls next = new SessionControls();
        check(!next.stop.equals(session.stop), "Stop must be scoped to one session.");
        check(!next.applyMute(appMute), "Restart accepted a previous session's first command.");
        check(next.applyMute(next.muteAction()), "New session failed to mute.");
        check(!next.applyMute(unmute) && next.muted(), "Old notification unmuted a new session.");
        check(!next.applyMute(null) && !next.applyMute(SessionControls.START)
                && !next.applyMute(next.stop) && next.muted(), "Unrelated intent changed mute.");
    }

    private static final class Port implements InputChoice.Device {
        private final String name;
        private final int id;
        Port(String name, int id) { this.name = name; this.id = id; }
        public String name() { return name; }
        public int id() { return id; }
    }

    private static void inputs() {
        Port a = new Port("USB · Desk mic", 11);
        Port b = new Port(a.name(), 23);
        List<Port> devices = Arrays.asList(a, b);
        InputChoice first = InputChoice.pick(devices, 0);
        InputChoice second = InputChoice.pick(devices, 1);
        check(!first.displayName().equals(second.displayName()), "Identical picker labels.");
        check(second.resolve(devices) == 1, "Second device resolved to the first.");
        check(second.resolve(Arrays.asList(b, a)) == 0, "Selection depended on enumeration order.");
        check(second.resolve(Arrays.asList(a)) == -1, "Missing mic silently switched to its twin.");
        check(second.resolve(Arrays.asList(new Port("Other mic", b.id()))) == -1, "Reused port ID.");

        InputChoice restored = InputChoice.restore(second.name, second.ambiguous);
        check(restored.resolve(devices) == -1 && restored.resolve(Arrays.asList(b)) == -1,
                "Restored a choice that requires manual selection.");
        InputChoice unique = InputChoice.pick(Arrays.asList(a), 0);
        check(unique.displayName().equals(a.name()), "Unique name should retain its label.");
        check(unique.resolve(Arrays.asList(b)) == -1, "New port stole a live selection.");
        InputChoice previousVersion = InputChoice.restore(a.name(), false);
        check(previousVersion.resolve(devices) == -1, "Old preference matched two inputs.");
        check(previousVersion.resolve(Arrays.asList(b)) == 0, "Unique saved name failed to restore.");
        Port system = new Port("Android default", InputChoice.NO_ID);
        check(InputChoice.pick(Arrays.asList(system), 0).resolve(Arrays.asList(a, system)) == 1,
                "System routes must work without a device ID.");
    }

    public static void main(String[] args) {
        commands();
        inputs();
        System.out.println("PASS: session controls and microphone selection.");
    }
}

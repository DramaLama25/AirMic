package local.airmic.phone;

import java.util.List;

/** A device name can outlive an Android audio port. A port ID is temporary. */
final class InputChoice {
    interface Device {
        String name();
        int id();
    }

    static final int NO_ID = -1;
    final String name;
    final int id;
    final boolean ambiguous;

    private InputChoice(String name, int id, boolean ambiguous) {
        this.name = name;
        this.id = id;
        this.ambiguous = ambiguous;
    }

    static InputChoice restore(String name, boolean ambiguous) {
        return new InputChoice(name, NO_ID, ambiguous);
    }

    static InputChoice pick(List<? extends Device> options, int index) {
        Device choice = options.get(index);
        boolean duplicate = false;
        for (int i = 0; i < options.size(); i++) {
            if (i != index && choice.name().equals(options.get(i).name())) {
                duplicate = true;
                break;
            }
        }
        return new InputChoice(choice.name(), choice.id(), duplicate);
    }

    int resolve(List<? extends Device> options) {
        int match = -1;
        int count = 0;
        for (int i = 0; i < options.size(); i++) {
            Device candidate = options.get(i);
            if (!name.equals(candidate.name())) continue;
            if (id != NO_ID && candidate.id() == id) return i;
            match = i;
            count++;
        }
        // A live selection must still be present, even if a different device
        // now has the only matching name. Only restore an unambiguous name.
        return id == NO_ID && !ambiguous && count == 1 ? match : -1;
    }

    String displayName() {
        return ambiguous && id != NO_ID ? name + " (#" + id + ")" : name;
    }
}

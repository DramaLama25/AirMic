package local.airmic.phone;

import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.os.Build;
import java.util.ArrayList;
import java.util.List;
import static android.media.AudioDeviceInfo.*;

/** Separate the input device (which mic) from the preset (how to process it). */
final class MicInput implements InputChoice.Device {
    // These are also the keys stored by earlier versions. Never translate
    // the stored key or Android could lose the selection on a locale change.
    static final String PHONE = "Phone mic", SYSTEM = "Android default";
    static final String LEGACY = "Bluetooth headset";
    static volatile InputChoice selected;
    final String name;
    final AudioDeviceInfo device;
    final boolean bluetooth;
    private AudioManager manager;
    private boolean request, modeSet;

    MicInput(String name, AudioDeviceInfo device, boolean bluetooth) {
        this.name = name;
        this.device = device;
        this.bluetooth = bluetooth;
    }

    @Override public String name() { return name; }
    @Override public int id() {
        return device == null || PHONE.equals(name) ? InputChoice.NO_ID : device.getId();
    }

    static void load(Context c) {
        if (selected == null) {
            SharedPreferences p = c.getSharedPreferences("mic", Context.MODE_PRIVATE);
            selected = InputChoice.restore(p.getString("input", PHONE), p.getBoolean("ambiguous", false));
        }
    }

    static void select(Context c, InputChoice choice) {
        selected = choice;
        // Never persist an audio port ID. Android may reuse it after a reboot.
        c.getSharedPreferences("mic", Context.MODE_PRIVATE).edit()
                .putString("input", choice.name).putBoolean("ambiguous", choice.ambiguous).apply();
    }

    static boolean wireless(int type) {
        return type == TYPE_BLUETOOTH_SCO || type == TYPE_BLE_HEADSET;
    }

    static String describe(AudioDeviceInfo d) {
        if (d == null) return "Checking input…";
        int t = d.getType();
        if (t == TYPE_BUILTIN_MIC) return PHONE;
        String kind = wireless(t) ? "Bluetooth" : t == TYPE_WIRED_HEADSET ? "Wired" :
                t == TYPE_USB_HEADSET || t == TYPE_USB_DEVICE || t == TYPE_USB_ACCESSORY ? "USB" : "External";
        return kind + " · " + d.getProductName();
    }

    // Translate only at display time. Leave device product names untouched.
    static String label(Context context, String name) {
        if (PHONE.equals(name)) return context.getString(R.string.phone_mic);
        if (SYSTEM.equals(name)) return context.getString(R.string.system_mic);
        if (LEGACY.equals(name)) return context.getString(R.string.bt_headset);
        if (name.isEmpty() || name.equals("Checking input…")) return context.getString(R.string.checking_input);
        if (name.startsWith("Wired · ")) return context.getString(R.string.wired) + name.substring(5);
        if (name.startsWith("External · ")) return context.getString(R.string.external) + name.substring(8);
        return name;
    }

    // Enumerate again every time the user opens the picker. Android device
    // IDs can change when a USB mic is unplugged or Bluetooth reconnects.
    static List<MicInput> available(Context c) {
        AudioManager audio = c.getSystemService(AudioManager.class);
        List<MicInput> choices = new ArrayList<>();
        AudioDeviceInfo builtIn = null;
        for (AudioDeviceInfo d : audio.getDevices(AudioManager.GET_DEVICES_INPUTS)) {
            int t = d.getType();
            if (t == TYPE_BUILTIN_MIC && builtIn == null) builtIn = d;
            if (t == TYPE_WIRED_HEADSET || t == TYPE_USB_HEADSET || t == TYPE_USB_DEVICE ||
                    t == TYPE_USB_ACCESSORY || t == TYPE_LINE_ANALOG || t == TYPE_LINE_DIGITAL) {
                choices.add(new MicInput(describe(d), d, false));
            }
        }
        choices.add(0, new MicInput(PHONE, builtIn, false));
        choices.add(1, new MicInput(SYSTEM, null, false));
        try {
            if (Build.VERSION.SDK_INT >= 31) {
                // Android expects the communication OUTPUT device here.
                // The system routes its matching headset microphone for us.
                for (AudioDeviceInfo d : audio.getAvailableCommunicationDevices())
                    if (wireless(d.getType())) choices.add(new MicInput(describe(d), d, true));
            } else if (audio.isBluetoothScoAvailableOffCall()) {
                choices.add(new MicInput(LEGACY, null, true));
            }
        } catch (RuntimeException ignored) {
            // Some vendors restrict querying communication devices.
        }
        return choices;
    }

    static MicInput find(Context c, InputChoice selection) {
        List<MicInput> choices = available(c);
        int index = selection.resolve(choices);
        if (index < 0) throw new Unavailable();
        return choices.get(index);
    }

    int rate() {
        // Android 8–11's old SCO capture API requires an 8 kHz mono source.
        return bluetooth && Build.VERSION.SDK_INT < 31 ? 8000 : 48000;
    }

    @SuppressWarnings("deprecation")
    void begin(Context c) {
        if (!bluetooth) return;
        manager = c.getSystemService(AudioManager.class);
        try {
            if (manager.getMode() == AudioManager.MODE_IN_CALL) throw new Unavailable();
            if (manager.getMode() == AudioManager.MODE_NORMAL) {
                manager.setMode(AudioManager.MODE_IN_COMMUNICATION);
                modeSet = true;
            }
            if (Build.VERSION.SDK_INT >= 31) {
                if (!manager.setCommunicationDevice(device)) throw new Unavailable();
                request = true;
            } else {
                manager.startBluetoothSco();
                request = true;
                manager.setBluetoothScoOn(true);
            }
        } catch (RuntimeException failure) {
            end();
            throw new Unavailable();
        }
    }

    void prefer(AudioRecord recorder) {
        if (!bluetooth && device != null && !recorder.setPreferredDevice(device) && !PHONE.equals(name))
            throw new Unavailable();
    }

    boolean matches(AudioDeviceInfo actual) {
        // Only the explicit Android default choice allows automatic rerouting.
        // A preferred device is a request. Read the actual route during capture.
        if (SYSTEM.equals(name)) return true;
        if (actual == null) return false;
        if (PHONE.equals(name)) return actual.getType() == TYPE_BUILTIN_MIC;
        if (!bluetooth) return device != null && device.getId() == actual.getId();
        if (!wireless(actual.getType())) return false;
        // Legacy SCO reports only the route type. On newer Android versions
        // the headset's input and output can have distinct IDs, so compare the
        // requested communication output with the active communication output.
        if (Build.VERSION.SDK_INT < 31) return true;
        AudioDeviceInfo sink = manager.getCommunicationDevice();
        return sink != null && sink.getId() == device.getId();
    }

    @SuppressWarnings("deprecation")
    void end() {
        // Both normal teardown and a partial failure in begin() arrive here.
        // Undo only the requests this instance made, including mode changes
        // that succeeded before a headset rejected the route.
        if (manager == null) return;
        try {
            if (request && Build.VERSION.SDK_INT >= 31) manager.clearCommunicationDevice();
            else if (request) {
                try { manager.setBluetoothScoOn(false); }
                finally { manager.stopBluetoothSco(); }
            }
        } catch (RuntimeException ignored) { }
        if (modeSet) {
            try { manager.setMode(AudioManager.MODE_NORMAL); } catch (RuntimeException ignored) { }
        }
        request = modeSet = false;
        manager = null;
    }

    static final class Unavailable extends RuntimeException { }
}

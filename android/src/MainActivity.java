package local.airmic.phone;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.view.*;
import android.widget.*;
import java.io.IOException;

/** The main screen guides the user through scan, confirmation and live streaming. */
public final class MainActivity extends Activity {
    // Activity-local colors are resolved again on every Android theme change.
    // The service keeps the live socket and pairing independent of these views.
    private int background, surface, accent, onAccent, textColor, secondaryText, warning, idleMeter;
    private static final int CAMERA = 20, MIC = 21;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private LinearLayout page;
    private TextView hint;
    private Scanner scanner;
    private Meter meter;
    private String previous = "";
    private boolean resumed, pendingStart, pendingScan;
    private TextView micSummary, liveGain, sourceName, activeInput;
    private ProgressBar liveLevel;
    private PcNoiseControl pcNoise;
    private Switch wireless;
    private boolean keepScreenOn;
    private AlertDialog settingsDialog, inputDialog, helpDialog, noticesDialog, usbDialog, setupDialog;
    private boolean cameraWasOpen;
    private PcFinder finder;
    private NearbyPc nearby;
    private LinearLayout nearbyRows;
    private boolean comparingPc;
    private enum Screen { SETTINGS, INPUT, HELP, NOTICES, SCANNER, USB, SETUP }
    private Screen restore;

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private GradientDrawable shape(int color, int radius) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(radius));
        return bg;
    }
    // Keep button boundaries distinct even on a nearly white page. Cards
    // without an outline are read-only and use the same surface color.
    private GradientDrawable outlinedButton(int radius) {
        GradientDrawable button = shape(surface, radius);
        button.setStroke(dp(1), idleMeter);
        return button;
    }
    private void add(LinearLayout parent, View v, int width, int height, int margin) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(width, height);
        lp.topMargin = dp(margin);
        parent.addView(v, lp);
    }
    private TextView text(LinearLayout target, String value, int size, int color, int margin, boolean bold) {
        TextView t = new TextView(this);
        t.setText(value);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setLineSpacing(0, 1.12f);
        t.setGravity(Gravity.CENTER);
        if (bold) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        add(target, t, -1, -2, margin);
        return t;
    }
    private Button button(String title, boolean primary, View.OnClickListener tap) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setText(title);
        b.setTextSize(17);
        b.setTextColor(primary ? onAccent : textColor);
        b.setBackground(primary ? shape(accent, 18) : outlinedButton(18));
        b.setPadding(dp(12), dp(8), dp(12), dp(8));
        b.setMinHeight(dp(58));
        b.setOnClickListener(tap);
        return b;
    }
    private Button action(String title, boolean primary, View.OnClickListener tap) {
        Button b = button(title, primary, tap);
        add(page, b, -1, -2, 12);
        return b;
    }
    private void actionRow(Button first, Button second) {
        LinearLayout row = new LinearLayout(this);
        LinearLayout.LayoutParams next = new LinearLayout.LayoutParams(0, -1, 1);
        if (first != null) {
            first.setTextSize(15);
            row.addView(first, new LinearLayout.LayoutParams(0, -1, 1));
            next.setMarginStart(dp(8));
        }
        second.setTextSize(15);
        row.addView(second, next);
        add(page, row, -1, -2, 12);
    }
    private Switch toggle(int label) {
        Switch control = new Switch(this);
        control.setText(label);
        control.setTextColor(textColor);
        control.setTextSize(16);
        control.setSwitchPadding(dp(12));
        control.setMinHeight(dp(48));
        return control;
    }
    private void header() {
        closeNearby();
        nearbyRows = null;
        page.removeAllViews();
        ((ScrollView)page.getParent()).scrollTo(0, 0);
        ImageView mark = new ImageView(this);
        mark.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        mark.setImageResource(R.drawable.icon);
        add(page, mark, dp(52), dp(52), 8);
        text(page, "AirMic Studio", 24, textColor, 10, true);
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        background = getColor(R.color.background);
        surface = getColor(R.color.surface);
        accent = getColor(R.color.accent);
        onAccent = getColor(R.color.on_accent);
        textColor = getColor(R.color.text);
        secondaryText = getColor(R.color.secondary_text);
        warning = getColor(R.color.warning);
        idleMeter = getColor(R.color.idle_meter);
        restore = (Screen)getLastNonConfigurationInstance();
        MicSettings.load(this);
        MicInput.load(this);
        keepScreenOn = getPreferences(MODE_PRIVATE).getBoolean("keepScreenOn", false);
        // Keep controls clear of the status bar and gesture area on Android 15.
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(background);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            scroll.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return insets;
            });
        }
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER);
        page.setPadding(dp(24), dp(24), dp(24), dp(32));
        scroll.addView(page);
        setContentView(scroll);
    }

    @Override public void onResume() {
        super.onResume();
        MicWidget.refresh(this);
        resumed = true;
        cameraWasOpen = false;
        if (restore == Screen.SCANNER && allowed(Manifest.permission.CAMERA)) pendingScan = true;
        if (pendingScan) beginScan();
        if (pendingStart) startMic();
        refresh.run();
        if (restore == Screen.SETTINGS || restore == Screen.INPUT || restore == Screen.HELP) showSettings();
        if (restore == Screen.NOTICES) showNotices();
        if (restore == Screen.USB) showUsbSetup();
        if (restore == Screen.SETUP) showSetupHelp();
        restore = null;
        searchNearby();
    }
    @Override public void onPause() {
        resumed = false;
        closeNearby();
        if (pcNoise != null) pcNoise.bind(null);
        closeFinder();
        page.setKeepScreenOn(false);
        ui.removeCallbacks(refresh);
        cameraWasOpen = scanner != null;
        endScan();
        super.onPause();
    }

    // Keep only the screen name across activity recreation. This in-memory
    // value is never written to disk and cannot reopen the camera on cold start.
    @Override public Object onRetainNonConfigurationInstance() {
        if (cameraWasOpen) return Screen.SCANNER;
        if (setupDialog != null && setupDialog.isShowing()) return Screen.SETUP;
        if (usbDialog != null && usbDialog.isShowing()) return Screen.USB;
        if (noticesDialog != null && noticesDialog.isShowing()) return Screen.NOTICES;
        if (helpDialog != null && helpDialog.isShowing()) return Screen.HELP;
        if (inputDialog != null && inputDialog.isShowing()) return Screen.INPUT;
        if (settingsDialog != null && settingsDialog.isShowing()) return Screen.SETTINGS;
        return restore;
    }

    @Override protected void onDestroy() {
        closeNearby();
        // A dialog belongs to this activity's window. Recreate it in the new
        // theme instead of retaining a reference to the previous context.
        if (usbDialog != null) usbDialog.dismiss();
        if (setupDialog != null) setupDialog.dismiss();
        if (noticesDialog != null) noticesDialog.dismiss();
        if (helpDialog != null) helpDialog.dismiss();
        if (inputDialog != null) inputDialog.dismiss();
        if (settingsDialog != null) settingsDialog.dismiss();
        super.onDestroy();
    }

    private void updateScreen(StreamService s) {
        boolean keep = resumed && keepScreenOn && s != null && s.live && !s.closing;
        if (page.getKeepScreenOn() != keep) page.setKeepScreenOn(keep);
    }

    // Sample the service's latest readings on the UI thread. The recorder can
    // supply many blocks between refreshes, so the service holds recent peaks.
    // Rebuilding the whole view on each tick would interrupt taps and scrolling.
    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            if (!resumed) return;
            updateScreen(StreamService.current);
            if (StreamService.current != null) endScan();
            if (scanner == null) {
                StreamService s = StreamService.current;
                if (s != null) closeFinder();
                // Include the control identity. Two rapid state changes can
                // leave the same button label with a different command.
                String key = (s == null ? "idle" : !s.live ? s.controls.stop : s.controls.muteAction())
                        + StreamService.message + StreamService.pairing;
                if (!key.equals(previous)) {
                    previous = key;
                    drawHome(s);
                }
                if (meter != null) meter.invalidate();
                if (activeInput != null) {
                    String name = s != null && s.live ? s.routeLabel(MainActivity.this)
                            : MicInput.label(MainActivity.this, MicInput.selected.displayName());
                    if (!name.contentEquals(activeInput.getText())) activeInput.setText(name);
                }
                if (liveGain != null) updateLevels(s);
            }
            ui.postDelayed(this, 80);
        }
    };

    private void drawHome(StreamService s) {
        header();
        Pairing pair = s != null && s.session != null ? s.session : StreamService.pairing;
        boolean muted = s != null && s.controls.muted();
        String status = getString(pair == null ? R.string.pair_title : s == null ? R.string.ready :
                !s.live ? R.string.connecting : muted ? R.string.muted : R.string.live);
        TextView heading = text(page, status, 29, muted ? warning : textColor, 32, true);
        if (Build.VERSION.SDK_INT >= 28) heading.setAccessibilityHeading(true);
        heading.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        String explain = getString(pair == null ? R.string.pair_help : s == null ? R.string.ready_help :
                !s.live ? R.string.connecting_help : muted ? R.string.muted_help : R.string.live_help);
        text(page, explain, 16, secondaryText, 9, false);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackground(shape(surface, 22));
        panel.setPadding(dp(20), dp(20), dp(20), dp(20));
        add(page, panel, -1, -2, 24);
        text(panel, pair == null ? getString(R.string.local_wifi) : getString(R.string.pc_address,
                MicSettings.leftToRight(this, pair.host.getHostAddress())), 14, accent, 0, true);
        meter = new Meter();
        add(panel, meter, -1, dp(68), 8);
        micSummary = text(panel, MicSettings.active.summary(this), 14, secondaryText, 8, false);
        activeInput = text(panel, MicInput.label(this, MicInput.selected.displayName()), 14, textColor, 4, false);
        if (StreamService.message != 0) text(page, getString(StreamService.message), 15, warning, 16, false);
        page.addView(new Space(this), 1, dp(12));
        if (s == null) {
            if (pair != null) action(getString(R.string.start_mic), true, v -> askMic());
            boolean camera = getPackageManager().hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY);
            Button scan = camera ? button(getString(pair == null ? R.string.scan : R.string.rescan),
                    pair == null, v -> askCamera()) : null;
            actionRow(scan, button(getString(R.string.find_pc), !camera && pair == null, v -> findPc()));
            if (pair == null) {
                // Keep the manual actions in place as replies arrive.
                nearbyRows = new LinearLayout(this);
                nearbyRows.setOrientation(LinearLayout.VERTICAL);
                nearbyRows.setVisibility(View.GONE);
                add(page, nearbyRows, -1, -2, 0);
                searchNearby();
            }
            action(getString(R.string.mic_settings), false, v -> showSettings());
            actionRow(button(getString(R.string.setup_help), false, v -> showSetupHelp()),
                    button(getString(R.string.usb_setup), false, v -> showUsbSetup()));
            if ((StreamService.message == R.string.allow_camera && !allowed(Manifest.permission.CAMERA))
                    || (StreamService.message != 0 && !allowed(Manifest.permission.RECORD_AUDIO))) {
                action(getString(R.string.permissions), false, v -> startActivity(new Intent(
                        android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:" + getPackageName()))));
            }
            TextView license = text(page, getString(R.string.licenses), 13, secondaryText, 14, false);
            license.setMinimumHeight(dp(48));
            license.setFocusable(true);
            license.setOnClickListener(v -> showNotices());
        } else {
            if (s.live) {
                String muteAction = s.controls.muteAction();
                action(getString(muted ? R.string.unmute : R.string.mute), true, v -> command(muteAction));
            }
            action(getString(R.string.mic_settings), false, v -> showSettings());
            action(getString(R.string.stop), !s.live, v -> command(s.controls.stop)).setTextColor(s.live ? getColor(R.color.stop_text) : onAccent);
        }
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) {
            comparingPc = false;
            searchNearby();
        } else if (!comparingPc) {
            // A system panel or another dialog can cover a resumed activity.
            closeNearby();
        }
    }

    private static boolean showing(Dialog dialog) {
        return dialog != null && dialog.isShowing();
    }

    private boolean canSearchNearby() {
        return resumed && hasWindowFocus() && !isFinishing() && !isDestroyed() && restore == null
                && nearbyRows != null && scanner == null && !pendingScan && !pendingStart
                && !showing(settingsDialog) && !showing(noticesDialog) && !showing(usbDialog) && !showing(setupDialog)
                && StreamService.current == null && StreamService.pairing == null;
    }

    private void searchNearby() {
        if (nearby != null || !canSearchNearby()) return;
        // One bounded search per visit. Never restart it on the meter refresh.
        NearbyPc search = new NearbyPc(this);
        nearby = search;
        search.start((endpoint, label) -> {
            if (nearby != search || !canSearchNearby()) return;
            if (nearbyRows.getChildCount() == 0) {
                TextView title = text(nearbyRows, getString(R.string.nearby_pcs), 15, accent, 16, true);
                if (Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
                nearbyRows.setVisibility(View.VISIBLE);
            }
            Button row = button(label, false, v -> {
                if (nearby != search || !canSearchNearby() || comparingPc) return;
                comparingPc = true; // Keep this search alive while its dialog owns focus.
                search.choose(endpoint);
            });
            row.setSingleLine(false);
            row.setTextDirection(View.TEXT_DIRECTION_LTR);
            row.setTextSize(14);
            row.setMinHeight(dp(48));
            row.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            add(nearbyRows, row, -1, -2, 8);
        });
    }

    void retryNearby(NearbyPc previousSearch) {
        if (nearby != previousSearch) return;
        closeNearby();
        // Dismissing a dialog can restore window focus before or after this call.
        searchNearby();
    }

    private void closeNearby() {
        comparingPc = false;
        if (nearby == null) return;
        NearbyPc old = nearby;
        nearby = null;
        old.close();
        if (nearbyRows != null) {
            nearbyRows.removeAllViews();
            nearbyRows.setVisibility(View.GONE);
        }
    }

    private void closeFinder() {
        if (finder != null) {
            finder.close();
            finder = null;
        }
    }

    private void findPc() {
        if (!resumed || pendingStart || scanner != null || StreamService.current != null) return;
        closeNearby();
        closeFinder();
        finder = new PcFinder(this);
        finder.start();
    }

    private void showUsbSetup() {
        closeNearby();
        usbDialog = new AlertDialog.Builder(this).setTitle(R.string.usb_setup).setMessage(R.string.usb_help)
                .setPositiveButton(R.string.open_settings, (dialog, which) -> openNetworkSettings())
                .setNegativeButton(R.string.close, null).show();
    }

    private void showSetupHelp() {
        closeNearby();
        String steps = getString(R.string.setup_steps, getString(R.string.find_pc), getString(R.string.start_mic));
        setupDialog = new AlertDialog.Builder(this).setTitle(R.string.setup_help)
                .setMessage(steps + "\n\n" + getString(R.string.discovery_help))
                .setPositiveButton(R.string.close, null).show();
    }

    private void openNetworkSettings() {
        // Android has no public intent for USB tethering alone. Leave changes
        // to the user and fall back to general settings on vendor-specific UIs.
        for (String action : new String[]{Settings.ACTION_WIRELESS_SETTINGS, Settings.ACTION_SETTINGS}) {
            try {
                startActivity(new Intent(action));
                return;
            } catch (ActivityNotFoundException | SecurityException ignored) { }
        }
        Toast.makeText(this, R.string.usb_help, Toast.LENGTH_LONG).show();
    }

    private void updateLevels(StreamService s) {
        // This readout uses digital full scale (dBFS). It measures the samples
        // after phone gain, before any processing by the Windows receiver.
        // The meter floor keeps log10 defined for digital silence.
        boolean streaming = s != null && s.live;
        pcNoise.bind(streaming && !s.closing ? s : null);
        if (wireless.isEnabled() != (s == null)) {
            wireless.setEnabled(s == null);
            wireless.setTextColor(s == null ? textColor : secondaryText);
        }
        float peak = streaming && !s.controls.muted() ? s.level : 0;
        int db = (int)Math.round(20 * Math.log10(Math.max(.001, peak)));
        liveLevel.setProgress(Math.max(0, 60 + db));
        String out = db <= -60 ? getString(R.string.quiet) : MicSettings.decibels(this, db, false);
        String reading = !streaming ? getString(R.string.meter_idle) : s.controls.muted() ? getString(R.string.muted) :
                getString(R.string.meter_live, out, MicSettings.decibels(this, s.gainDb, false));
        if (!reading.contentEquals(liveGain.getText())) liveGain.setText(reading);
        liveGain.setTextColor(db >= -2 ? warning : accent);
        String source = streaming ? s.routeLabel(this) + "  •  " + s.sourceDescription(this) : getString(R.string.saved);
        if (!source.contentEquals(sourceName.getText())) sourceName.setText(source);
    }

    private void pickInput(Button button) {
        java.util.List<MicInput> devices = MicInput.available(this);
        String[] names = new String[devices.size()];
        int checked = MicInput.selected.resolve(devices);
        for (int i = 0; i < devices.size(); i++) {
            names[i] = MicInput.label(this, InputChoice.pick(devices, i).displayName());
        }
        inputDialog = new AlertDialog.Builder(this).setTitle(R.string.choose_mic)
                .setSingleChoiceItems(names, checked, (dialog, index) -> {
                    MicInput.select(this, InputChoice.pick(devices, index));
                    button.setText(getString(R.string.input_button, names[index]));
                    dialog.dismiss();
                })
                .setNegativeButton(R.string.cancel, null)
                .setNeutralButton(R.string.missing, (dialog, which) -> showInputHelp()).show();
    }

    private void showInputHelp() {
        helpDialog = new AlertDialog.Builder(this).setTitle(R.string.external_title)
                .setMessage(R.string.external_help).setPositiveButton(R.string.ok, null).show();
    }

    private RadioGroup depthPicker(LinearLayout body) {
        TextView heading = text(body, getString(R.string.stream_depth), 15, textColor, 14, true);
        if (Build.VERSION.SDK_INT >= 28) heading.setAccessibilityHeading(true);
        RadioGroup group = new RadioGroup(this);
        // Keep the entire name readable on narrow displays and at large text sizes.
        android.content.res.Configuration config = getResources().getConfiguration();
        boolean stack = config.screenWidthDp < 395 * config.fontScale;
        group.setOrientation(stack ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        group.setBackground(shape(surface, 16));
        group.setPadding(dp(6), dp(3), dp(6), dp(3));
        for (int bits : new int[]{16, 24, 32}) {
            RadioButton radio = new RadioButton(this);
            radio.setId(View.generateViewId());
            radio.setTag(bits);
            radio.setText(bits == 32 ? "Float32" : "PCM" + bits);
            radio.setTextColor(textColor);
            radio.setTextSize(14);
            radio.setMinHeight(dp(48));
            group.addView(radio, new RadioGroup.LayoutParams(stack ? -1 : 0, -2, stack ? 0 : 1));
            if (bits == MicSettings.streamBits) group.check(radio.getId());
        }
        group.setOnCheckedChangeListener((picker, id) -> {
            if (id == View.NO_ID) return;
            MicSettings.setDepth(this, (Integer)picker.findViewById(id).getTag());
            micSummary.setText(MicSettings.active.summary(this));
        });
        add(body, group, -1, -2, 6);
        text(body, getString(R.string.stream_depth_help), 13, secondaryText, 6, false);
        return group;
    }

    private void enableDepth(RadioGroup group, boolean enabled) {
        for (int i = 0; i < group.getChildCount(); i++)
            group.getChildAt(i).setEnabled(enabled);
        group.setAlpha(enabled ? 1f : .55f);
    }

    private void showSettings() {
        closeNearby();
        ScrollView scroll = new ScrollView(this);
        LinearLayout body = new LinearLayout(this);
        body.setPadding(dp(20), dp(18), dp(20), dp(16));
        body.setOrientation(LinearLayout.VERTICAL);
        body.setBackgroundColor(background);
        scroll.addView(body);
        TextView title = text(body, getString(R.string.mic_settings), 23, textColor, 0, true);
        if (Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        liveGain = text(body, "", 14, accent, 14, true);
        liveLevel = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        liveLevel.setMax(60);
        // TalkBack can read the dB values above. A duplicate percentage is misleading.
        liveLevel.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        add(body, liveLevel, -1, dp(14), 4);
        sourceName = text(body, "", 13, secondaryText, 4, false);
        pcNoise = new PcNoiseControl(toggle(R.string.pc_noise), secondaryText, warning);
        add(body, pcNoise, -1, -2, 0);
        Button input = new Button(this);
        input.setAllCaps(false);
        input.setTextColor(accent);
        input.setBackground(outlinedButton(14));
        input.setMinHeight(dp(50));
        input.setPadding(dp(10), dp(6), dp(10), dp(6));
        input.setTextSize(15);
        input.setText(getString(R.string.input_button, MicInput.label(this, MicInput.selected.displayName())));
        input.setOnClickListener(v -> pickInput(input));
        add(body, input, -1, -2, 12);
        Switch mono = toggle(R.string.mono_input);
        mono.setChecked(MicSettings.active.mono);
        mono.setOnCheckedChangeListener((control, checked) -> {
            MicSettings old = MicSettings.active;
            new MicSettings(old.mode, old.automatic, old.db, checked).save(this);
            micSummary.setText(MicSettings.active.summary(this));
        });
        add(body, mono, -1, -2, 8);
        text(body, getString(R.string.mono_help), 13, secondaryText, 0, false);

        RadioGroup modes = new RadioGroup(this);
        modes.setOrientation(LinearLayout.VERTICAL);
        modes.setBackground(shape(surface, 16));
        modes.setPadding(dp(10), dp(4), dp(10), dp(4));
        int[] ids = new int[MicSettings.NAMES.length];
        for (int i = 0; i < ids.length; i++) {
            RadioButton radio = new RadioButton(this);
            ids[i] = View.generateViewId();
            radio.setId(ids[i]);
            radio.setText(MicSettings.NAMES[i]);
            radio.setTextColor(textColor);
            radio.setTextSize(16);
            radio.setMinHeight(dp(48));
            modes.addView(radio, new RadioGroup.LayoutParams(-1, -2));
        }
        add(body, modes, -1, -2, 16);
        modes.check(ids[MicSettings.active.mode]);
        int[] hints = {R.string.hands_help, R.string.natural_help, R.string.standard_help};
        TextView hint = text(body, getString(hints[MicSettings.active.mode]), 14, secondaryText, 10, false);
        Switch auto = toggle(R.string.auto_level);
        auto.setChecked(MicSettings.active.automatic);
        add(body, auto, -1, -2, 8);
        TextView caption = text(body, "", 15, textColor, 0, true);
        SeekBar slider = new SeekBar(this);
        slider.setMax(30);
        slider.setContentDescription(getString(R.string.gain_accessibility));
        slider.setProgress(MicSettings.active.db);
        add(body, slider, -1, dp(48), 0);
        TextView directions = text(body, "", 13, secondaryText, 0, false);
        Runnable sync = () -> {
            MicSettings selected = MicSettings.active;
            caption.setText(getString(selected.automatic ? R.string.gain_limit : R.string.manual_gain,
                    MicSettings.decibels(this, selected.db, true)));
            if (Build.VERSION.SDK_INT >= 30) slider.setStateDescription(caption.getText());
            directions.setText(selected.automatic ? getString(R.string.auto_help) : getString(R.string.manual_help,
                    MicSettings.decibels(this, -12, false), MicSettings.decibels(this, -6, false)));
            hint.setText(hints[selected.mode]);
            micSummary.setText(selected.summary(this));
        };
        sync.run();
        modes.setOnCheckedChangeListener((group, id) -> {
            for (int i = 0; i < ids.length; i++) {
                if (id == ids[i]) {
                    // Store the preset first. Updating the switch can run its
                    // listener immediately. The equality check below prevents
                    // that callback from replacing the preset's gain.
                    MicSettings selected = MicSettings.preset(i, MicSettings.active.mono);
                    selected.save(this);
                    auto.setChecked(selected.automatic);
                    slider.setProgress(selected.db);
                    sync.run();
                }
            }
        });
        auto.setOnCheckedChangeListener((v, checked) -> {
            MicSettings old = MicSettings.active;
            if (old.automatic == checked) return;
            // Switching to manual starts near the current gain, so it
            // won't jump straight to the maximum auto setting.
            StreamService s = StreamService.current;
            int manual = s != null && s.live && !s.controls.muted() ? s.gainDb : Math.min(old.db, 12);
            MicSettings selected = new MicSettings(old.mode, checked, checked ? 24 : manual, old.mono);
            selected.save(this);
            slider.setProgress(selected.db);
            sync.run();
        });
        slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar bar, int value, boolean user) {
                if (!user) return;
                MicSettings old = MicSettings.active;
                new MicSettings(old.mode, old.automatic, value, old.mono).save(MainActivity.this);
                sync.run();
            }
            public void onStartTrackingTouch(SeekBar bar) {}
            public void onStopTrackingTouch(SeekBar bar) {}
        });
        wireless = toggle(R.string.opus_mode);
        wireless.setChecked(MicSettings.wireless(this));
        add(body, wireless, -1, -2, 12);
        text(body, getString(R.string.opus_help), 13, secondaryText, 0, false);
        RadioGroup depth = depthPicker(body);
        enableDepth(depth, !wireless.isChecked());
        wireless.setOnCheckedChangeListener((control, checked) -> {
            // A session can begin between a button click and the next UI refresh.
            if (StreamService.current != null) {
                control.setChecked(MicSettings.wireless(this));
                return;
            }
            MicSettings.setWireless(this, checked);
            enableDepth(depth, !checked);
            micSummary.setText(MicSettings.active.summary(this));
        });
        updateLevels(StreamService.current);
        Switch screen = toggle(R.string.keep_screen);
        screen.setChecked(keepScreenOn);
        screen.setOnCheckedChangeListener((control, checked) -> {
            keepScreenOn = checked;
            getPreferences(MODE_PRIVATE).edit().putBoolean("keepScreenOn", checked).apply();
            updateScreen(StreamService.current);
            if (StreamService.current != null) endScan();
        });
        add(body, screen, -1, -2, 8);
        AlertDialog dialog = new AlertDialog.Builder(this).setView(scroll).create();
        settingsDialog = dialog;
        Button done = new Button(this);
        done.setText(R.string.done);
        done.setAllCaps(false);
        done.setTextSize(16);
        done.setTextColor(onAccent);
        done.setBackground(shape(accent, 16));
        done.setMinHeight(dp(50));
        add(body, done, -1, -2, 14);
        done.setOnClickListener(v -> dialog.dismiss());
        dialog.setOnDismissListener(d -> {
            if (dialog != settingsDialog) return;
            pcNoise.bind(null);
            pcNoise = null;
            wireless = null;
            liveGain = sourceName = null;
            liveLevel = null;
        });
        dialog.show();
        if (restore == Screen.INPUT) pickInput(input);
        if (restore == Screen.HELP) showInputHelp();
    }

    private void showNotices() {
        closeNearby();
        StringBuilder all = new StringBuilder();
        for (String file : new String[]{"NOTICES.txt", "ZXING-LICENSE.txt"}) {
            try (java.io.BufferedReader reader = new java.io.BufferedReader(
                    new java.io.InputStreamReader(getAssets().open(file), java.nio.charset.StandardCharsets.UTF_8))) {
                String line;
                while ((line = reader.readLine()) != null) all.append(line).append('\n');
            } catch (IOException e) {
                all.append(getString(R.string.license_missing, file)).append('\n');
            }
        }
        noticesDialog = new AlertDialog.Builder(this).setTitle(R.string.licenses).setMessage(all.toString())
                .setPositiveButton(R.string.close, null).show();
    }

    private void command(String action) {
        startService(new Intent(this, StreamService.class).setAction(action));
    }
    private boolean allowed(String permission) {
        return checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
    }
    private void askMic() {
        boolean notify = Build.VERSION.SDK_INT >= 33 && !allowed(Manifest.permission.POST_NOTIFICATIONS)
                && !getPreferences(MODE_PRIVATE).getBoolean("askedNotify", false);
        if (notify || !allowed(Manifest.permission.RECORD_AUDIO)) {
            String[] permissions = notify ?
                    new String[]{Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS} :
                    new String[]{Manifest.permission.RECORD_AUDIO};
            if (notify) getPreferences(MODE_PRIVATE).edit().putBoolean("askedNotify", true).apply();
            requestPermissions(permissions, MIC);
        } else startMic();
    }
    private void startMic() {
        // Modern Android requires the activity to be visible when starting a mic service.
        pendingStart = !resumed;
        if (pendingStart) return;
        closeFinder();
        try {
            startForegroundService(new Intent(this, StreamService.class).setAction(ShortcutPolicy.appStart()));
        } catch (RuntimeException e) {
            StreamService.message = R.string.allow_mic_settings;
        }
    }
    private void askCamera() {
        closeNearby();
        if (allowed(Manifest.permission.CAMERA)) beginScan();
        else requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA);
    }
    @Override public void onRequestPermissionsResult(int code, String[] p, int[] results) {
        // A user can approve recording and decline notifications in one prompt.
        // In that case the activity still provides the mute and stop controls.
        super.onRequestPermissionsResult(code, p, results);
        if (code == CAMERA && allowed(Manifest.permission.CAMERA)) {
            beginScan();
        } else if (code == MIC && allowed(Manifest.permission.RECORD_AUDIO)) {
            startMic();
        } else {
            StreamService.message = code == CAMERA ? R.string.allow_camera : R.string.allow_mic;
        }
    }

    private void beginScan() {
        if (StreamService.current != null) {
            pendingScan = false;
            endScan();
            return;
        }
        pendingScan = !resumed;
        if (pendingScan) return;
        closeFinder();
        header();
        text(page, getString(R.string.scan), 26, textColor, 18, true);
        hint = text(page, getString(R.string.scan_frame), 15, secondaryText, 8, false);
        int size = Math.max(dp(180), Math.min(dp(360), getResources().getDisplayMetrics().widthPixels - dp(48)));
        scanner = new Scanner(this);
        add(page, scanner, size, size, 22);
        action(getString(R.string.cancel), false, v -> endScan());
    }
    private void endScan() {
        if (scanner != null) {
            scanner.close();
            scanner = null;
            previous = "";
        }
    }
    void scannerError(Scanner source) {
        if (scanner != source) return;
        StreamService.message = R.string.camera_unavailable;
        endScan();
    }
    boolean onCode(String code) {
        if (!resumed || scanner == null || StreamService.current != null) {
            endScan();
            return false;
        }
        try {
            StreamService.setPairing(this, new Pairing(code));
            StreamService.message = 0;
            endScan();
            return true;
        } catch (IOException e) {
            hint.setText(R.string.wrong_qr);
            return false;
        }
    }

    /** Muted and disconnected states have a deliberately flat row of bars. */
    private final class Meter extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final float[] history = new float[37];
        Meter() { super(MainActivity.this); }
        @Override protected void onDraw(Canvas canvas) {
            StreamService s = StreamService.current;
            boolean live = s != null && s.live && !s.controls.muted();
            if (live) {
                System.arraycopy(history, 1, history, 0, history.length - 1);
                history[history.length - 1] = (float)Math.sqrt(Math.min(1, s.level));
            }
            float step = getWidth() / (float)history.length;
            float mid = getHeight() * .5f;
            paint.setStrokeWidth(step * .55f);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setColor(live ? accent : idleMeter);
            for (int i = 0; i < history.length; i++) {
                float x = (i + .5f) * step;
                float bar = live ? Math.max(dp(1), history[i] * mid * .9f) : dp(1);
                canvas.drawLine(x, mid - bar, x, mid + bar, paint);
            }
        }
    }
}

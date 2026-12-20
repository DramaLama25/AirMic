package local.airmic.phone;

import android.app.AlertDialog;
import android.os.Build;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

/** A passive tile is bound only when the Quick Settings panel needs it. */
public final class MicTile extends TileService {
    private static MicTile listening;
    // showDialog collapses the panel, so the dialog may outlive listening.
    private static MicTile showing;
    private AlertDialog dialog;
    private String dialogAction;

    @Override public void onStartListening() {
        super.onStartListening();
        listening = this;
        refresh();
    }

    @Override public void onStopListening() {
        if (listening == this) listening = null;
        super.onStopListening();
    }

    @Override public void onDestroy() {
        if (listening == this) listening = null;
        dismissControls();
        super.onDestroy();
    }

    static void refresh() {
        StreamService current = StreamService.current;
        if (showing != null && (current == null || current.closing ||
                !showing.dialogAction.equals(ShortcutPolicy.dialogAction(current.controls, current.live))))
            showing.dismissControls();
        if (listening == null) return;
        try {
            Tile tile = listening.getQsTile();
            if (tile == null) return;
            int label = current == null ? R.string.start_mic : !current.live ? R.string.connecting :
                    current.controls.muted() ? R.string.muted : R.string.live;
            String state = listening.getString(label);
            tile.setState(current == null ? Tile.STATE_INACTIVE : Tile.STATE_ACTIVE);
            tile.setLabel(Build.VERSION.SDK_INT >= 29 ? "AirMic Studio" : "AirMic · " + state);
            if (Build.VERSION.SDK_INT >= 29) tile.setSubtitle(state);
            tile.setContentDescription("AirMic Studio · " + state);
            tile.updateTile();
        } catch (RuntimeException unavailable) { } // The panel may have closed.
    }

    @Override public void onClick() {
        super.onClick();
        StreamService selected = StreamService.current;
        String start = ShortcutPolicy.shortcutStart();
        Runnable click = () -> {
            if (selected != StreamService.current || !ShortcutActivity.unlocked(this)
                    || (selected == null && !start.equals(ShortcutPolicy.shortcutStart()))) {
                refresh();
                return;
            }
            if (selected == null) start();
            else showControls(selected);
        };
        if (isLocked()) unlockAndRun(click);
        else click.run();
    }

    @SuppressWarnings("deprecation")
    private void start() {
        if (Build.VERSION.SDK_INT >= 34) startActivityAndCollapse(ShortcutActivity.button(this));
        else startActivityAndCollapse(ShortcutActivity.intent(this));
    }

    private void dismissControls() {
        if (showing == this) showing = null;
        AlertDialog old = dialog;
        dialog = null;
        if (old != null) old.dismiss();
    }

    private void showControls(StreamService selected) {
        if (showing != null) showing.dismissControls();
        boolean live = selected.live;
        boolean muted = selected.controls.muted();
        String command = ShortcutPolicy.dialogAction(selected.controls, live);
        AlertDialog.Builder builder = new AlertDialog.Builder(this, R.style.AirMicDialog)
                .setTitle("AirMic Studio")
                .setMessage(!live ? R.string.connecting : muted ? R.string.muted : R.string.live)
                .setNegativeButton(R.string.stop, (d, which) -> selected.control(selected.controls.stop))
                .setNeutralButton(R.string.cancel, null);
        if (live) builder.setPositiveButton(muted ? R.string.unmute : R.string.mute,
                (d, which) -> selected.control(command));
        dialog = builder.create();
        dialog.setOnDismissListener(d -> {
            if (dialog == d) {
                dialog = null;
                if (showing == this) showing = null;
            }
        });
        dialogAction = command;
        showing = this;
        try {
            showDialog(dialog);
        } catch (android.view.WindowManager.BadTokenException unavailable) {
            // The Quick Settings window disappeared during unlock.
            dismissControls();
        }
    }
}

package local.airmic.phone;

import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.widget.FrameLayout;
import android.widget.Switch;
import android.widget.TextView;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;

/** Show the PC's confirmed state. Hiding the switch while waiting also prevents
 * a second tap from sending the opposite command before a reply arrives. */
final class PcNoiseControl extends FrameLayout {
    // Preserve ordering when the dialog is closed and reopened during an edit.
    private static final Executor requests = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Switch control;
    private final TextView message;
    private final int secondary, warning;
    private StreamService session;
    private volatile Object pending;

    PcNoiseControl(Switch control, int secondary, int warning) {
        super(control.getContext());
        this.control = control;
        this.secondary = secondary;
        this.warning = warning;
        control.setVisibility(GONE);
        addView(control, -1, -2);
        message = new TextView(getContext());
        message.setTextSize(14);
        message.setGravity(Gravity.CENTER);
        message.setMinHeight(control.getMinHeight());
        addView(message, -1, -2);
        setVisibility(GONE);
    }

    // A visible switch follows desktop edits without polling at meter speed.
    private final Runnable sync = () -> {
        if (session != null && pending == null && isShown()) request(null);
    };

    void bind(StreamService current) {
        if (session == current) return;
        ui.removeCallbacks(sync);
        session = current;
        pending = null;
        setVisibility(current == null ? GONE : VISIBLE);
        if (current != null) request(null);
    }

    @Override protected void onDetachedFromWindow() {
        bind(null);
        super.onDetachedFromWindow();
    }

    private void request(Boolean desired) {
        StreamService owner = session;
        Pairing pair = owner == null ? null : owner.session;
        if (owner == null || owner != StreamService.current || owner.closing || pair == null) {
            bind(null);
            return;
        }
        control.setOnCheckedChangeListener(null);
        ui.removeCallbacks(sync);
        control.setEnabled(false);
        if (desired != null || control.getVisibility() != VISIBLE || !isShown()) {
            control.setVisibility(GONE);
            message.setTextColor(secondary);
            message.setText(R.string.checking_noise);
            message.setVisibility(VISIBLE);
        }
        Object ticket = new Object();
        pending = ticket;
        requests.execute(() -> {
            if (pending != ticket || owner.closing) return;
            Boolean answer;
            try {
                answer = pair.noise(desired);
            } catch (IOException | GeneralSecurityException | RuntimeException e) {
                answer = null;
            }
            final Boolean confirmed = answer;
            ui.post(() -> {
                if (ticket != pending || owner != StreamService.current || owner.closing
                        || pair != owner.session) return;
                pending = null;
                if (confirmed == null) {
                    control.setVisibility(GONE);
                    message.setVisibility(VISIBLE);
                    message.setTextColor(warning);
                    message.setText(R.string.noise_unavailable);
                    return;
                }
                control.setChecked(confirmed);
                control.setEnabled(true);
                control.setOnCheckedChangeListener((button, checked) -> request(checked));
                message.setVisibility(GONE);
                control.setVisibility(VISIBLE);
                ui.postDelayed(sync, 3000);
            });
        });
    }
}

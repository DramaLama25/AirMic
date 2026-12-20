package local.airmic.phone;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.view.View;
import android.widget.RemoteViews;

/** Widget refreshes never start a service. Only a user tap can open the start activity. */
public final class MicWidget extends AppWidgetProvider {
    private static PendingIntent action(Context context, String command) {
        Intent target = new Intent(context, MicWidget.class).setAction(command);
        return PendingIntent.getBroadcast(context, 0, target, PendingIntent.FLAG_IMMUTABLE);
    }

    @Override public void onReceive(Context context, Intent intent) {
        String command = intent.getAction();
        if (command != null && command.startsWith("local.airmic.phone.")) {
            StreamService current = StreamService.current;
            // Stale taps can only refresh the widget, never start another call.
            if (current == null || !current.control(command)) refresh(context);
            return;
        }
        super.onReceive(context, intent);
    }

    @Override public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        refresh(context);
    }

    static void refresh(Context context) {
        // An unavailable launcher must never terminate a working microphone.
        try {
            AppWidgetManager manager = AppWidgetManager.getInstance(context);
            ComponentName provider = new ComponentName(context, MicWidget.class);
            if (manager != null && manager.getAppWidgetIds(provider).length != 0)
                manager.updateAppWidget(provider, views(context));
        } catch (RuntimeException unavailable) { }
    }

    private static RemoteViews views(Context context) {
        RemoteViews view = new RemoteViews(context.getPackageName(), R.layout.mic_widget);
        Intent open = new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        view.setOnClickPendingIntent(R.id.widget_header,
                PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_IMMUTABLE));
        StreamService current = StreamService.current;
        if (current == null || current.closing) {
            // Launchers may reapply a RemoteViews to the previous live layout.
            view.setViewVisibility(R.id.widget_status, View.GONE);
            view.setViewVisibility(R.id.widget_stop, View.GONE);
            view.setViewVisibility(R.id.widget_primary, View.VISIBLE);
            view.setTextViewText(R.id.widget_primary, context.getString(R.string.start_mic));
            view.setOnClickPendingIntent(R.id.widget_primary, ShortcutActivity.button(context));
            return view;
        }
        boolean live = current.live;
        boolean muted = current.controls.muted();
        view.setViewVisibility(R.id.widget_status, View.VISIBLE);
        view.setTextViewText(R.id.widget_status, context.getString(!live ? R.string.connecting :
                muted ? R.string.muted : R.string.live));
        view.setViewVisibility(R.id.widget_stop, View.VISIBLE);
        view.setOnClickPendingIntent(R.id.widget_stop, action(context, current.controls.stop));
        view.setViewVisibility(R.id.widget_primary, live ? View.VISIBLE : View.GONE);
        if (live) {
            view.setTextViewText(R.id.widget_primary, context.getString(muted ? R.string.unmute : R.string.mute));
            view.setOnClickPendingIntent(R.id.widget_primary, action(context, current.controls.muteAction()));
        }
        return view;
    }
}

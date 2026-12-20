package local.airmic.phone;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.*;
import android.media.*;
import android.os.*;
import java.io.*;
import java.net.*;
import java.security.GeneralSecurityException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.locks.ReentrantLock;
import javax.net.ssl.*;

/**
 * The foreground service owns the microphone. Android can therefore lock the
 * screen or recreate the activity without interrupting an active session.
 */
public final class StreamService extends Service {
    final SessionControls controls = new SessionControls();
    // Bluetooth routing belongs to the entire app. An old capture thread
    // must finish undoing its route before a new session requests one.
    private static final ReentrantLock captureLock = new ReentrantLock();
    private final Object recorderLock = new Object();
    private AudioRecord activeRecorder;
    static final String CHANNEL = "mic";

    // The launcher and service share one process. Keep the scanned secret in memory
    // only, so neither the QR nor the token is written to preferences or logs.
    static Pairing pairing;
    Pairing session;
    static StreamService current;

    static void setPairing(Context context, Pairing next) {
        pairing = next;
        ShortcutPolicy.invalidateStarts();
        MicWidget.refresh(context);
    }
    // Store IDs, not translated messages. The activity may be recreated in a
    // different language while an error or an active route is still visible.
    static int message;
    volatile boolean live, closing;
    volatile float level;
    volatile int gainDb;
    private volatile int sourceLabel;
    private volatile StudioPcm.Format captureFormat;
    private volatile int channels;
    private volatile boolean wireless;
    private volatile boolean sourceFallback, sourceWide, routing;
    volatile String routed = "";
    private volatile long lastWrite, setupDeadline;
    private final Socket socket = new Socket();
    private volatile Socket linkSocket;
    private final Handler main = new Handler(Looper.getMainLooper());
    private PowerManager.WakeLock wake;
    private long liveSince = -1;

    private PendingIntent command(String action) {
        Intent i = new Intent(this, StreamService.class).setAction(action);
        return PendingIntent.getService(this, 0, i, PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification notification() {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.wave).setColor(getColor(R.color.accent))
                .setOngoing(true).setOnlyAlertOnce(true).setContentIntent(open)
                .setContentTitle(getString(!live ? R.string.notification_connecting :
                        controls.muted() ? R.string.notification_muted : R.string.live))
                .setContentText("AirMic Studio  •  " + MicSettings.leftToRight(this, (session == null ? pairing : session).host.getHostAddress()));
        if (Build.VERSION.SDK_INT >= 31)
            b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        if (live) {
            // System UI advances the timer without waking the app each second.
            // Rebuilding for mute or a language change preserves elapsed time.
            long now = SystemClock.elapsedRealtime();
            if (liveSince < 0) liveSince = now;
            b.setWhen(System.currentTimeMillis() - (now - liveSince))
                    .setShowWhen(true).setUsesChronometer(true);
            Notification.Action.Builder mute = new Notification.Action.Builder(null,
                    getString(controls.muted() ? R.string.unmute : R.string.mute), command(controls.muteAction()));
            if (Build.VERSION.SDK_INT >= 31) mute.setAuthenticationRequired(controls.muted());
            b.addAction(mute.build());
            if (Build.VERSION.SDK_INT >= 36) {
                // Public Notification.EXTRA_REQUEST_PROMOTED_ONGOING key, added
                // after our compile SDK. Android decides whether to promote it.
                Bundle extras = new Bundle();
                extras.putBoolean("android.requestPromotedOngoing", true);
                b.addExtras(extras);
            }
        }
        return b.addAction(new Notification.Action.Builder(null, getString(R.string.stop), command(controls.stop)).build()).build();
    }

    private void updateChannel() {
        NotificationChannel channel = new NotificationChannel(CHANNEL,
                getString(R.string.notification_channel), NotificationManager.IMPORTANCE_LOW);
        getSystemService(NotificationManager.class).createNotificationChannel(channel);
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration config) {
        super.onConfigurationChanged(config);
        if (current == this && !closing) {
            updateChannel();
            updateNotification();
        }
    }

    // Both UI and transport can read this without blocking the audio thread.
    int channelStatus() {
        return closing || routing ? StudioPcm.CHECKING : channels;
    }

    String routeLabel(Context c) {
        String label = MicInput.label(c, routed);
        if (routing) return c.getString(R.string.connecting_input, label);
        StudioPcm.Format format = captureFormat;
        if (format == null) return label;
        // AudioRecord may convert the device format. Report only what the app
        // receives, without claiming native precision or independent mics.
        String details = format.rate / 1000 + " kHz · " + (format.floating ? "Float32" : "PCM16");
        if (wireless) details += " · " + c.getString(R.string.opus_active);
        int status = channelStatus();
        int description = format.channels == 1 ? R.string.app_mono :
                status == StudioPcm.MONO ? R.string.duplicate_mono :
                status == StudioPcm.STEREO ? R.string.app_stereo : R.string.stereo_checking;
        return label + "\n" + c.getString(description, MicSettings.leftToRight(c, details));
    }

    String sourceDescription(Context c) {
        int id = sourceLabel;
        if (id == 0) return c.getString(R.string.checking_input);
        String label = c.getString(id);
        if (sourceFallback) label = c.getString(R.string.fallback_input, label);
        return sourceWide ? label + "  •  " + c.getString(R.string.wide) : label;
    }

    private void updateNotification() {
        if (closing || current != this) return;
        getSystemService(NotificationManager.class).notify(1, notification());
        refreshShortcuts();
    }

    private void refreshShortcuts() {
        MicTile.refresh();
        MicWidget.refresh(this);
    }

    // Called on the main thread by all four control surfaces. A delayed
    // widget, tile or notification action must not change another session.
    boolean control(String action) {
        if (current != this || closing) return false;
        if (controls.stop.equals(action)) {
            finishSession(0);
            return true;
        }
        if (!live || !ShortcutPolicy.changeMute(controls, action, ShortcutActivity.unlocked(this))) return false;
        updateNotification();
        return true;
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        String action = intent == null ? null : intent.getAction();
        if (current == this && !closing) {
            control(action);
        } else if (current == null && !closing && pairing != null &&
                (ShortcutPolicy.appStart().equals(action) || ShortcutActivity.accepts(action))) {
            ShortcutPolicy.invalidateStarts();
            MicSettings.load(this);
            MicInput.load(this);
            current = this;
            message = 0;
            try {
                updateChannel();
                if (Build.VERSION.SDK_INT >= 30) {
                    startForeground(1, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
                } else startForeground(1, notification());

                // Keep the CPU available while the screen is off. Release it on every exit.
                wake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "AirMic:mic");
                wake.acquire();
                Pairing target = session = pairing.newSession();
                new Thread(() -> stream(target), "AirMic audio").start();
                main.postDelayed(checkConnection, 2000);
                refreshShortcuts();
            } catch (RuntimeException e) {
                finishSession(R.string.start_error);
            }
        } else if (current == null) {
            // A delayed notification can create a service after Stop. Do not
            // capture, clear a previous error or discard a newer Start intent.
            stopSelfResult(id);
        }
        ShortcutActivity.complete(action);
        // An OS restart must never begin capturing audio without a new user action.
        return START_NOT_STICKY;
    }

    // A disconnected Wi-Fi network can leave a TCP write blocked for minutes.
    // Socket read timeouts cover the handshake and reply only. Check writes
    // from the main thread because a blocked writer cannot time itself out.
    // A successful write means the OS accepted the data, not that it played.
    private final Runnable checkConnection = new Runnable() {
        @Override public void run() {
            if (closing) return;
            long now = SystemClock.elapsedRealtime();
            long deadline = setupDeadline;
            // A vendor can block inside recorder setup. Keep a second bound
            // on the UI thread, including while the silence sender is active.
            if (deadline != 0 && now >= deadline) {
                finishSession(R.string.input_error);
            } else if (deadline == 0 && live && now - lastWrite > 7000) {
                finishSession(R.string.stalled);
            } else main.postDelayed(this, 2000);
        }
    };

    private void monitorLink(Pairing target) {
        android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_DEFAULT);
        while (!closing) {
            try (Socket link = new Socket()) {
                linkSocket = link;
                if (!closing) target.reportLink(link, this::channelStatus);
                return;
            } catch (IOException transientFailure) {
                // A missing RTT reading must never end a working audio call.
                if (!closing) SystemClock.sleep(2000);
            } catch (GeneralSecurityException | RuntimeException unavailable) {
                return;
            } finally {
                linkSocket = null;
            }
        }
    }

    private void stream(Pairing target) {
        int error = R.string.lost;
        wireless = MicSettings.wireless(this);
        try (SSLSocket tls = wireless ? target.connect(socket, true) : target.connectPcm(socket)) {
            if (wireless) {
                try (OpusOutput opus = new OpusOutput(target, tls, rev -> !closing && controls.canSend(rev))) {
                    if (!closing) capture(opus);
                }
            } else if (!closing) {
                PcmOutput pcm = new PcmOutput(tls.getOutputStream(), this::channelStatus,
                        () -> MicSettings.streamBits, rev -> !closing && controls.canSend(rev));
                pcm.watchResume(tls);
                capture(pcm);
            }
        } catch (Pairing.Rejected e) {
            error = e.busy ? R.string.busy : wireless ? R.string.opus_unavailable : R.string.rejected;
        } catch (SSLHandshakeException | GeneralSecurityException e) {
            error = R.string.verify_error;
        } catch (IOException e) {
            if (wireless) error = R.string.opus_unavailable;
            else if (!live) error = R.string.unreachable;
        } catch (MicInput.Unavailable e) {
            error = R.string.input_error;
        } catch (RuntimeException e) {
            error = R.string.mic_error;
        } finally {
            int result = error;
            main.post(() -> finishSession(result));
        }
    }

    // Wide pickup is a hardware request. Only use it with the phone mic.
    private boolean requestRoomPickup(AudioRecord mic) {
        if (Build.VERSION.SDK_INT >= 29) {
            try {
                return mic.setPreferredMicrophoneFieldDimension(-1f);
            } catch (RuntimeException ignored) { }
        }
        return false;
    }

    private AudioRecord openMic(int mode, MicInput input, StudioPcm.Format format) {
        int basic = MediaRecorder.AudioSource.MIC;
        int speech = MediaRecorder.AudioSource.VOICE_RECOGNITION;
        int raw = MediaRecorder.AudioSource.UNPROCESSED;
        int[] sources = {basic};
        // Bluetooth routing takes precedence over the preset's source hint.
        // Vendors may still process audio even if they accept a source request.
        if (input.bluetooth) {
            sources = new int[]{MediaRecorder.AudioSource.VOICE_COMMUNICATION, basic};
        } else if (mode != MicSettings.STANDARD) {
            AudioManager audio = getSystemService(AudioManager.class);
            boolean supportsRaw = Boolean.parseBoolean(
                    audio.getProperty(AudioManager.PROPERTY_SUPPORT_AUDIO_SOURCE_UNPROCESSED));
            sources = mode == MicSettings.NATURAL && supportsRaw
                    ? new int[]{raw, speech, basic} : new int[]{speech, basic};
        }
        int mask = format.channels == 2 ? AudioFormat.CHANNEL_IN_STEREO : AudioFormat.CHANNEL_IN_MONO;
        int encoding = format.floating ? AudioFormat.ENCODING_PCM_FLOAT : AudioFormat.ENCODING_PCM_16BIT;
        int minimum = AudioRecord.getMinBufferSize(format.rate, mask, encoding);
        if (minimum <= 0) return null;
        // Android sizes the recorder in bytes. Reserve four 10 ms blocks.
        int size = Math.max(minimum, format.samples * (format.floating ? 4 : 2) * 4);
        for (int source : sources) {
            if (closing) throw new IllegalStateException();
            AudioRecord recorder = null;
            try {
                recorder = new AudioRecord(source, format.rate, mask, encoding, size);
                if (recorder.getState() != AudioRecord.STATE_INITIALIZED
                        || recorder.getSampleRate() != format.rate || recorder.getChannelCount() != format.channels
                        || recorder.getAudioFormat() != encoding) throw new IllegalStateException();
                input.prefer(recorder);
                boolean wide = mode == MicSettings.HANDS_FREE && MicInput.PHONE.equals(input.name)
                        && requestRoomPickup(recorder);
                if (closing) throw new IllegalStateException();
                recorder.startRecording();
                if (recorder.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING)
                    throw new IllegalStateException();
                sourceLabel = input.bluetooth ? R.string.headset_input : source == raw ? R.string.unprocessed
                        : source == speech ? R.string.speech_input : R.string.standard_input;
                sourceFallback = !input.bluetooth && mode == MicSettings.NATURAL && source != raw;
                sourceWide = wide;
                captureFormat = format;
                return recorder;
            } catch (RuntimeException e) {
                if (recorder != null) recorder.release();
                if (e instanceof SecurityException || closing) throw e;
            }
        }
        return null;
    }

    private void capture(OutputStream output) throws IOException {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
            throw new SecurityException();
        android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_AUDIO);
        try {
            if (!captureLock.tryLock(2, TimeUnit.SECONDS)) throw new IllegalStateException();
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(interrupted);
        }
        try {
            while (!closing) {
                InputChoice choice = MicInput.selected;
                MicInput input = MicInput.find(this, choice);
                try {
                    // A preset change reopens only the recorder. Changing the
                    // device also unwinds Bluetooth. Both keep TLS and mute.
                    boolean begun = false;
                    while (!closing && choice == MicInput.selected) {
                        MicSettings preset = MicSettings.active;
                        StudioPcm.Probe probe = new StudioPcm.Probe(input.bluetooth, input.rate(), preset.mono,
                                SystemClock.elapsedRealtime());
                        setupDeadline = probe.deadline;
                        routing = true;
                        channels = StudioPcm.CHECKING;
                        routed = choice.displayName();
                        sourceLabel = gainDb = 0;
                        level = 0;
                        captureFormat = null;
                        // A fast reopen may finish before the setup timer ever
                        // fires. Always break history on resume or route change.
                        if (live) output.write(new byte[StudioPcm.PACKET_BYTES]);
                        try (StudioPcm.StartupSilence silence = new StudioPcm.StartupSilence(output,
                                () -> main.post(() -> finishSession(R.string.lost)))) {
                            if (!begun) {
                                input.begin(this);
                                begun = true;
                            }
                            readPreset(input, choice, output, probe, silence, preset);
                        } finally {
                            setupDeadline = 0;
                        }
                    }
                } finally {
                    input.end();
                }
            }
        } finally {
            captureLock.unlock();
        }
    }

    private void readPreset(MicInput input, InputChoice choice, OutputStream output,
                            StudioPcm.Probe probe, StudioPcm.StartupSilence silence,
                            MicSettings preset) throws IOException {
        while (!closing && choice == MicInput.selected && preset.sameCapture(MicSettings.active)) {
            StudioPcm.Format format = probe.next(SystemClock.elapsedRealtime());
            if (format == null) throw new MicInput.Unavailable();
            if (output instanceof PcmOutput) ((PcmOutput)output).beforeOpen();
            else ((OpusOutput)output).beforeOpen();
            int opened = controls.revision();
            AudioRecord mic = openMic(preset.mode, input, format);
            if (mic == null) continue;
            try {
                synchronized (recorderLock) {
                    if (closing) return;
                    activeRecorder = mic;
                }
                if (readFormat(input, choice, output, probe, silence, mic, format, preset, opened)) return;
            } finally {
                synchronized (recorderLock) {
                    activeRecorder = null;
                }
                mic.release();
            }
        }
    }

    // False means this format failed before the selected route was confirmed.
    private boolean readFormat(MicInput input, InputChoice choice, OutputStream output,
                               StudioPcm.Probe probe, StudioPcm.StartupSilence silence,
                               AudioRecord mic, StudioPcm.Format format, MicSettings preset,
                               int revision) throws IOException {
        StudioPcm audio = new StudioPcm(format);
        while (!closing && choice == MicInput.selected) {
            MicSettings settings = MicSettings.active;
            if (!preset.sameCapture(settings)) return true;
            // Bind the entire recorder to the revision at open. During mute
            // keep sending silence. On unmute discard the recorder's backlog.
            if (controls.needsFreshRecorder(revision) ||
                    (output instanceof PcmOutput ? ((PcmOutput)output).needsFreshRecorder()
                            : ((OpusOutput)output).needsFreshRecorder())) return true;
            // Nonblocking first reads let us try another format if the recorder
            // starts but returns no data or Android never selects the input.
            int readMode = probe.confirmed() ? AudioRecord.READ_BLOCKING : AudioRecord.READ_NON_BLOCKING;
            int count;
            AudioDeviceInfo actual;
            boolean ready;
            try {
                count = format.floating ? mic.read(audio.samples, audio.offset(), audio.remaining(), readMode)
                        : mic.read(audio.pcm16, audio.offset(), audio.remaining(), readMode);
                if (count > audio.remaining() || count % format.channels != 0) count = -1;
                actual = count > 0 ? mic.getRoutedDevice() : null;
                ready = count > 0 && input.matches(actual);
            } catch (IllegalStateException | IllegalArgumentException e) {
                if (probe.confirmed()) throw e;
                return false;
            }
            if (closing || choice != MicInput.selected || !preset.sameCapture(MicSettings.active)) return true;
            switch (probe.observe(SystemClock.elapsedRealtime(), count, ready)) {
                case WAIT:
                    // Discard all unconfirmed samples and avoid a busy loop.
                    SystemClock.sleep(4);
                    continue;
                case RETRY:
                    return false;
                case STOP:
                    throw new MicInput.Unavailable();
                case ACCEPT:
                    break;
            }
            if (MicInput.SYSTEM.equals(input.name) || MicInput.LEGACY.equals(input.name))
                routed = MicInput.describe(actual);
            boolean changed = audio.setRoute(actual == null ? InputChoice.NO_ID : actual.getId());
            channels = audio.channelStatus();
            if (changed && !routing) {
                // Android can move the system default without reopening.
                audio.silence();
                output.write(audio.packet);
            }
            if (!audio.append(count, ready)) continue;
            if (routing) {
                silence.close();
                if (output instanceof OpusOutput) ((OpusOutput)output).resetHistory();
                lastWrite = SystemClock.elapsedRealtime();
                setupDeadline = 0;
                routing = false;
                if (!live) {
                    live = true;
                    new Thread(() -> monitorLink(session), "AirMic link").start();
                    main.post(this::updateNotification);
                }
            }
            audio.encode(controls.canSend(revision), settings.automatic, settings.db);
            if (closing || choice != MicInput.selected || !preset.sameCapture(MicSettings.active)) return true;
            // Recheck immediately before writing. Bytes already queued
            // on the socket cannot be withdrawn.
            boolean allowed = controls.canSend(revision);
            if (!allowed) audio.silence();
            if (output instanceof PcmOutput) {
                allowed = ((PcmOutput)output).writeCaptured(audio.packet, revision, audio.proposedStatus());
            } else {
                allowed = ((OpusOutput)output).writeCaptured(audio.packet, revision);
            }
            if (allowed) audio.confirmPacket();
            else audio.silence();
            channels = audio.channelStatus();
            level = allowed ? Math.max(audio.gain.peak, level * .9f) : 0;
            gainDb = audio.gain.gainDb;
            lastWrite = SystemClock.elapsedRealtime();
        }
        return true;
    }

    private void closeResources() {
        closing = true;
        main.removeCallbacksAndMessages(null);
        new Thread(() -> {
            try { socket.close(); } catch (IOException ignored) { }
            Socket link = linkSocket;
            if (link != null) try { link.close(); } catch (IOException ignored) { }
            // Closing the socket cannot unblock AudioRecord.read. Stop on a
            // worker, and serialize against release in the recorder's finally.
            synchronized (recorderLock) {
                if (activeRecorder != null) {
                    try { activeRecorder.stop(); } catch (IllegalStateException ignored) { }
                }
            }
        }, "AirMic stop").start();
        if (wake != null && wake.isHeld()) wake.release();
        if (current == this) {
            current = null;
            refreshShortcuts();
        }
    }

    private void finishSession(int error) {
        if (closing) return;
        message = error;
        closeResources();
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    @Override public void onTaskRemoved(Intent rootIntent) {
        // stopWithTask also kills a freshly started mic when the transient
        // tile/widget activity finishes. Ignore only that activity's task.
        ComponentName root = rootIntent == null ? null : rootIntent.getComponent();
        if (ShortcutPolicy.stopOnTaskRemoval(root == null ? null : root.getClassName(),
                ShortcutActivity.class.getName())) finishSession(0);
        super.onTaskRemoved(rootIntent);
    }

    @Override public void onDestroy() {
        if (!closing) closeResources();
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent intent) { return null; }
}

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
import java.util.Arrays;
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
    private static final String CHANNEL = "mic";
    private static final int RATE = 48000;
    private static final int SAMPLES = RATE / 100; // 10 ms per packet

    // The launcher and service share one process. Keep the scanned secret in memory
    // only, so neither the QR nor the token is written to preferences or logs.
    static Pairing pairing;
    static StreamService current;
    // Store IDs, not translated messages. The activity may be recreated in a
    // different language while an error or an active route is still visible.
    static int message;
    volatile boolean live, closing;
    volatile int level, gainDb;
    private volatile int sourceLabel;
    private volatile boolean sourceFallback, sourceWide, routing;
    volatile String routed = "";
    private volatile long lastWrite;
    private final Socket socket = new Socket();
    private final Handler main = new Handler(Looper.getMainLooper());
    private PowerManager.WakeLock wake;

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
                .setContentText("AirMic  •  " + MicSettings.leftToRight(this, pairing.host.getHostAddress()));
        if (live) b.addAction(new Notification.Action.Builder(null,
                getString(controls.muted() ? R.string.unmute : R.string.mute), command(controls.muteAction())).build());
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

    String routeLabel(Context c) {
        String label = MicInput.label(c, routed);
        return routing ? c.getString(R.string.connecting_input, label) : label;
    }

    String sourceDescription(Context c) {
        int id = sourceLabel;
        if (id == 0) return c.getString(R.string.checking_input);
        String label = c.getString(id);
        if (sourceFallback) label = c.getString(R.string.fallback_input, label);
        return sourceWide ? label + "  •  " + c.getString(R.string.wide) : label;
    }

    private void updateNotification() {
        if (!closing) getSystemService(NotificationManager.class).notify(1, notification());
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        String action = intent == null ? null : intent.getAction();
        if (current == this && !closing) {
            if (controls.stop.equals(action)) finishSession(0);
            else if (live && controls.applyMute(action)) updateNotification();
        } else if (current == null && !closing && pairing != null && SessionControls.START.equals(action)) {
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
                Pairing target = pairing;
                new Thread(() -> stream(target), "AirMic audio").start();
                main.postDelayed(checkConnection, 2000);
            } catch (RuntimeException e) {
                finishSession(R.string.start_error);
            }
        } else if (current == null) {
            // A delayed notification can create a service after Stop. Do not
            // capture, clear a previous error or discard a newer Start intent.
            stopSelfResult(id);
        }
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
            if (live && SystemClock.elapsedRealtime() - lastWrite > 7000) {
                finishSession(R.string.stalled);
            } else main.postDelayed(this, 2000);
        }
    };

    private void stream(Pairing target) {
        int error = R.string.lost;
        try (SSLSocket tls = target.connect(socket)) {
            if (!closing) capture(tls.getOutputStream());
        } catch (Pairing.Rejected e) {
            error = e.busy ? R.string.busy : R.string.rejected;
        } catch (SSLHandshakeException | GeneralSecurityException e) {
            error = R.string.verify_error;
        } catch (IOException e) {
            if (!live) error = R.string.unreachable;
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

    private AudioRecord openMic(int mode, MicInput input) {
        int minimum = AudioRecord.getMinBufferSize(input.rate(), AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT);
        if (minimum <= 0) throw new MicInput.Unavailable();
        // Android specifies the recorder buffer in bytes. Reserve at least
        // four 10 ms blocks of 16-bit mono samples for scheduling delays.
        int size = Math.max(minimum, input.rate() / 100 * 2 * 4);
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
        for (int source : sources) {
            if (closing) throw new IllegalStateException();
            AudioRecord recorder = null;
            try {
                recorder = new AudioRecord(source, input.rate(), AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT, size);
                if (recorder.getState() != AudioRecord.STATE_INITIALIZED)
                    throw new IllegalStateException();
                input.prefer(recorder);
                boolean wide = mode != MicSettings.STANDARD && MicInput.PHONE.equals(input.name)
                        && requestRoomPickup(recorder);
                if (closing) throw new IllegalStateException();
                recorder.startRecording();
                if (recorder.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING)
                    throw new IllegalStateException();
                sourceLabel = input.bluetooth ? R.string.headset_input : source == raw ? R.string.unprocessed
                        : source == speech ? R.string.speech_input : R.string.standard_input;
                sourceFallback = !input.bluetooth && mode == MicSettings.NATURAL && source != raw;
                sourceWide = wide;
                return recorder;
            } catch (RuntimeException e) {
                if (recorder != null) recorder.release();
                if (e instanceof SecurityException || source == basic) throw e;
            }
        }
        throw new IllegalStateException();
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
                    input.begin(this);
                    // A preset change reopens only the recorder. Changing the
                    // device also unwinds Bluetooth. Both keep TLS and mute.
                    while (!closing && choice == MicInput.selected) readPreset(input, choice, output);
                } finally {
                    input.end();
                }
            }
        } finally {
            captureLock.unlock();
        }
    }

    private void readPreset(MicInput input, InputChoice choice, OutputStream output) throws IOException {
        int mode = MicSettings.active.mode;
        routing = true;
        routed = choice.displayName();
        sourceLabel = level = gainDb = 0;
        MicGain gain = new MicGain();
        AudioRecord mic = openMic(mode, input);
        try {
            synchronized (recorderLock) {
                if (closing) return;
                activeRecorder = mic;
            }
            lastWrite = SystemClock.elapsedRealtime();
            if (!live) {
                live = true;
                main.post(this::updateNotification);
            }
            long deadline = lastWrite + (input.bluetooth ? 15000 : 2500);
            boolean confirmed = false;
            short[] samples = new short[SAMPLES];
            byte[] packet = new byte[SAMPLES * 2];
            while (!closing && choice == MicInput.selected) {
                MicSettings settings = MicSettings.active;
                if (settings.mode != mode) return;
                int count = mic.read(samples, 0, input.rate() / 100, AudioRecord.READ_BLOCKING);
                if (closing || choice != MicInput.selected || mode != MicSettings.active.mode) return;
                if (count <= 0) throw new IllegalStateException();
                // A route request can succeed before Android switches mics.
                // Send silence until the requested route is reported. The route
                // is sampled once per read, so this check cannot establish which
                // mic produced every sample in a block spanning a route change.
                AudioDeviceInfo actual = mic.getRoutedDevice();
                boolean ready = input.matches(actual);
                if (!ready) {
                    if (confirmed || SystemClock.elapsedRealtime() > deadline)
                        throw new MicInput.Unavailable();
                } else {
                    confirmed = true;
                    if (MicInput.SYSTEM.equals(input.name) || MicInput.LEGACY.equals(input.name))
                        routed = MicInput.describe(actual);
                    routing = false;
                }
                if (input.rate() == 8000) count = MicGain.expandSco(samples, count);
                // The receiver expects signed little-endian 16-bit samples. Muting keeps
                // the stream in sync by sending exactly the same number of silent samples.
                if (controls.muted() || !ready || choice != MicInput.selected) {
                    Arrays.fill(packet, (byte)0);
                    gain.reset();
                    level = 0;
                } else {
                    gain.apply(samples, count, settings.automatic, settings.db);
                    for (int i = 0; i < count; i++) {
                        int sample = samples[i];
                        packet[2*i] = (byte)sample;
                        packet[2*i + 1] = (byte)(sample >> 8);
                    }
                    level = Math.max(gain.peak, level * 9 / 10);
                }
                gainDb = gain.gainDb;
                if (closing) break;
                // The user can mute or switch inputs while gain is being applied.
                // Recheck before writing. Bytes already queued cannot be withdrawn.
                if (controls.muted() || choice != MicInput.selected) Arrays.fill(packet, (byte)0);
                output.write(packet, 0, count * 2);
                lastWrite = SystemClock.elapsedRealtime();
            }
        } finally {
            synchronized (recorderLock) {
                activeRecorder = null;
            }
            mic.release();
        }
    }

    private void closeResources() {
        closing = true;
        main.removeCallbacksAndMessages(null);
        new Thread(() -> {
            try { socket.close(); } catch (IOException ignored) { }
            // Closing the socket cannot unblock AudioRecord.read. Stop on a
            // worker, and serialize against release in the recorder's finally.
            synchronized (recorderLock) {
                if (activeRecorder != null) {
                    try { activeRecorder.stop(); } catch (IllegalStateException ignored) { }
                }
            }
        }, "AirMic stop").start();
        if (wake != null && wake.isHeld()) wake.release();
        if (current == this) current = null;
    }

    private void finishSession(int error) {
        if (closing) return;
        message = error;
        closeResources();
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    @Override public void onDestroy() {
        if (!closing) closeResources();
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent intent) { return null; }
}

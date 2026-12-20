package local.airmic.phone;

import java.io.IOException;

/** One instance per call. All writes and close run under OpusOutput's lock. */
final class OpusEncoder implements AutoCloseable {
    private static native long create();
    private static native boolean encodeFrame(long handle, byte[] input, byte[] out, boolean reset);
    private static native void destroy(long handle);
    private long state;

    OpusEncoder() throws IOException {
        try {
            System.loadLibrary("airmic_opus");
            state = create();
        } catch (UnsatisfiedLinkError unavailable) {
            throw new IOException("Missing Opus encoder", unavailable);
        }
        if (state == 0) throw new IOException("Could not initialize Opus");
    }

    void encode(byte[] input, byte[] output, boolean reset) throws IOException {
        if (state == 0 || !encodeFrame(state, input, output, reset))
            throw new IOException("Could not encode Opus frame");
    }

    @Override public void close() {
        if (state != 0) destroy(state);
        state = 0;
    }
}

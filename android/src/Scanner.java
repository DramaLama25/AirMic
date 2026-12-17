package local.airmic.phone;

import android.graphics.*;
import android.hardware.Camera;
import android.view.*;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.io.IOException;
import java.util.List;

/** A small, offline scanner. We use only the brightness data from a camera
 * preview. No photographs are taken, saved or uploaded. */
@SuppressWarnings("deprecation")
final class Scanner extends TextureView implements TextureView.SurfaceTextureListener {
    private final MainActivity owner;
    private Camera camera;
    private int width, height;

    Scanner(MainActivity owner) {
        super(owner);
        this.owner = owner;
        setSurfaceTextureListener(this);
    }

    private int rearCamera() {
        Camera.CameraInfo info = new Camera.CameraInfo();
        for (int i = 0; i < Camera.getNumberOfCameras(); i++) {
            Camera.getCameraInfo(i, info);
            if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) return i;
        }
        return 0;
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture surface, int w, int h) {
        try {
            int id = rearCamera();
            Camera.CameraInfo info = new Camera.CameraInfo();
            Camera.getCameraInfo(id, info);
            camera = Camera.open(id);
            Camera.Parameters params = camera.getParameters();
            // Near 1280x720 gives the QR reader detail without processing 4K images.
            Camera.Size best = params.getPreviewSize();
            for (Camera.Size s : params.getSupportedPreviewSizes()) {
                if (Math.abs(s.width*s.height - 921600) < Math.abs(best.width*best.height - 921600)) best = s;
            }
            width = best.width;
            height = best.height;
            params.setPreviewSize(width, height);
            params.setPreviewFormat(ImageFormat.NV21);
            List<String> focus = params.getSupportedFocusModes();
            if (focus.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            else if (focus.contains(Camera.Parameters.FOCUS_MODE_AUTO)) {
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_AUTO);
                setOnClickListener(v -> {
                    if (camera != null) try { camera.autoFocus(null); } catch (RuntimeException ignored) {}
                });
            }
            camera.setParameters(params);

            // Camera buffers often arrive sideways. Rotate just the display, since
            // ZXing recognizes a QR at any angle. Crop to a square without distortion.
            int rotation = owner.getWindowManager().getDefaultDisplay().getRotation() * 90;
            int angle = (info.orientation - rotation + 360) % 360;
            if (info.facing == Camera.CameraInfo.CAMERA_FACING_FRONT)
                angle = (360 - (info.orientation + rotation) % 360) % 360;
            camera.setDisplayOrientation(angle);
            boolean sideways = angle % 180 != 0;
            float ratio = sideways ? (float)height / width : (float)width / height;
            Matrix m = new Matrix();
            m.setScale(Math.max(1f, ratio*h/w), Math.max(1f, w/(ratio*h)), w/2f, h/2f);
            setTransform(m);
            camera.setPreviewTexture(surface);
            camera.startPreview();
            requestFrame();
        } catch (IOException | RuntimeException e) {
            post(() -> owner.scannerError(this));
        }
    }

    private void requestFrame() {
        if (camera == null) return;
        try {
            // Ask for another frame only after processing the previous one.
            camera.setOneShotPreviewCallback((data, source) -> {
                if (source != camera) return;
                new Thread(() -> decode(data, source), "Read pairing QR").start();
            });
        } catch (RuntimeException e) {
            owner.scannerError(this);
        }
    }

    private void decode(byte[] data, Camera source) {
        // NV21 puts one brightness byte per pixel first. Decode the full buffer
        // in sensor coordinates, independent of how the preview is cropped.
        String text = null;
        try {
            LuminanceSource image = new PlanarYUVLuminanceSource(data, width, height, 0, 0, width, height, false);
            text = new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(image))).getText();
        } catch (ReaderException | RuntimeException ignored) {
            // A preview frame without a readable QR is normal.
        }
        String result = text;
        owner.runOnUiThread(() -> {
            // Cancel or rotation can release this camera while decoding. Drop a
            // stale result before it can pair a PC or request another frame.
            if (source != camera) return;
            if (result != null && owner.onCode(result)) return;
            postDelayed(this::requestFrame, 120);
        });
    }

    void close() {
        if (camera != null) {
            camera.release();
            camera = null;
        }
    }

    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture surface) { close(); return true; }
    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture s, int w, int h) {}
    @Override public void onSurfaceTextureUpdated(SurfaceTexture s) {}
}

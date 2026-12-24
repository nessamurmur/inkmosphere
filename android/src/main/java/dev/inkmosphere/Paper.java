package dev.inkmosphere;

import java.nio.charset.StandardCharsets;

// UI-thread JNI adapter. Blood owns the sheet and releases it on close.
final class Paper {
    static { System.loadLibrary("inkmosphere_android"); }

    private Paper() {}
    private static final ThreadLocal<Long> current = new ThreadLocal<>();

    private static native long begin(byte[] path);
    private static native void end(long handle);
    private static native void resize(long handle, float w, float h);
    private static native byte[] capture(long handle);
    private static native byte[] input(long handle, int action, int id, long ms, float[] samples);
    private static native float[] project(long handle, boolean saved);

    private static long sheet() {
        Long handle = current.get();
        if (handle == null) throw new IllegalStateException("Sheet closed");
        return handle;
    }

    static void open(String file) {
        if (current.get() != null) throw new IllegalStateException("A sheet is already open");
        long handle = begin(file.getBytes(StandardCharsets.UTF_8));
        if (handle == 0) throw new IllegalStateException("Cannot open the drawing");
        current.set(handle);
    }

    static void close() {
        Long handle = current.get();
        current.remove();
        if (handle != null) end(handle);
    }

    static void fit(float width, float height) { resize(sheet(), width, height); }
    static byte[] share() { return capture(sheet()); }

    // Pointer ID, MotionEvent tool type, x and y in display-independent units.
    static byte[] touch(int phase, int id, long millis, float[] samples) {
        return input(sheet(), phase, id, millis, samples);
    }

    // Zoom followed by each path's point count and projected coordinate pairs.
    static float[] frame(boolean saved) { return project(sheet(), saved); }
}

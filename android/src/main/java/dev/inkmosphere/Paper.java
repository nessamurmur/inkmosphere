package dev.inkmosphere;

final class Paper {
    static { System.loadLibrary("inkmosphere_android"); }

    private Paper() {}
    static native void open(String file);
    static native void close();
    static native void fit(float width, float height);
    static native byte[] share();

    // Each sample carries pointer ID, MotionEvent tool type, x and y in display-independent units.
    static native byte[] touch(int phase, int id, long millis, float[] samples);

    // Request the saved page or just the stroke in progress. Each reply carries
    // zoom followed by each path's point count and projected coordinate pairs.
    static native float[] frame(boolean saved);
}

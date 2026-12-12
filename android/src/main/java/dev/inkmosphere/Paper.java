package dev.inkmosphere;

final class Paper {
    static { System.loadLibrary("inkmosphere_android"); }

    private Paper() {}
    static native void open(String file);
    static native void close();
    static native void fit(float width, float height);
    static native byte[] share();

    // Each sample carries pointer ID, stylus flag, x and y in display-independent units.
    static native byte[] touch(int phase, int id, long millis, float[] samples);

    // Zoom followed by each path's point count and projected coordinate pairs.
    static native float[] frame();
}

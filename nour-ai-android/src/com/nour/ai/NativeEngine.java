package com.nour.ai;

/**
 * JNI entry point for the in-process llama.cpp engine.
 * The native library is packaged inside the APK; no local server or terminal is used.
 */
public final class NativeEngine {
    private static boolean loaded;

    private NativeEngine() {}

    public static synchronized boolean isAvailable() {
        if (loaded) return true;
        try {
            System.loadLibrary("nour_engine");
            loaded = true;
            return true;
        } catch (UnsatisfiedLinkError | SecurityException error) {
            return false;
        }
    }

    public static native boolean initialize();
    public static native String systemInfo();
}

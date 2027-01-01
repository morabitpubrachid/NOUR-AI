package com.nour.ai;

/** In-process JNI binding for the packaged llama.cpp engine. */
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

    public static native boolean loadModel(String modelPath, int contextSize, int threads);
    public static native String generate(String prompt, int maxTokens);
    public static native void releaseModel();
    public static native String systemInfo();
}

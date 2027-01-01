#include <jni.h>
#include <string>
#include "llama.h"

extern "C" JNIEXPORT jboolean JNICALL
Java_com_nour_ai_NativeEngine_initialize(JNIEnv *, jclass) {
    llama_backend_init();
    return JNI_TRUE;
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_nour_ai_NativeEngine_systemInfo(JNIEnv *env, jclass) {
    const char *info = llama_print_system_info();
    return env->NewStringUTF(info ? info : "llama.cpp native engine ready");
}

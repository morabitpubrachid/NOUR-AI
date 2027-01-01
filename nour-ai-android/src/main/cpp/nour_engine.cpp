#include <jni.h>
#include <algorithm>
#include <cstdint>
#include <mutex>
#include <string>
#include <vector>
#include "llama.h"

namespace {
std::mutex engine_mutex;
llama_model * model = nullptr;
llama_context * context = nullptr;
const llama_vocab * vocab = nullptr;

void release_locked() {
    if (context) { llama_free(context); context = nullptr; }
    if (model) { llama_model_free(model); model = nullptr; }
    vocab = nullptr;
}

std::string jstring_to_utf8(JNIEnv * env, jstring value) {
    if (!value) return {};
    const char * chars = env->GetStringUTFChars(value, nullptr);
    if (!chars) return {};
    std::string result(chars);
    env->ReleaseStringUTFChars(value, chars);
    return result;
}

// llama.cpp b13552's batch setters return void; only add_token returns an index.
bool set_batch_tokens(llama_batch_ext * batch, const llama_token * tokens,
                      int32_t count, llama_pos first_pos) {
    if (!batch || !tokens || count <= 0) return false;
    llama_batch_ext_clear(batch);
    for (int32_t i = 0; i < count; ++i) {
        const int32_t index = llama_batch_ext_add_token(batch, 0, tokens[i]);
        if (index < 0) return false;
        const llama_pos position = first_pos + i;
        llama_batch_ext_set_pos(batch, index, &position);
    }
    llama_batch_ext_set_output_logits(batch, count - 1, true);
    return true;
}
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_nour_ai_NativeEngine_loadModel(JNIEnv * env, jclass, jstring path,
                                        jint context_size, jint threads) {
    std::lock_guard<std::mutex> lock(engine_mutex);
    release_locked();
    const std::string model_path = jstring_to_utf8(env, path);
    if (model_path.empty()) return JNI_FALSE;

    llama_backend_init();
    llama_model_params model_params = llama_model_default_params();
    model_params.n_gpu_layers = 0;
    model = llama_model_load_from_file(model_path.c_str(), model_params);
    if (!model) return JNI_FALSE;

    llama_context_params context_params = llama_context_default_params();
    context_params.n_ctx = static_cast<uint32_t>(std::max(512, context_size));
    context_params.n_batch = 512;
    context_params.n_ubatch = 512;
    context = llama_init_from_model(model, context_params);
    if (!context) { release_locked(); return JNI_FALSE; }

    llama_set_n_threads(context, std::max(1, threads), std::max(1, threads));
    vocab = llama_model_get_vocab(model);
    if (!vocab) { release_locked(); return JNI_FALSE; }
    return JNI_TRUE;
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_nour_ai_NativeEngine_generate(JNIEnv * env, jclass, jstring prompt_value,
                                       jint max_tokens) {
    std::lock_guard<std::mutex> lock(engine_mutex);
    if (!model || !context || !vocab || !prompt_value)
        return env->NewStringUTF("NOUR engine is not loaded.");

    const std::string user_text = jstring_to_utf8(env, prompt_value);
    if (user_text.empty()) return env->NewStringUTF("");

    // Qwen2.5 Instruct chat template.
    const std::string prompt = "<|im_start|>system\nYou are NOUR, a helpful assistant. Reply in the user's language.\n<|im_end|>\n<|im_start|>user\n" +
        user_text + "\n<|im_end|>\n<|im_start|>assistant\n";
    llama_memory_clear(llama_get_memory(context), true);

    const int32_t prompt_length = static_cast<int32_t>(prompt.size());
    int32_t token_count = llama_tokenize(vocab, prompt.c_str(), prompt_length,
                                         nullptr, 0, true, true);
    if (token_count >= 0) return env->NewStringUTF("Unable to tokenize prompt.");
    token_count = -token_count;
    if (token_count <= 0 || token_count > static_cast<int32_t>(llama_n_ctx(context)) - 8)
        return env->NewStringUTF("Prompt is too long for the configured context.");

    std::vector<llama_token> tokens(static_cast<size_t>(token_count));
    const int32_t actual = llama_tokenize(vocab, prompt.c_str(), prompt_length,
                                          tokens.data(), token_count, true, true);
    if (actual < 0) return env->NewStringUTF("Prompt tokenization failed.");

    llama_batch_ext * batch = llama_batch_ext_init(context);
    if (!batch) return env->NewStringUTF("Unable to allocate inference batch.");

    if (!set_batch_tokens(batch, tokens.data(), token_count, 0)) {
        llama_batch_ext_free(batch);
        return env->NewStringUTF("Unable to prepare prompt tokens.");
    }

    // This Qwen text model is decoder-only. Encoder models are handled separately.
    if (llama_model_has_encoder(model)) {
        llama_batch_ext_free(batch);
        return env->NewStringUTF("This model architecture is not supported by the text-only decoder path.");
    }
    if (llama_process(context, LLAMA_PROCESS_TYPE_DECODE, batch) != 0) {
        llama_batch_ext_free(batch);
        return env->NewStringUTF("Prompt evaluation failed.");
    }

    llama_sampler * sampler = llama_sampler_chain_init(llama_sampler_chain_default_params());
    if (!sampler) {
        llama_batch_ext_free(batch);
        return env->NewStringUTF("Unable to initialize sampler.");
    }
    llama_sampler_chain_add(sampler, llama_sampler_init_greedy());

    std::string output;
    const int32_t limit = std::max(1, std::min(1024, static_cast<int>(max_tokens)));
    for (int32_t step = 0; step < limit; ++step) {
        const llama_token token = llama_sampler_sample(sampler, context, -1);
        if (llama_vocab_is_eog(vocab, token)) break;

        char piece[512];
        const int32_t piece_size = llama_token_to_piece(vocab, token, piece,
                                                        sizeof(piece), 0, true);
        if (piece_size < 0) break;
        output.append(piece, static_cast<size_t>(piece_size));
        llama_sampler_accept(sampler, token);

        if (!set_batch_tokens(batch, &token, 1, token_count + step)) break;
        if (llama_process(context, LLAMA_PROCESS_TYPE_DECODE, batch) != 0) break;
    }

    llama_sampler_free(sampler);
    llama_batch_ext_free(batch);
    return env->NewStringUTF(output.c_str());
}

extern "C" JNIEXPORT void JNICALL
Java_com_nour_ai_NativeEngine_releaseModel(JNIEnv *, jclass) {
    std::lock_guard<std::mutex> lock(engine_mutex);
    release_locked();
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_nour_ai_NativeEngine_systemInfo(JNIEnv * env, jclass) {
    const char * info = llama_print_system_info();
    return env->NewStringUTF(info ? info : "llama.cpp native engine ready");
}

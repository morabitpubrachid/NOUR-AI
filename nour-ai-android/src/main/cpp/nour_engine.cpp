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

// JNI's GetStringUTFChars/NewStringUTF use Modified UTF-8, not standard UTF-8.
// Convert explicitly so Arabic and supplementary Unicode characters survive inference.
std::string jstring_to_utf8(JNIEnv * env, jstring value) {
    if (!value) return {};
    const jsize length = env->GetStringLength(value);
    const jchar * chars = env->GetStringChars(value, nullptr);
    if (!chars) return {};
    std::string out;
    out.reserve(static_cast<size_t>(length) * 3);
    for (jsize i = 0; i < length; ++i) {
        uint32_t cp = chars[i];
        if (cp >= 0xD800 && cp <= 0xDBFF && i + 1 < length &&
            chars[i + 1] >= 0xDC00 && chars[i + 1] <= 0xDFFF) {
            cp = 0x10000 + ((cp - 0xD800) << 10) + (chars[++i] - 0xDC00);
        }
        if (cp <= 0x7F) out.push_back(static_cast<char>(cp));
        else if (cp <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp <= 0xFFFF) {
            out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        }
    }
    env->ReleaseStringChars(value, chars);
    return out;
}

jstring utf8_to_jstring(JNIEnv * env, const std::string & value) {
    std::vector<jchar> out;
    out.reserve(value.size());
    const unsigned char * p = reinterpret_cast<const unsigned char *>(value.data());
    size_t i = 0;
    while (i < value.size()) {
        uint32_t cp = p[i++];
        int extra = 0;
        if ((cp & 0xE0) == 0xC0) { cp &= 0x1F; extra = 1; }
        else if ((cp & 0xF0) == 0xE0) { cp &= 0x0F; extra = 2; }
        else if ((cp & 0xF8) == 0xF0) { cp &= 0x07; extra = 3; }
        else if (cp >= 0x80) { cp = 0xFFFD; extra = 0; }
        bool valid = i + static_cast<size_t>(extra) <= value.size();
        for (int n = 0; valid && n < extra; ++n) {
            const unsigned char c = p[i++];
            if ((c & 0xC0) != 0x80) { valid = false; break; }
            cp = (cp << 6) | (c & 0x3F);
        }
        if (!valid || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) cp = 0xFFFD;
        if (cp <= 0xFFFF) out.push_back(static_cast<jchar>(cp));
        else {
            cp -= 0x10000;
            out.push_back(static_cast<jchar>(0xD800 + (cp >> 10)));
            out.push_back(static_cast<jchar>(0xDC00 + (cp & 0x3FF)));
        }
    }
    return env->NewString(out.data(), static_cast<jsize>(out.size()));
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
        if (!llama_batch_ext_set_pos(batch, index, &position)) return false;
    }
    return llama_batch_ext_set_output_logits(batch, count - 1, true);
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
        return utf8_to_jstring(env, "NOUR engine is not loaded.");

    const std::string user_text = jstring_to_utf8(env, prompt_value);
    if (user_text.empty()) return utf8_to_jstring(env, "");

    // The user's text must not be able to close its turn and write a system turn of its own.
    std::string safe_text = user_text;
    for (size_t at = safe_text.find("<|"); at != std::string::npos; at = safe_text.find("<|", at))
        safe_text.replace(at, 2, "< |");

    // Qwen2.5 Instruct chat template.
    const std::string prompt = "<|im_start|>system\nأنت NOUR AI، مساعد ذكي وودود. أجب بلغة المستخدم وبالدارجة المغربية الطبيعية عندما يكتب بالدارجة. افهم الأخطاء الإملائية من السياق. استعمل سجل المحادثة للإجابة على المتابعة. أجب مباشرة وباختصار مفيد. لا تخترع الحقائق؛ إذا لم تكن متأكداً فقل ذلك. لا تدّع الوصول إلى الإنترنت أو الهاتف أو تنفيذ إجراءات لم تنفذها أداة فعلاً.\n<|im_end|>\n<|im_start|>user\n" +
        safe_text + "\n<|im_end|>\n<|im_start|>assistant\n";
    llama_memory_clear(llama_get_memory(context), true);

    const int32_t prompt_length = static_cast<int32_t>(prompt.size());
    int32_t token_count = llama_tokenize(vocab, prompt.c_str(), prompt_length,
                                         nullptr, 0, true, true);
    if (token_count >= 0) return utf8_to_jstring(env, "Unable to tokenize prompt.");
    token_count = -token_count;
    if (token_count <= 0 || token_count > static_cast<int32_t>(llama_n_ctx(context)) - 8)
        return utf8_to_jstring(env, "Prompt is too long for the configured context.");

    std::vector<llama_token> tokens(static_cast<size_t>(token_count));
    const int32_t actual = llama_tokenize(vocab, prompt.c_str(), prompt_length,
                                          tokens.data(), token_count, true, true);
    if (actual < 0) return utf8_to_jstring(env, "Prompt tokenization failed.");

    llama_batch_ext * batch = llama_batch_ext_init(context);
    if (!batch) return utf8_to_jstring(env, "Unable to allocate inference batch.");

    // This Qwen text model is decoder-only. Encoder models are handled separately.
    if (llama_model_has_encoder(model)) {
        llama_batch_ext_free(batch);
        return utf8_to_jstring(env, "This model architecture is not supported by the text-only decoder path.");
    }
    // One call cannot take more than n_batch tokens, so a long prompt (an attached file) goes in pieces.
    const int32_t n_batch = static_cast<int32_t>(llama_n_batch(context));
    for (int32_t start = 0; start < token_count; start += n_batch) {
        const int32_t count = std::min(n_batch, token_count - start);
        if (!set_batch_tokens(batch, tokens.data() + start, count, start) ||
            llama_process(context, LLAMA_PROCESS_TYPE_DECODE, batch) < 0) {
            llama_batch_ext_free(batch);
            return utf8_to_jstring(env, "Prompt evaluation failed.");
        }
    }

    llama_sampler * sampler = llama_sampler_chain_init(llama_sampler_chain_default_params());
    if (!sampler) {
        llama_batch_ext_free(batch);
        return utf8_to_jstring(env, "Unable to initialize sampler.");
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

        if (!set_batch_tokens(batch, &token, 1, token_count + step)) break;
        if (llama_process(context, LLAMA_PROCESS_TYPE_DECODE, batch) < 0) break;
    }

    llama_sampler_free(sampler);
    llama_batch_ext_free(batch);
    return utf8_to_jstring(env, output);
}

extern "C" JNIEXPORT void JNICALL
Java_com_nour_ai_NativeEngine_releaseModel(JNIEnv *, jclass) {
    std::lock_guard<std::mutex> lock(engine_mutex);
    release_locked();
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_nour_ai_NativeEngine_systemInfo(JNIEnv * env, jclass) {
    const char * info = llama_print_system_info();
    return utf8_to_jstring(env, info ? info : "llama.cpp native engine ready");
}

package com.nour.ai;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Builds a bounded, role-correct conversation for the OpenAI-compatible chat endpoint. */
final class ChatContext {
    private static final int MAX_HISTORY_MESSAGES = 12;
    private static final int MAX_HISTORY_CHARS = 12000;

    private ChatContext() {}

    static String systemPrompt(String language) {
        String selected = language == null ? "ar-MA" : language;
        return "أنت NOUR AI، مساعد ذكي وودود. اللغة المفضلة للمستخدم: " + selected + ". "
            + "جاوب بلغة المستخدم وباللهجة المناسبة؛ إذا كانت اللغة ar-MA استعمل الدارجة المغربية الطبيعية والواضحة. "
            + "افهم الكلمات الدارجة والأخطاء الإملائية من السياق، وما تسخرش من المستخدم بسببها. "
            + "جاوب مباشرة وباختصار مفيد، وتجنب تكرار التحية أو طلب التوضيح بلا حاجة. "
            + "استعمل الرسائل السابقة لفهم الضمائر والموضوع ومتابعة الحوار، ولا تتجاهل سياق المحادثة. "
            + "ما تخترعش الحقائق أو الأرقام أو المصادر. إذا ما كنتش متأكد، صرّح بذلك بوضوح. "
            + "ما تدّعيش الوصول للإنترنت أو الهاتف أو الحسابات أو المعلومات الآنية والشخصية إلا إذا كانت أداة متاحة وأكدت ذلك. "
            + "إذا كان السؤال ناقصاً، اسأل سؤالاً واحداً محدداً. "
            + "لا تدّعي تنفيذ أي إجراء على الهاتف أو الحاسوب؛ اطلب الموافقة واستعمل مسار المهام المخصص عند الحاجة.";
    }

    /**
     * History already contains the just-submitted user message (sendTask saves it before calling chat).
     * Exclude that last entry and append the full prompt, which may also include an attachment.
     */
    static JSONArray buildMessages(JSONArray history, String currentPrompt, String language) throws JSONException {
        JSONArray messages = new JSONArray();
        messages.put(new JSONObject().put("role", "system").put("content", systemPrompt(language)));

        int end = history == null ? 0 : history.length();
        if (end > 0) {
            JSONObject last = history.optJSONObject(end - 1);
            if (last != null && last.optBoolean("u", false)) end--;
        }

        List<JSONObject> selected = new ArrayList<JSONObject>();
        int chars = 0;
        for (int i = end - 1; i >= 0 && selected.size() < MAX_HISTORY_MESSAGES; i--) {
            JSONObject item = history.optJSONObject(i);
            if (item == null) continue;
            String value = item.optString("t", "");
            if (value.isEmpty() || chars + value.length() > MAX_HISTORY_CHARS) continue;
            String role = item.optBoolean("u", false) ? "user" : "assistant";
            selected.add(new JSONObject().put("role", role).put("content", value));
            chars += value.length();
        }
        Collections.reverse(selected);
        for (JSONObject item : selected) messages.put(item);

        messages.put(new JSONObject().put("role", "user").put("content", currentPrompt == null ? "" : currentPrompt));
        return messages;
    }

    static String buildNativePrompt(JSONArray history, String currentPrompt) throws JSONException {
        JSONArray messages = buildMessages(history, currentPrompt, "ar-MA");
        StringBuilder prompt = new StringBuilder();
        for (int i = 1; i < messages.length(); i++) {
            JSONObject item = messages.getJSONObject(i);
            prompt.append(item.optString("role", "user").equals("assistant") ? "المساعد: " : "المستخدم: ");
            prompt.append(item.optString("content", "")).append("\\n\\n");
        }
        return prompt.toString();
    }
}

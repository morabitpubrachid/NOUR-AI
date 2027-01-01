package com.nour.ai;

import android.content.Context;
import android.os.StatFs;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;

/** Downloads the pinned public Qwen GGUF into app-private storage and verifies its SHA-256. */
public final class ModelManager {
    public static final long MODEL_BYTES = 491400032L;
    private static final String FILE = "qwen2.5-0.5b-instruct-q4_k_m.gguf";
    private static final String SHA256 = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
    private static final String URL =
        "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/6dd44a1/qwen2.5-0.5b-instruct-q4_k_m.gguf";

    public interface Progress { void update(long downloaded, long total); }
    private ModelManager() {}

    public static File modelFile(Context context) { return new File(context.getFilesDir(), FILE); }
    public static boolean isVerified(Context context) {
        File f = modelFile(context);
        if (!f.isFile() || f.length() != MODEL_BYTES) return false;
        try { return SHA256.equals(sha256(f)); } catch (Exception e) { return false; }
    }

    public static File download(Context context, Progress progress) throws Exception {
        File target = modelFile(context);
        if (isVerified(context)) return target;
        if (target.exists() && !target.delete()) throw new IOException("تعذر حذف ملف نموذج غير مكتمل");
        StatFs stat = new StatFs(context.getFilesDir().getAbsolutePath());
        if (stat.getAvailableBytes() < MODEL_BYTES + 64L * 1024L * 1024L)
            throw new IOException("المساحة الحرة غير كافية. يلزم نحو 550 MB على الأقل.");
        File part = new File(context.getFilesDir(), FILE + ".part");
        if (part.exists() && !part.delete()) throw new IOException("تعذر تنظيف تنزيل سابق");
        HttpURLConnection connection = (HttpURLConnection) new URL(URL).openConnection();
        connection.setConnectTimeout(20000);
        connection.setReadTimeout(45000);
        connection.setInstanceFollowRedirects(true);
        connection.setRequestProperty("User-Agent", "NOUR-AI-Android/1.0");
        try {
            int code = connection.getResponseCode();
            if (code != 200) throw new IOException("تنزيل النموذج فشل: HTTP " + code);
            String header = connection.getHeaderField("Content-Length");
            long declared = header == null ? -1 : Long.parseLong(header.trim());
            if (declared > 0 && declared != MODEL_BYTES)
                throw new IOException("حجم النموذج المستلم غير مطابق للنسخة المثبتة.");
            try (InputStream in = new BufferedInputStream(connection.getInputStream());
                 FileOutputStream out = new FileOutputStream(part)) {
                byte[] buffer = new byte[1024 * 256];
                long count = 0;
                int n;
                while ((n = in.read(buffer)) != -1) {
                    count += n;
                    if (count > MODEL_BYTES) throw new IOException("حجم التنزيل تجاوز الحجم المتوقع.");
                    out.write(buffer, 0, n);
                    if (progress != null) progress.update(count, MODEL_BYTES);
                }
                out.getFD().sync();
                if (count != MODEL_BYTES) throw new IOException("التنزيل غير مكتمل: " + count + "/" + MODEL_BYTES);
            }
            String actual = sha256(part);
            if (!SHA256.equals(actual)) throw new IOException("فشل التحقق من سلامة النموذج (SHA-256).");
            if (!part.renameTo(target)) throw new IOException("تعذر تثبيت ملف النموذج.");
            return target;
        } catch (Exception e) {
            part.delete();
            throw e;
        } finally {
            connection.disconnect();
        }
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream in = new BufferedInputStream(new FileInputStream(file))) {
            byte[] buffer = new byte[1024 * 256];
            int n;
            while ((n = in.read(buffer)) != -1) digest.update(buffer, 0, n);
        }
        StringBuilder out = new StringBuilder(64);
        for (byte b : digest.digest()) out.append(String.format(java.util.Locale.ROOT, "%02x", b & 0xff));
        return out.toString();
    }
}

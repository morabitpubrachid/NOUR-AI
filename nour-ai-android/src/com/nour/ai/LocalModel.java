package com.nour.ai;

import android.content.Context;
import android.os.StatFs;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;

/** Downloads the official Qwen GGUF once into private app storage and verifies its SHA-256. */
final class LocalModel {
    static final String FILE_NAME = "qwen2.5-0.5b-instruct-q4_k_m.gguf";
    static final long EXPECTED_BYTES = 491400032L;
    static final String SHA256 = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
    static final String URL = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/" + FILE_NAME;

    interface Progress { void update(long downloaded, long total); }

    private LocalModel() {}

    static File file(Context context) {
        return new File(context.getFilesDir(), FILE_NAME);
    }

    static synchronized File ensure(Context context, Progress progress) throws Exception {
        File target = file(context);
        if (target.isFile() && target.length() == EXPECTED_BYTES && SHA256.equals(sha256(target))) return target;
        if (target.exists() && !target.delete()) throw new java.io.IOException("تعذر حذف ملف نموذج غير مكتمل");
        File partial = new File(context.getFilesDir(), FILE_NAME + ".part");
        if (partial.exists() && !partial.delete()) throw new java.io.IOException("تعذر تنظيف التنزيل السابق");

        StatFs disk = new StatFs(context.getFilesDir().getAbsolutePath());
        long required = EXPECTED_BYTES + 64L * 1024L * 1024L;
        if (disk.getAvailableBytes() < required) throw new java.io.IOException("المساحة الحرة غير كافية؛ نحتاج حوالي 550 MB على الأقل.");

        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(URL).openConnection();
            connection.setInstanceFollowRedirects(true);
            connection.setConnectTimeout(20000);
            connection.setReadTimeout(30000);
            connection.setRequestProperty("User-Agent", "NOUR-AI-Android");
            int code = connection.getResponseCode();
            if (code != HttpURLConnection.HTTP_OK) throw new java.io.IOException("فشل تنزيل النموذج: HTTP " + code);
            long length = connection.getContentLengthLong();
            if (length > 0 && length != EXPECTED_BYTES) throw new java.io.IOException("حجم ملف النموذج غير مطابق للمصدر الرسمي.");

            InputStream in = connection.getInputStream();
            FileOutputStream out = new FileOutputStream(partial);
            byte[] buffer = new byte[64 * 1024];
            long count = 0;
            int read;
            try {
                while ((read = in.read(buffer)) != -1) {
                    out.write(buffer, 0, read);
                    count += read;
                    if (progress != null) progress.update(count, EXPECTED_BYTES);
                }
                out.getFD().sync();
            } finally {
                try { in.close(); } catch (Exception ignored) {}
                try { out.close(); } catch (Exception ignored) {}
            }
            if (count != EXPECTED_BYTES) throw new java.io.IOException("التنزيل ناقص؛ الحجم المستلم غير مطابق.");
            if (!SHA256.equals(sha256(partial))) throw new java.io.IOException("فشل التحقق من سلامة النموذج (SHA-256).");
            if (!partial.renameTo(target)) throw new java.io.IOException("تعذر تثبيت ملف النموذج داخل التطبيق.");
            return target;
        } catch (Exception error) {
            partial.delete();
            throw error;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        InputStream in = new FileInputStream(file);
        try {
            byte[] buffer = new byte[128 * 1024];
            int read;
            while ((read = in.read(buffer)) != -1) digest.update(buffer, 0, read);
        } finally { in.close(); }
        StringBuilder hex = new StringBuilder(64);
        for (byte value : digest.digest()) hex.append(String.format(java.util.Locale.ROOT, "%02x", value & 0xff));
        return hex.toString();
    }
}

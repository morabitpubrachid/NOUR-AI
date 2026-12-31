package com.nour.ai;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Everything NOUR keeps on the phone, encrypted with an AES key that never leaves the Android Keystore. */
final class Vault {
	private static final String ALIAS = "nour";

	private static SecretKey key() throws GeneralSecurityException, IOException {
		KeyStore store = KeyStore.getInstance("AndroidKeyStore");
		store.load(null);
		if (!store.containsAlias(ALIAS)) {
			KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
			generator.init(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
				.setBlockModes(KeyProperties.BLOCK_MODE_GCM)
				.setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
				.build());
			generator.generateKey();
		}
		return (SecretKey) store.getKey(ALIAS, null);
	}

	static String seal(String text) throws GeneralSecurityException, IOException {
		Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
		cipher.init(Cipher.ENCRYPT_MODE, key());
		byte[] iv = cipher.getIV();
		byte[] sealed = cipher.doFinal(text.getBytes("UTF-8"));
		byte[] all = Arrays.copyOf(iv, iv.length + sealed.length);
		System.arraycopy(sealed, 0, all, iv.length, sealed.length);
		return Base64.encodeToString(all, Base64.NO_WRAP);
	}

	static String open(String value) throws GeneralSecurityException, IOException {
		byte[] all = Base64.decode(value, Base64.NO_WRAP);
		Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
		cipher.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, all, 0, 12));
		return new String(cipher.doFinal(all, 12, all.length - 12), "UTF-8");
	}

	private static File file(Context context, String name) {
		// Names stay inside the private folder: no separators, not "." or "..".
		if (!name.matches("[^/\\\\\\x00]{1,100}") || name.equals(".") || name.equals("..")) {
			throw new IllegalArgumentException("bad file name");
		}
		File folder = new File(context.getFilesDir(), "workspace");
		folder.mkdirs();
		return new File(folder, name);
	}

	static boolean exists(Context context, String name) {
		return file(context, name).exists();
	}

	static List<String> list(Context context) {
		File folder = new File(context.getFilesDir(), "workspace");
		String[] names = folder.list();
		List<String> result = new ArrayList<String>(names == null ? new ArrayList<String>() : Arrays.asList(names));
		Collections.sort(result);
		return result;
	}

	static String read(Context context, String name) throws GeneralSecurityException, IOException {
		File source = file(context, name);
		byte[] bytes = new byte[(int) source.length()];
		FileInputStream in = new FileInputStream(source);
		try {
			int at = 0;
			while (at < bytes.length) {
				int count = in.read(bytes, at, bytes.length - at);
				if (count < 0) break;
				at += count;
			}
		} finally {
			in.close();
		}
		return open(new String(bytes, "US-ASCII"));
	}

	static void write(Context context, String name, String text) throws GeneralSecurityException, IOException {
		FileOutputStream out = new FileOutputStream(file(context, name));
		try {
			out.write(seal(text).getBytes("US-ASCII"));
		} finally {
			out.close();
		}
	}
}

package com.nour.ai;

import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.URL;
import java.security.MessageDigest;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Scanner;

import javax.net.ssl.HostnameVerifier;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSession;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** The paired computer: HTTPS that accepts only the certificate named in the pairing line. No Android classes here. */
final class Link {
	interface Approver {
		boolean approve(String question) throws InterruptedException;
	}

	final String host, token, fingerprint;
	final int port;

	private Link(String host, int port, String token, String fingerprint) {
		this.host = host;
		this.port = port;
		this.token = token;
		this.fingerprint = fingerprint;
	}

	/** nour://HOST:PORT#token=...&fp=SHA256, as printed by the computer. */
	static Link parse(String line) {
		URI uri = URI.create(line.trim());
		String token = "", fingerprint = "";
		for (String part : String.valueOf(uri.getRawFragment()).split("&")) {
			if (part.startsWith("token=")) token = part.substring(6);
			if (part.startsWith("fp=")) fingerprint = part.substring(3).toLowerCase(java.util.Locale.ROOT);
		}
		if (!"nour".equals(uri.getScheme()) || uri.getHost() == null || uri.getPort() < 1
			|| !token.matches("[A-Za-z0-9_-]{20,}") || !fingerprint.matches("[0-9a-f]{64}")) {
			throw new IllegalArgumentException("not a NOUR pairing line");
		}
		return new Link(uri.getHost(), uri.getPort(), token, fingerprint);
	}

	private HttpsURLConnection open(String path) throws Exception {
		TrustManager pin = new X509TrustManager() {
			public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException {
				throw new CertificateException("not used");
			}

			public void checkServerTrusted(X509Certificate[] chain, String type) throws CertificateException {
				try {
					StringBuilder hex = new StringBuilder();
					for (byte b : MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded())) {
						hex.append(String.format("%02x", b & 0xff));
					}
					if (!hex.toString().equals(fingerprint)) throw new CertificateException("this is not the paired computer");
				} catch (java.security.NoSuchAlgorithmException e) {
					throw new CertificateException(e);
				}
			}

			public X509Certificate[] getAcceptedIssuers() {
				return new X509Certificate[0];
			}
		};
		SSLContext context = SSLContext.getInstance("TLS");
		context.init(null, new TrustManager[] {pin}, null);
		HttpsURLConnection http = (HttpsURLConnection) new URL("https", host, port, path).openConnection();
		http.setSSLSocketFactory(context.getSocketFactory());
		// The exact certificate is pinned above, so the address it is reached at does not matter.
		http.setHostnameVerifier(new HostnameVerifier() {
			public boolean verify(String name, SSLSession session) {
				return true;
			}
		});
		http.setInstanceFollowRedirects(false);
		http.setRequestProperty("Authorization", "Bearer " + token);
		http.setConnectTimeout(10000);
		http.setReadTimeout(600000);
		return http;
	}

	/** Returns the reply text; throws with the computer's error message when the status is not 200. */
	String request(String path, String body) throws Exception {
		HttpsURLConnection http = open(path);
		try {
			if (body != null) {
				http.setDoOutput(true);
				http.setRequestProperty("Content-Type", "application/json");
				OutputStream out = http.getOutputStream();
				out.write(body.getBytes("UTF-8"));
				out.close();
			}
			int code = http.getResponseCode();
			InputStream in = code < 400 ? http.getInputStream() : http.getErrorStream();
			String text = "";
			if (in != null) {
				Scanner scanner = new Scanner(in, "UTF-8").useDelimiter("\\A");
				if (scanner.hasNext()) text = scanner.next();
				in.close();
			}
			if (code != 200) throw new IOException("computer HTTP " + code + " " + text);
			return text;
		} finally {
			http.disconnect();
		}
	}

	private JSONObject agent(String name, JSONObject body) throws Exception {
		return new JSONObject(request("/agent/" + name, body == null ? null : body.toString()));
	}

	/**
	 * Runs a task on the computer's agent team. Every action the computer wants approved is asked on the phone.
	 * Returns "done: report" or "failed: reason".
	 */
	String delegate(String task, Approver approver) throws Exception {
		JSONObject state = agent("start", new JSONObject().put("goal", task));
		String following = state.optString("goal");
		int asked = 0;
		try {
			for (int second = 0; second < 1200; second++) {
				if (!state.optString("goal").equals(following)) return "failed: the computer started another task";
				String status = state.optString("status");
				if (!status.equals("running") && !status.equals("waiting")) {
					return (status.equals("done") ? "done: " : "failed: ") + state.optString("answer");
				}
				JSONObject pending = state.optJSONObject("pending");
				if (pending != null && pending.optInt("id") != asked) {
					asked = pending.optInt("id");
					String target = pending.optString("target");
					boolean allow = approver.approve("الحاسوب بغا يدير: " + pending.optString("tool")
						+ (target.isEmpty() ? "" : " — " + target) + "\n" + pending.opt("args"));
					try {
						agent("decide", new JSONObject().put("id", asked).put("allow", allow));
					} catch (IOException alreadyAnswered) {
						if (!alreadyAnswered.getMessage().startsWith("computer HTTP 409")) throw alreadyAnswered;
					}
				}
				Thread.sleep(1000);
				state = agent("state", null);
			}
			agent("cancel", new JSONObject());
			return "failed: the computer did not finish in time";
		} catch (InterruptedException stopped) {
			agent("cancel", new JSONObject());
			throw stopped;
		}
	}
}

package com.nour.ai;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.ArrayAdapter;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageButton;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Locale;
import java.util.Scanner;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The chat screen: a dark, empty page with the menu on top and one composer at the bottom. */
public class MainActivity extends Activity {
	private static final String LOCAL = "http://127.0.0.1:8080";
	private static final String[] LANGUAGES = {"ar-MA", "ar-SA", "fr-FR", "en-US"};
	private static final String[] LANGUAGE_NAMES = {"الدارجة", "العربية", "Français", "English"};
	private static final String[] MODE_NAMES = {"بسيط · على الجهاز", "Cloud", "Cloud + بسيط"};
	private static final String WAITING = "NOUR كيجاوبك…";

	private static final int BACKGROUND = Color.rgb(22, 22, 22);
	private static final int SURFACE = Color.rgb(34, 34, 32);
	private static final int RAISED = Color.rgb(48, 48, 46);
	private static final int BORDER = Color.rgb(58, 58, 55);
	private static final int INK = Color.rgb(236, 235, 230);
	private static final int MUTED = Color.rgb(150, 148, 140);

	/** The task answer travels inside the process, so no other app can put text in the chat with an intent. */
	static volatile String taskResult;

	private EditText input;
	private ImageButton action;
	private LinearLayout messages;
	private ScrollView scroll;
	private TextView status, welcome, taskChip, waiting;
	private int mode;
	private String localServer = LOCAL, cloudServer = "", language = "ar-MA";
	private boolean computerModel, speakReplies, taskMode, busy;
	private String attachmentText = "", attachmentName = "";
	private JSONArray history = new JSONArray();
	private Link pairedLink;
	private TextToSpeech tts;
	/** Goes up when a reply is no longer wanted (stop, new chat), so a late answer is dropped. */
	private int turn;
	private final ExecutorService engine = Executors.newSingleThreadExecutor();
	private volatile boolean nativeReady, nativeLoading, destroyed;

	private int dp(int n) {
		return (int) (n * getResources().getDisplayMetrics().density + .5f);
	}

	@Override public void onCreate(Bundle state) {
		super.onCreate(state);
		SharedPreferences p = getPreferences(0);
		localServer = p.getString("server", LOCAL);
		cloudServer = p.getString("cloudServer", "");
		language = p.getString("language", "ar-MA");
		computerModel = p.getBoolean("computerModel", false);
		speakReplies = p.getBoolean("speakReplies", false);
		mode = p.getInt("uiMode", 0);
		pairedLink = link();
		build();
		tts = new TextToSpeech(this, result -> {
			if (result == TextToSpeech.SUCCESS) tts.setLanguage(Locale.forLanguageTag(language));
		});
		restoreHistory();
		loadDownloadedModel();
		handleIntent(getIntent());
	}

	private static GradientDrawable rounded(int color, int radius) {
		GradientDrawable shape = new GradientDrawable();
		shape.setColor(color);
		shape.setCornerRadius(radius);
		return shape;
	}

	private TextView text(String value, int size, int color) {
		TextView view = new TextView(this);
		view.setText(value);
		view.setTextSize(size);
		view.setTextColor(color);
		return view;
	}

	private ImageButton iconButton(int icon, int color, String description, int background) {
		ImageButton button = new ImageButton(this);
		button.setImageDrawable(new Icon(icon, color));
		button.setScaleType(ImageButton.ScaleType.FIT_CENTER);
		button.setPadding(dp(11), dp(11), dp(11), dp(11));
		button.setBackground(rounded(background, dp(30)));
		button.setContentDescription(description);
		return button;
	}

	private void build() {
		getWindow().setStatusBarColor(BACKGROUND);
		getWindow().setNavigationBarColor(BACKGROUND);
		LinearLayout root = new LinearLayout(this);
		root.setOrientation(LinearLayout.VERTICAL);
		root.setBackgroundColor(BACKGROUND);
		root.setPadding(dp(10), dp(8), dp(10), dp(10));
		root.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);

		LinearLayout header = new LinearLayout(this);
		header.setGravity(Gravity.CENTER_VERTICAL);
		ImageButton menu = iconButton(Icon.MENU, INK, "القائمة", Color.TRANSPARENT);
		menu.setOnClickListener(v -> showSidebar());
		header.addView(menu, new LinearLayout.LayoutParams(dp(46), dp(46)));
		status = text("", 11, MUTED);
		status.setGravity(Gravity.CENTER);
		status.setMaxLines(2);
		header.addView(status, new LinearLayout.LayoutParams(0, -2, 1));
		ImageButton fresh = iconButton(Icon.NEW_CHAT, INK, "محادثة جديدة", Color.TRANSPARENT);
		fresh.setOnClickListener(v -> newChat());
		header.addView(fresh, new LinearLayout.LayoutParams(dp(46), dp(46)));
		root.addView(header);

		scroll = new ScrollView(this);
		scroll.setFillViewport(true);
		messages = new LinearLayout(this);
		messages.setOrientation(LinearLayout.VERTICAL);
		messages.setPadding(dp(6), dp(10), dp(6), dp(10));
		welcome = text("كيف نقدر نعاونك؟", 22, MUTED);
		welcome.setGravity(Gravity.CENTER);
		messages.addView(welcome, new LinearLayout.LayoutParams(-1, 0, 1));
		scroll.addView(messages);
		root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

		taskChip = text("● وضع المهام مفعّل · اضغط لإيقافه", 12, Color.rgb(240, 180, 120));
		taskChip.setPadding(dp(14), dp(6), dp(14), dp(6));
		taskChip.setBackground(rounded(SURFACE, dp(16)));
		taskChip.setVisibility(View.GONE);
		taskChip.setOnClickListener(v -> setTaskMode(false));
		LinearLayout.LayoutParams chip = new LinearLayout.LayoutParams(-2, -2);
		chip.gravity = Gravity.CENTER_HORIZONTAL;
		chip.bottomMargin = dp(6);
		root.addView(taskChip, chip);

		LinearLayout composer = new LinearLayout(this);
		composer.setGravity(Gravity.BOTTOM);
		composer.setPadding(dp(8), dp(8), dp(8), dp(8));
		GradientDrawable box = rounded(SURFACE, dp(30));
		box.setStroke(dp(1), BORDER);
		composer.setBackground(box);
		ImageButton more = iconButton(Icon.PLUS, INK, "المزيد", RAISED);
		more.setOnClickListener(v -> showMore());
		composer.addView(more, new LinearLayout.LayoutParams(dp(46), dp(46)));
		input = new EditText(this);
		input.setHint("راسل NOUR");
		input.setHintTextColor(MUTED);
		input.setTextColor(INK);
		input.setTextSize(17);
		input.setMaxLines(6);
		input.setMinHeight(dp(46));
		input.setGravity(Gravity.CENTER_VERTICAL);
		input.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);
		input.setBackgroundColor(Color.TRANSPARENT);
		input.setPadding(dp(12), dp(8), dp(12), dp(8));
		input.addTextChangedListener(new TextWatcher() {
			@Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
			@Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
			@Override public void afterTextChanged(Editable s) {
				updateAction();
			}
		});
		composer.addView(input, new LinearLayout.LayoutParams(0, -2, 1));
		action = iconButton(Icon.WAVE, Color.BLACK, "التحدث", Color.WHITE);
		action.setOnClickListener(v -> {
			if (hasDraft() && !busy) sendTask();
			else if (busy) stop();
			else listen();
		});
		composer.addView(action, new LinearLayout.LayoutParams(dp(46), dp(46)));
		root.addView(composer);
		setContentView(root);
		updateStatus();
	}

	private boolean hasDraft() {
		return input.getText().toString().trim().length() > 0 || !attachmentText.isEmpty();
	}

	/** One round button: speak when there is nothing to send, send when there is, stop while NOUR works. */
	private void updateAction() {
		int icon = busy ? Icon.STOP : hasDraft() ? Icon.SEND : Icon.WAVE;
		action.setImageDrawable(new Icon(icon, Color.BLACK));
		action.setContentDescription(busy ? "إيقاف" : hasDraft() ? "إرسال" : "التحدث");
	}

	private void setBusy(boolean value) {
		busy = value;
		updateAction();
	}

	private void updateStatus() {
		String label = MODE_NAMES[mode];
		if (mode != 0 && cloudServer.isEmpty()) label += " · غير مهيأ";
		if (mode == 0 && nativeReady) label = "Qwen داخل الهاتف · بلا خادم";
		status.setText(label);
	}

	private void setMode(int value) {
		mode = Math.max(0, Math.min(2, value));
		getPreferences(0).edit().putInt("uiMode", mode).apply();
		updateStatus();
	}

	private void setTaskMode(boolean on) {
		taskMode = on;
		taskChip.setVisibility(on ? View.VISIBLE : View.GONE);
	}

	// Menus.

	private LinearLayout panel() {
		LinearLayout panel = new LinearLayout(this);
		panel.setOrientation(LinearLayout.VERTICAL);
		panel.setPadding(dp(14), dp(20), dp(14), dp(16));
		return panel;
	}

	private void addItem(LinearLayout panel, Dialog dialog, String label, Runnable run) {
		TextView item = text(label, 16, INK);
		item.setGravity(Gravity.CENTER_VERTICAL);
		item.setPadding(dp(12), dp(13), dp(12), dp(13));
		item.setOnClickListener(v -> {
			dialog.dismiss();
			run.run();
		});
		panel.addView(item, new LinearLayout.LayoutParams(-1, -2));
	}

	private void showAt(Dialog dialog, LinearLayout content, int gravity, int width, int height) {
		dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
		ScrollView holder = new ScrollView(this);
		holder.addView(content);
		dialog.setContentView(holder);
		Window window = dialog.getWindow();
		window.setBackgroundDrawable(rounded(SURFACE, gravity == Gravity.BOTTOM ? dp(24) : 0));
		window.setGravity(gravity);
		window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
		dialog.show();
		window.setLayout(width, height);
	}

	private void showSidebar() {
		Dialog drawer = new Dialog(this);
		LinearLayout panel = panel();
		TextView heading = text("NOUR AI", 24, INK);
		heading.setPadding(dp(12), dp(8), 0, dp(18));
		panel.addView(heading);
		addItem(panel, drawer, "محادثة جديدة", this::newChat);
		addItem(panel, drawer, "الإعدادات", this::settings);
		addItem(panel, drawer, "حالة الاتصال", this::showConnection);
		if (NativeEngine.isAvailable() && !nativeReady && !nativeLoading)
			addItem(panel, drawer, "تنزيل نموذج الهاتف", this::askToDownloadModel);
		TextView title = text("أوضاع التشغيل", 12, MUTED);
		title.setPadding(dp(12), dp(20), 0, dp(4));
		panel.addView(title);
		for (int i = 0; i < MODE_NAMES.length; i++) {
			int n = i;
			addItem(panel, drawer, (mode == i ? "● " : "○ ") + MODE_NAMES[i], () -> setMode(n));
		}
		TextView note = text(history.length() + " رسالة محفوظة ومشفرة\nNOUR قد يخطئ؛ راجع المعلومات المهمة.", 11, MUTED);
		note.setPadding(dp(12), dp(24), 0, 0);
		panel.addView(note);
		showAt(drawer, panel, Gravity.LEFT, dp(300), -1);
	}

	private void showMore() {
		Dialog sheet = new Dialog(this);
		LinearLayout panel = panel();
		addItem(panel, sheet, taskMode ? "إيقاف وضع المهام" : "تفعيل وضع المهام", () -> setTaskMode(!taskMode));
		addItem(panel, sheet, "إرفاق ملف نصي", this::pickAttachment);
		addItem(panel, sheet, "الإملاء الصوتي", this::listen);
		addItem(panel, sheet, "قراءة الردود بصوت: " + (speakReplies ? "نعم" : "لا"), () -> {
			speakReplies = !speakReplies;
			getPreferences(0).edit().putBoolean("speakReplies", speakReplies).apply();
		});
		addItem(panel, sheet, "اللغة: " + LANGUAGE_NAMES[languageIndex()], () -> {
			language = LANGUAGES[(languageIndex() + 1) % LANGUAGES.length];
			getPreferences(0).edit().putString("language", language).apply();
			showMore();
		});
		showAt(sheet, panel, Gravity.BOTTOM, -1, -2);
	}

	private int languageIndex() {
		for (int i = 0; i < LANGUAGES.length; i++) if (LANGUAGES[i].equals(language)) return i;
		return 0;
	}

	private void showConnection() {
		String cloud = cloudServer.isEmpty() ? "Cloud: غير مهيأ" : "Cloud: " + cloudServer;
		String phone = nativeReady ? "نموذج الهاتف: جاهز" : NativeEngine.isAvailable() ? "نموذج الهاتف: ما تنزلش" : "نموذج الهاتف: غير متاح فهاد النسخة";
		new AlertDialog.Builder(this).setTitle("حالة NOUR AI")
			.setMessage(phone + "\nالخادم المحلي: " + localServer + "\n" + cloud + "\n\nظهور العنوان لا يعني أن النموذج شغال؛ الاتصال كيتأكد عند إرسال رسالة.")
			.setPositiveButton("حسناً", null).show();
	}

	// The conversation.

	private TextView show(String value, boolean user) {
		welcome.setVisibility(View.GONE);
		TextView bubble = text(value, 16, INK);
		bubble.setLineSpacing(dp(4), 1f);
		bubble.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);
		bubble.setTextIsSelectable(true);
		bubble.setContentDescription(user ? "رسالتك" : "رد NOUR");
		LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(user ? -2 : -1, -2);
		params.setMargins(0, dp(6), 0, dp(6));
		if (user) {
			bubble.setBackground(rounded(RAISED, dp(20)));
			bubble.setPadding(dp(16), dp(10), dp(16), dp(10));
			bubble.setMaxWidth((int) (getResources().getDisplayMetrics().widthPixels * .82));
			params.gravity = Gravity.RIGHT;
		} else {
			bubble.setPadding(dp(4), dp(6), dp(4), dp(6));
		}
		messages.addView(bubble, params);
		scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
		return bubble;
	}

	private void addMessage(String value, boolean user) {
		show(value, user);
		try {
			history.put(new JSONObject().put("u", user).put("t", value));
			while (history.length() > 1 && history.toString().length() > 24000) history.remove(0);
			getPreferences(0).edit().putString("history", Vault.seal(history.toString())).apply();
		} catch (Exception e) {
			toast("تعذر حفظ المحادثة: " + e.getMessage());
		}
	}

	private void restoreHistory() {
		// An unfinished build of this screen kept the conversation in plain text; it must not stay on disk.
		getPreferences(0).edit().remove("chatHistory").apply();
		String saved = getPreferences(0).getString("history", "");
		if (saved.isEmpty()) return;
		try {
			history = new JSONArray(Vault.open(saved));
			for (int i = 0; i < history.length(); i++) {
				JSONObject line = history.getJSONObject(i);
				show(line.getString("t"), line.getBoolean("u"));
			}
		} catch (Exception e) {
			history = new JSONArray();
		}
	}

	private void newChat() {
		stop();
		history = new JSONArray();
		getPreferences(0).edit().remove("history").apply();
		messages.removeViews(1, messages.getChildCount() - 1);
		welcome.setVisibility(View.VISIBLE);
		attachmentText = "";
		attachmentName = "";
		input.setText("");
		input.setHint("راسل NOUR");
	}

	private void stop() {
		turn++;
		if (waiting != null) messages.removeView(waiting);
		waiting = null;
		if (NourService.instance != null) NourService.instance.cancelFromUi();
		setBusy(false);
	}

	private void sendTask() {
		String typed = input.getText().toString().trim();
		String task = typed;
		if (!attachmentText.isEmpty())
			task = (typed.isEmpty() ? "حلل الملف المرفق وأجب عن محتواه." : typed) + "\n\n[الملف المرفق: " + attachmentName + "]\n" + attachmentText;
		if (task.isEmpty()) return;
		String cloud = cloudServer.trim();
		boolean useCloud = mode == 1 || (mode == 2 && !cloud.isEmpty());
		if (useCloud && !cloud.startsWith("https://")) {
			toast("دخل عنوان Cloud آمن (HTTPS) من الإعدادات أولاً.");
			settings();
			return;
		}
		if (taskMode && NourService.instance == null) {
			toast("باش يتحكم NOUR فالهاتف، فعّل خدمة الوصول: الإعدادات ← إعدادات الوصول.");
			settings();
			return;
		}
		String endpoint = useCloud ? cloud : localServer;
		addMessage(typed + (attachmentName.isEmpty() ? "" : "\n📎 " + attachmentName), true);
		attachmentText = "";
		attachmentName = "";
		input.setHint("راسل NOUR");
		input.setText("");
		setBusy(true);
		if (taskMode) {
			waiting = show("بدأت المهمة. غادي نطلب موافقتك قبل كل إجراء تحكّم.", false);
			NourService.instance.start(task, endpoint, language, pairedLink, computerModel && pairedLink != null);
			return;
		}
		waiting = show(WAITING, false);
		if (!useCloud && nativeReady) generateOnPhone(task, turn);
		else chat(task, endpoint, mode == 2 && useCloud ? localServer : null, turn);
	}

	private void answer(String result, int forTurn) {
		runOnUiThread(() -> {
			if (destroyed || forTurn != turn) return;
			if (waiting != null) messages.removeView(waiting);
			waiting = null;
			addMessage(result, false);
			setBusy(false);
			speak(result);
		});
	}

	private void speak(String value) {
		if (!speakReplies || tts == null) return;
		tts.setLanguage(Locale.forLanguageTag(language));
		tts.speak(value, TextToSpeech.QUEUE_FLUSH, null, "nour-reply");
	}

	// The model inside the phone (llama.cpp through JNI). It answers chat; tasks need a server or a computer.

	private void loadDownloadedModel() {
		if (NativeEngine.isAvailable() && ModelManager.modelFile(this).isFile()) prepareModel();
		else if (NativeEngine.isAvailable() && mode == 0 && !getPreferences(0).getBoolean("askedModel", false)) askToDownloadModel();
	}

	private void askToDownloadModel() {
		getPreferences(0).edit().putBoolean("askedModel", true).apply();
		new AlertDialog.Builder(this).setTitle("تنزيل نموذج الهاتف؟")
			.setMessage("حوالي 490 MB مرة وحدة، ومن بعد المحادثة كتخدم بلا إنترنت. يستحسن تستعمل Wi-Fi.")
			.setPositiveButton("تنزيل", (d, w) -> prepareModel()).setNegativeButton("ماشي دابا", null).show();
	}

	private void prepareModel() {
		if (nativeReady || nativeLoading) return;
		nativeLoading = true;
		status.setText("كيجهّز NOUR AI…");
		engine.execute(() -> {
			try {
				File model = ModelManager.download(this, (done, total) -> {
					int percent = (int) (done * 100L / Math.max(1L, total));
					runOnUiThread(() -> status.setText("تنزيل النموذج " + percent + "%"));
				});
				ActivityManager manager = (ActivityManager) getSystemService(ACTIVITY_SERVICE);
				ActivityManager.MemoryInfo memory = new ActivityManager.MemoryInfo();
				manager.getMemoryInfo(memory);
				if (memory.totalMem < 2L * 1024 * 1024 * 1024 || memory.availMem < 700L * 1024 * 1024)
					throw new IOException("الذاكرة المتاحة ما كافياش لتشغيل النموذج بأمان.");
				int threads = Math.max(2, Math.min(4, Runtime.getRuntime().availableProcessors()));
				if (!NativeEngine.loadModel(model.getAbsolutePath(), 2048, threads))
					throw new IOException("تعذر تحميل النموذج داخل المحرك.");
				nativeReady = true;
				runOnUiThread(this::updateStatus);
			} catch (Exception e) {
				String detail = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
				runOnUiThread(() -> status.setText("تعذر تجهيز النموذج: " + detail));
			} finally {
				nativeLoading = false;
			}
		});
	}

	private void generateOnPhone(String prompt, int forTurn) {
		engine.execute(() -> {
			String result;
			try {
				result = NativeEngine.generate(prompt, 600).trim();
				if (result.isEmpty()) result = "النموذج لم يرجع جواباً.";
			} catch (Exception e) {
				result = "وقع خطأ أثناء التوليد المحلي: " + e.getMessage();
			}
			answer(result, forTurn);
		});
	}

	// Chat with a model server (on this phone, or a cloud address over HTTPS).

	/** Greetings work without any model; everything else needs a real one. */
	private static String offlineReply(String prompt) {
		String p = prompt.trim().toLowerCase(Locale.ROOT);
		if (p.contains("السلام عليكم") || p.equals("سلام") || p.startsWith("سلام "))
			return "وعليكم السلام ورحمة الله! أنا NOUR AI. باش نجاوب على الأسئلة خاص نموذج خدام: نزّل نموذج الهاتف أو هيئ خادم.";
		if (p.equals("مرحبا") || p.equals("مرحباً") || p.equals("اهلا") || p.equals("أهلا") || p.equals("أهلاً") || p.equals("hi") || p.equals("hello"))
			return "مرحبا بيك! أنا NOUR AI. النموذج مازال ما متصلش.";
		return null;
	}

	private void chat(String prompt, String server, String fallback, int forTurn) {
		new Thread(() -> {
			String[] endpoints = fallback == null || fallback.equals(server) ? new String[] {server} : new String[] {server, fallback};
			String failure = "";
			for (String endpoint : endpoints) {
				HttpURLConnection http = null;
				try {
					URL base = new URL(endpoint);
					String host = base.getHost();
					if (!host.equals("127.0.0.1") && !host.equals("localhost") && !base.getProtocol().equals("https"))
						throw new IOException("سيرفر خارجي خاصو HTTPS");
					JSONArray conversation = new JSONArray()
						.put(new JSONObject().put("role", "system").put("content",
							"أنت NOUR AI، مساعد ودود ومفيد. أجب مباشرة بلغة المستخدم ولهجته وبنص عادي واضح. لا تدّع تنفيذ أي إجراء على الهاتف أو الحاسوب."))
						.put(new JSONObject().put("role", "user").put("content", prompt));
					JSONObject body = new JSONObject().put("model", "local-model").put("messages", conversation)
						.put("temperature", 0).put("max_tokens", 600);
					// A local reasoning model (Qwen3.5) would spend every token thinking and reply with nothing.
					// Cloud services may reject the extra field, so only this phone's server gets it.
					if (!base.getProtocol().equals("https"))
						body.put("chat_template_kwargs", new JSONObject().put("enable_thinking", false));
					http = (HttpURLConnection) new URL(endpoint + "/v1/chat/completions").openConnection();
					http.setConnectTimeout(10000);
					http.setReadTimeout(180000);
					http.setDoOutput(true);
					http.setRequestProperty("Content-Type", "application/json");
					try (OutputStream out = http.getOutputStream()) {
						out.write(body.toString().getBytes(StandardCharsets.UTF_8));
					}
					int code = http.getResponseCode();
					String raw = "";
					InputStream in = code == 200 ? http.getInputStream() : http.getErrorStream();
					if (in != null) {
						try (Scanner scanner = new Scanner(in, "UTF-8").useDelimiter("\\A")) {
							if (scanner.hasNext()) raw = scanner.next();
						}
					}
					if (code != 200) throw new IOException("HTTP " + code + ": " + raw);
					String content = new JSONObject(raw).getJSONArray("choices").getJSONObject(0)
						.getJSONObject("message").optString("content", "").trim();
					// A plain text reply, or the older {"answer": "..."} form.
					if (content.startsWith("{")) {
						try {
							content = new JSONObject(content).optString("answer", content).trim();
						} catch (JSONException plainText) {
							// Not JSON after all: show it as it is.
						}
					}
					if (content.isEmpty()) throw new IOException("النموذج رجّع جواباً فارغاً");
					answer(content, forTurn);
					return;
				} catch (Exception e) {
					failure = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
				} finally {
					if (http != null) http.disconnect();
				}
			}
			String greeting = offlineReply(prompt);
			answer(greeting != null ? greeting
				: "ما قدرتش نوصل للنموذج. نزّل نموذج الهاتف من القائمة، أو شغّل خادم على " + server + "، أو دخل عنوان Cloud فالإعدادات. التفاصيل: " + failure, forTurn);
		}).start();
	}

	// Settings, pairing, attachments and voice.

	private void settings() {
		LinearLayout box = new LinearLayout(this);
		box.setOrientation(LinearLayout.VERTICAL);
		box.setPadding(dp(16), dp(6), dp(16), 0);
		EditText local = field("عنوان النموذج المحلي", localServer);
		box.addView(local);
		EditText cloud = field("عنوان Cloud الآمن (HTTPS)", cloudServer);
		box.addView(cloud);
		Spinner lang = new Spinner(this);
		lang.setAdapter(new ArrayAdapter<String>(this, android.R.layout.simple_spinner_dropdown_item, LANGUAGE_NAMES));
		lang.setSelection(languageIndex());
		box.addView(lang);
		EditText pairing = field("nour://... لربط الحاسوب", "");
		pairing.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
		box.addView(pairing);
		CheckBox computer = new CheckBox(this);
		computer.setText("استعمل نموذج الحاسوب المربوط");
		computer.setChecked(computerModel);
		box.addView(computer);
		TextView linked = text(pairedLink == null ? "ما كاين حتى حاسوب مربوط" : "الحاسوب مربوط: " + pairedLink.host + ":" + pairedLink.port, 13, MUTED);
		box.addView(linked);
		ScrollView holder = new ScrollView(this);
		holder.addView(box);
		new AlertDialog.Builder(this).setTitle("إعدادات NOUR AI").setView(holder)
			.setPositiveButton("حفظ", (d, w) -> {
				localServer = local.getText().toString().trim();
				cloudServer = cloud.getText().toString().trim();
				language = LANGUAGES[lang.getSelectedItemPosition()];
				computerModel = computer.isChecked();
				getPreferences(0).edit().putString("server", localServer).putString("cloudServer", cloudServer)
					.putString("language", language).putBoolean("computerModel", computerModel).apply();
				String line = pairing.getText().toString().trim();
				if (!line.isEmpty()) pair(line);
				updateStatus();
			})
			.setNeutralButton("إعدادات الوصول", (d, w) -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)))
			.setNegativeButton("إغلاق", null).show();
	}

	private EditText field(String hint, String value) {
		EditText field = new EditText(this);
		field.setSingleLine(true);
		field.setHint(hint);
		field.setText(value);
		return field;
	}

	private void toast(String value) {
		Toast.makeText(this, value, Toast.LENGTH_LONG).show();
	}

	private void pair(String line) {
		try {
			Link.parse(line);
			getPreferences(0).edit().putString("link", Vault.seal(line.trim())).apply();
			pairedLink = link();
			toast("تم ربط الحاسوب");
		} catch (Exception e) {
			toast("تعذر الربط: " + e.getMessage());
		}
	}

	private Link link() {
		String saved = getPreferences(0).getString("link", "");
		if (saved.isEmpty()) return null;
		try {
			return Link.parse(Vault.open(saved));
		} catch (Exception e) {
			return null;
		}
	}

	private void openedByLink(Intent intent) {
		if (intent.getData() == null || !"nour".equals(intent.getData().getScheme())) return;
		String line = intent.getDataString();
		intent.setData(null);
		Link offered;
		try {
			offered = Link.parse(line);
		} catch (Exception e) {
			return;
		}
		new AlertDialog.Builder(this).setTitle("ربط NOUR AI بحاسوب؟")
			.setMessage(offered.host + ":" + offered.port + "\nوافق غير إلا كان هادا حاسوبك وبديتي الربط بيدك.")
			.setPositiveButton("ربط", (d, w) -> pair(line)).setNegativeButton("لا", null).show();
	}

	private void handleIntent(Intent intent) {
		if (intent == null) return;
		String result = taskResult;
		if (result != null) {
			taskResult = null;
			if (waiting != null) messages.removeView(waiting);
			waiting = null;
			addMessage(result, false);
			setBusy(false);
			if (speakReplies && tts != null) tts.speak(result, TextToSpeech.QUEUE_FLUSH, null, "nour-task-result");
		}
		openedByLink(intent);
	}

	@Override protected void onNewIntent(Intent intent) {
		super.onNewIntent(intent);
		setIntent(intent);
		handleIntent(intent);
	}

	private void pickAttachment() {
		Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT);
		pick.addCategory(Intent.CATEGORY_OPENABLE);
		pick.setType("*/*");
		pick.putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"text/plain", "text/markdown", "text/csv", "application/json", "text/x-python", "text/html", "application/xml"});
		startActivityForResult(pick, 2);
	}

	private void readAttachment(Uri uri) {
		try {
			String name = "ملف مرفق";
			try (Cursor cursor = getContentResolver().query(uri, null, null, null, null)) {
				if (cursor != null && cursor.moveToFirst()) {
					int index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
					if (index >= 0) name = cursor.getString(index);
				}
			}
			ByteArrayOutputStream out = new ByteArrayOutputStream();
			try (InputStream stream = getContentResolver().openInputStream(uri)) {
				byte[] buffer = new byte[8192];
				for (int n; (n = stream.read(buffer)) != -1;) {
					out.write(buffer, 0, n);
					if (out.size() > 1024 * 1024) throw new IOException("الملف أكبر من 1 MB");
				}
			}
			attachmentText = new String(out.toByteArray(), StandardCharsets.UTF_8);
			attachmentName = name;
			input.setHint("📎 " + name);
			updateAction();
		} catch (Exception e) {
			toast("تعذر قراءة الملف: " + e.getMessage());
		}
	}

	private void listen() {
		Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
		intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
		intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, language);
		try {
			startActivityForResult(intent, 1);
		} catch (Exception e) {
			toast("ما كاينش تطبيق للتعرف على الصوت");
		}
	}

	@Override protected void onActivityResult(int request, int code, Intent data) {
		super.onActivityResult(request, code, data);
		if (code != RESULT_OK || data == null) return;
		if (request == 1) {
			ArrayList<String> heard = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
			if (heard != null && !heard.isEmpty()) input.setText(heard.get(0));
		} else if (request == 2 && data.getData() != null) {
			readAttachment(data.getData());
		}
	}

	@Override protected void onDestroy() {
		destroyed = true;
		if (tts != null) {
			tts.stop();
			tts.shutdown();
		}
		engine.shutdown();
		super.onDestroy();
	}
}

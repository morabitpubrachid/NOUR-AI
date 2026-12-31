package com.nour.ai;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;

import java.util.ArrayList;

public class MainActivity extends Activity {
	private static final String[] LANGUAGES = {"ar-MA", "ar-SA", "fr-FR", "en-US"};
	private EditText goal, server, pairing;
	private TextView paired;
	private CheckBox computerModel;
	private Spinner language;

	@Override
	protected void onCreate(Bundle state) {
		super.onCreate(state);
		LinearLayout page = new LinearLayout(this);
		page.setOrientation(LinearLayout.VERTICAL);
		page.setPadding(32, 32, 32, 32);
		text(page, "NOUR AI\n\nالنموذج خاصو يكون خدام فـ Termux. كل ضغطة وكتابة كتحتاج موافقتك.\nالتعرف على الصوت ممكن يصيفط التسجيل لخوادم Google.");
		goal = new EditText(this);
		goal.setHint("شنو بغيتي ندير؟");
		page.addView(goal);
		language = new Spinner(this);
		language.setAdapter(new ArrayAdapter<String>(this, android.R.layout.simple_spinner_dropdown_item, LANGUAGES));
		page.addView(language);
		button(page, "🎤 تكلم", new View.OnClickListener() {
			public void onClick(View v) {
				listen();
			}
		});
		button(page, "ابدا المهمة", new View.OnClickListener() {
			public void onClick(View v) {
				start();
			}
		});
		button(page, "فعّل التحكم (إعدادات الوصول)", new View.OnClickListener() {
			public void onClick(View v) {
				startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
			}
		});
		text(page, "عنوان سيرفر النموذج:");
		server = new EditText(this);
		server.setText(getPreferences(MODE_PRIVATE).getString("server", "http://127.0.0.1:8080"));
		page.addView(server);
		text(page, "الربط بالحاسوب (شغّلو بـ NOUR_LAN=1 ولصق سطر nour://):");
		pairing = new EditText(this);
		pairing.setHint("nour://...");
		pairing.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
		page.addView(pairing);
		button(page, "ربط الحاسوب", new View.OnClickListener() {
			public void onClick(View v) {
				pair(pairing.getText().toString());
			}
		});
		button(page, "حيد الربط", new View.OnClickListener() {
			public void onClick(View v) {
				getPreferences(MODE_PRIVATE).edit().remove("link").remove("computerModel").apply();
				computerModel.setChecked(false);
				showPairing();
			}
		});
		paired = new TextView(this);
		page.addView(paired);
		computerModel = new CheckBox(this);
		computerModel.setText("استعمل نموذج الحاسوب (أقوى)");
		computerModel.setChecked(getPreferences(MODE_PRIVATE).getBoolean("computerModel", false));
		page.addView(computerModel);
		showPairing();
		ScrollView scroll = new ScrollView(this);
		scroll.addView(page);
		setContentView(scroll);
		openedByLink(getIntent());
	}

	@Override
	protected void onNewIntent(Intent intent) {
		super.onNewIntent(intent);
		openedByLink(intent);
	}

	/** Any web page can open a nour:// link, so pairing from a link always asks first. */
	private void openedByLink(Intent intent) {
		if (intent == null || intent.getData() == null || !"nour".equals(intent.getData().getScheme())) return;
		final String line = intent.getDataString();
		intent.setData(null);
		final Link link;
		try {
			link = Link.parse(line);
		} catch (IllegalArgumentException e) {
			return;
		}
		new AlertDialog.Builder(this)
			.setTitle("ربط NOUR AI بحاسوب؟")
			.setMessage(link.host + ":" + link.port + "\nوافق غير إلا كان هادا حاسوبك وبديتي الربط بيدك. "
				+ "هاد الحاسوب يقدر يشوف صور الشاشة إلا استعملتي النموذج ديالو.")
			.setPositiveButton("ربط", new DialogInterface.OnClickListener() {
				public void onClick(DialogInterface dialog, int which) {
					pair(line);
				}
			})
			.setNegativeButton("لا", null)
			.show();
	}

	private void pair(String line) {
		try {
			Link.parse(line);
			getPreferences(MODE_PRIVATE).edit().putString("link", Vault.seal(line.trim())).apply();
			pairing.setText("");
		} catch (IllegalArgumentException e) {
			pairing.setError("سطر الربط ماشي صحيح");
		} catch (Exception e) {
			pairing.setError("تعذر حفظ الربط: " + e.getMessage());
		}
		showPairing();
	}

	private Link link() {
		String stored = getPreferences(MODE_PRIVATE).getString("link", "");
		if (stored.isEmpty()) return null;
		try {
			return Link.parse(Vault.open(stored));
		} catch (Exception e) {
			return null;
		}
	}

	private void showPairing() {
		Link link = link();
		paired.setText(link == null ? "ما كاين حتى حاسوب مربوط" : "مربوط مع " + link.host + ":" + link.port);
	}

	private void text(LinearLayout page, String value) {
		TextView view = new TextView(this);
		view.setText(value);
		page.addView(view);
	}

	private void button(LinearLayout page, String label, View.OnClickListener action) {
		Button button = new Button(this);
		button.setText(label);
		button.setOnClickListener(action);
		page.addView(button);
	}

	private void listen() {
		Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
		intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
		intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, (String) language.getSelectedItem());
		try {
			startActivityForResult(intent, 1);
		} catch (android.content.ActivityNotFoundException e) {
			goal.setError("ما كاينش تطبيق للتعرف على الصوت");
		}
	}

	@Override
	protected void onActivityResult(int request, int result, Intent data) {
		if (request != 1 || result != RESULT_OK || data == null) return;
		ArrayList<String> words = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
		if (words != null && !words.isEmpty()) goal.setText(words.get(0));
	}

	private void start() {
		String task = goal.getText().toString().trim();
		String url = server.getText().toString().trim();
		if (task.isEmpty()) return;
		SharedPreferences.Editor saved = getPreferences(MODE_PRIVATE).edit();
		saved.putString("server", url).putBoolean("computerModel", computerModel.isChecked()).apply();
		if (NourService.instance == null) {
			goal.setError("فعّل خدمة NOUR AI فإعدادات الوصول أولاً");
			return;
		}
		NourService.instance.start(task, url, (String) language.getSelectedItem(), link(), computerModel.isChecked());
	}
}

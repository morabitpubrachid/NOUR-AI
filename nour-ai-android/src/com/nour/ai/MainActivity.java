package com.nour.ai;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;

import java.util.ArrayList;

public class MainActivity extends Activity {
	private static final String[] LANGUAGES = {"ar-MA", "ar-SA", "fr-FR", "en-US"};
	private EditText goal, server;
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
		ScrollView scroll = new ScrollView(this);
		scroll.addView(page);
		setContentView(scroll);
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
		saved.putString("server", url).apply();
		if (NourService.instance == null) {
			goal.setError("فعّل خدمة NOUR AI فإعدادات الوصول أولاً");
			return;
		}
		NourService.instance.start(task, url, (String) language.getSelectedItem());
	}
}

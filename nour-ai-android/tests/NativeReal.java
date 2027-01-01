package com.nour.ai;

/** The app's native engine with the real pinned model, on a desktop JVM (CI). This is not a phone. */
public final class NativeReal {
	private static void check(boolean passed, String name, String answer) {
		System.out.println((passed ? "PASS " : "FAIL ") + name + ": " + answer.replace('\n', ' '));
		if (!passed) System.exit(1);
	}

	public static void main(String[] args) {
		check(NativeEngine.isAvailable(), "library_loads", "");
		check(NativeEngine.loadModel(args[0], 2048, 4), "model_loads", NativeEngine.systemInfo());
		String english = NativeEngine.generate("What is the capital of France? Answer in one word.", 20);
		check(english.contains("Paris"), "english_answer", english);
		String arabic = NativeEngine.generate("ما هي عاصمة المغرب؟", 60);
		// A 0.5B model is not reliable on facts; this checks that Arabic survives both directions.
		check(arabic.matches("(?s).*[\\u0600-\\u06FF]{3,}.*"), "arabic_text_round_trip", arabic);
		System.out.println("INFO arabic_answer_names_rabat: " + arabic.contains("الرباط"));
		StringBuilder text = new StringBuilder();
		for (int i = 0; i < 90; i++) text.append("The garden has green trees and small birds. ");
		String summary = NativeEngine.generate(text + "\nWhat is in the garden?", 60);
		check(summary.toLowerCase().matches("(?s).*(tree|bird).*"), "prompt_longer_than_one_batch", summary);
		NativeEngine.releaseModel();
	}
}

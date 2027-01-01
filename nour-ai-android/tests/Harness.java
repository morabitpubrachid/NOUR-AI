package com.nour.ai;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Runs the app's own Link and Team classes on a computer's JVM, for test_java.py. */
public class Harness {
	public static void main(String[] args) throws Exception {
		if (args[0].equals("link")) link(args);
		else if (args[0].equals("chat-context")) chatContext(args);
		else team(args);
	}

	private static void chatContext(String[] args) throws Exception {
		JSONArray history = new JSONArray(args[1]);
		JSONArray messages = ChatContext.buildMessages(history, "شنو النتيجة؟", "ar-MA");
		System.out.println(messages.toString());
	}

	/** link PAIRING allow|deny TASK: a real connection to a running NOUR computer. */
	private static void link(String[] args) throws Exception {
		final boolean allow = args[2].equals("allow");
		System.out.println(Link.parse(args[1]).delegate(args[3], new Link.Approver() {
			public boolean approve(String question) {
				System.out.println("asked: " + question.replace('\n', ' '));
				return allow;
			}
		}));
	}

	/** team paired|alone REPLIES_JSON: scripted model and device, to check how the team routes and judges. */
	private static void team(String[] args) throws Exception {
		final JSONArray replies = new JSONArray(args[2]);
		final List<String> calls = new ArrayList<String>();
		Team.Host host = new Team.Host() {
			private int next;

			public String model(JSONArray messages, JSONObject schema) throws Exception {
				return replies.getJSONObject(next++).toString();
			}

			public String screen() {
				return "app: test\n1. button \"Send\"\n";
			}

			public String act(String tool, JSONObject args) {
				calls.add("act " + tool);
				return args.optBoolean("refuse") ? Team.REFUSED : "done";
			}

			public String computer(String task) {
				calls.add("computer " + task);
				return "done: ok";
			}

			public String memory() {
				return "";
			}

			public void progress(String text) { }
		};
		Team.Result result = new Team(host, args[1].equals("paired")).run("افتح التطبيق");
		System.out.println(new JSONObject().put("ok", result.ok).put("answer", result.answer)
			.put("calls", new JSONArray(Arrays.asList(calls.toArray()))));
	}
}

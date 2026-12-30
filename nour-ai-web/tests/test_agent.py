import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import Task


def script(*calls):
	replies = iter([json.dumps({'tool': t, 'args': a}) for t, a in calls])
	return lambda messages: next(replies)


def start(task):
	thread = threading.Thread(target=task.run, daemon=True)
	thread.start()
	return thread


def wait_pending(task):
	for _ in range(500):
		if task.pending:
			return task.pending
		time.sleep(0.01)
	raise AssertionError(task.state())


def test_new_file_needs_no_approval_and_is_really_written(tmp_path):
	task = Task('g', script(('write_file', {'path': 'a.txt', 'content': 'مرحبا'}), ('finish', {'answer': 'ok'})), tmp_path)
	task.run()
	assert task.status == 'done'
	assert (tmp_path / 'workspace' / 'a.txt').read_text(encoding='utf-8') == 'مرحبا'
	assert 'write_file' in (tmp_path / 'activity.log').read_text(encoding='utf-8')


def test_overwrite_and_commands_wait_and_refusal_is_respected(tmp_path):
	(tmp_path / 'workspace').mkdir()
	(tmp_path / 'workspace' / 'a.txt').write_text('old')
	task = Task('g', script(('write_file', {'path': 'a.txt', 'content': 'new'}), ('run_command', {'command': 'echo hi'}), ('finish', {})), tmp_path)
	thread = start(task)
	first = wait_pending(task)
	assert task.decide(first['id'], False)
	assert not task.decide(first['id'], True)
	second = wait_pending(task)
	assert second['tool'] == 'run_command'
	task.decide(second['id'], True)
	thread.join(5)
	assert (tmp_path / 'workspace' / 'a.txt').read_text() == 'old'
	assert 'hi' in task.steps[1]['result']


def test_cannot_leave_the_workspace(tmp_path):
	task = Task('g', script(('write_file', {'path': '../escape.txt', 'content': 'x'}), ('finish', {})), tmp_path)
	task.run()
	assert not (tmp_path / 'escape.txt').exists()
	assert 'outside the workspace' in task.steps[0]['result']


def test_cancel_while_waiting_runs_nothing(tmp_path):
	task = Task('g', script(('run_command', {'command': 'echo x > ran.txt'})), tmp_path)
	thread = start(task)
	wait_pending(task)
	task.cancel()
	thread.join(5)
	assert task.status == 'cancelled'
	assert not (tmp_path / 'workspace' / 'ran.txt').exists()


def test_repeating_and_garbage_replies_stop(tmp_path):
	task = Task('g', lambda messages: '{"tool": "list_files", "args": {}}', tmp_path)
	task.run()
	assert task.status == 'failed' and len(task.steps) == 2
	task = Task('g', lambda messages: 'no json here', tmp_path)
	task.run()
	assert task.status == 'failed'


def test_memory_reaches_the_next_task(tmp_path):
	task = Task('g', script(('remember', {'fact': 'likes short answers'}), ('finish', {})), tmp_path)
	thread = start(task)
	task.decide(wait_pending(task)['id'], True)
	thread.join(5)
	prompts = []
	Task('h', lambda m: prompts.append(m[0]['content']) or '{"tool": "finish", "args": {}}', tmp_path).run()
	assert 'likes short answers' in prompts[0]

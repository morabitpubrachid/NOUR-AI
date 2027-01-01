import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from agent import Task, check_model_url
from models import pick

from nour_ai_core.task_store import TaskStore


def replies(*items):
	queue = iter(items)
	seen = []

	def model(messages):
		seen.append(messages)
		return json.dumps(next(queue))

	model.seen = seen
	return model


def test_team_hands_each_step_to_its_agent_and_verifies(tmp_path):
	model = replies(
		{'steps': [{'agent': 'files', 'task': 'write'}, {'agent': 'files', 'task': 'list'}]},
		{'tool': 'write_file', 'args': {'path': 'a.txt', 'content': 'x'}},
		{'tool': 'finish', 'args': {'answer': 'written'}},
		{'tool': 'list_files', 'args': {}},
		{'tool': 'finish', 'args': {'answer': 'listed'}},
		{'ok': True, 'report': 'تم'},
	)
	task = Task('g', model, tmp_path, team=True)
	task.run()
	assert (task.status, task.answer) == ('done', 'listed')
	assert [s['agent'] for s in task.steps] == ['files', 'files']
	assert 'written' in model.seen[3][1]['content']


def test_agent_cannot_use_another_agents_tool(tmp_path):
	model = replies(
		{'steps': [{'agent': 'files', 'task': 't'}]},
		{'tool': 'run_command', 'args': {'command': 'echo x > no.txt'}},
		{'tool': 'finish', 'args': {}},
		{'ok': False, 'report': 'no'},
	)
	task = Task('g', model, tmp_path, team=True)
	task.run()
	assert task.status == 'failed' and 'unknown tool' in task.steps[0]['result']
	assert not (tmp_path / 'workspace' / 'no.txt').exists()


def test_look_sends_the_picture_to_the_model(tmp_path):
	class Page:
		def screenshot(self):
			return b'jpg'

	model = replies({'tool': 'look', 'args': {'question': 'q'}}, {'answer': 'a red square'}, {'tool': 'finish', 'args': {}})
	task = Task('g', model, tmp_path, browser=Page())
	task.run()
	assert model.seen[1][0]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,')
	assert 'red square' in task.steps[0]['result']


def test_remote_model_requires_https():
	assert check_model_url('http://127.0.0.1:8080') and check_model_url('https://box.local')
	with pytest.raises(ValueError):
		check_model_url('http://192.168.1.5:8080')


def test_model_tiers():
	assert '2B' in pick(6)[1] and '4B' in pick(7.6)[1] and '35B' in pick(31.5)[1]


def test_nothing_readable_is_left_on_disk(tmp_path):
	pytest.importorskip('cryptography')
	from nour_ai_core.vault import load_vault

	vault = load_vault(tmp_path)
	store = TaskStore(tmp_path / 't.db', vault=vault)
	record = store.enqueue('secret-goal')
	store.claim('w')
	store.save_checkpoint(record.task_id, 'w', {'note': 'secret-step'})
	store.finish(record.task_id, 'w', 'secret-result')
	task = Task('g', replies({'tool': 'remember', 'args': {'fact': 'secret-fact'}}), tmp_path, vault=vault)
	task.log({'result': 'secret-log'})
	task.append('memory.txt', 'secret-fact')
	for path in tmp_path.iterdir():
		if path.is_file():
			assert b'secret-' not in path.read_bytes(), path.name
	assert store.get(record.task_id).checkpoint == {'note': 'secret-step'}
	assert store.events(record.task_id)[0]['payload'] == {'goal': 'secret-goal'}
	assert task.memory() == 'secret-fact'


def test_arguments_next_to_the_tool_name_are_accepted(tmp_path):
	task = Task('g', replies({'tool': 'write_file', 'path': 'a.txt', 'content': 'x'}, {'tool': 'finish'}), tmp_path)
	task.run()
	assert (tmp_path / 'workspace' / 'a.txt').read_text() == 'x'


def test_a_missing_argument_tells_the_model_what_is_expected(tmp_path):
	task = Task('g', replies({'tool': 'write_file', 'args': {}}, {'tool': 'finish'}), tmp_path)
	task.run()
	assert task.steps[0]['tool'] == 'write_file' and '"content"' in task.steps[0]['result']


def test_windows_tools_are_hidden_elsewhere(tmp_path, monkeypatch):
	monkeypatch.setattr(sys, 'platform', 'linux')
	model = replies({'tool': 'finish'})
	Task('g', model, tmp_path).run()
	assert 'read_screen' not in model.seen[0][0]['content']

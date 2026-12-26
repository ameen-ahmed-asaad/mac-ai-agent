"""Tests with a fake model and a fake Mac: nothing here needs macOS or an API key."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent as agent_module
import tools


@pytest.fixture
def mac(monkeypatch):
    """Records AppleScript and approval questions instead of running them."""
    log = NS(scripts=[], asked=[], answer=True)
    monkeypatch.setattr(tools, '_osascript', lambda s, timeout=20: log.scripts.append(s) or {'ok': True})
    monkeypatch.setattr(tools, '_approval', lambda a: log.asked.append(a) or log.answer)
    return log


@pytest.mark.parametrize('key,expected', [
    ('ENTER', 'key code 36'), ('esc', 'key code 53'), ('Tab', 'key code 48'),
    ('5', 'keystroke "5"'), ('a', 'keystroke "a"'),
])
def test_press_key(mac, key, expected):
    assert tools.computer_press(key)['ok']
    assert mac.scripts == [f'tell application "System Events" to {expected}']


def test_unknown_key_is_refused(mac):
    assert not tools.computer_press('BANANA')['ok']
    assert mac.scripts == []


def test_hotkey(mac):
    tools.computer_hotkey(['CMD', 'SHIFT', 'S'])
    assert mac.scripts == ['tell application "System Events" to keystroke "s" using {command down, shift down}']
    assert not tools.computer_hotkey(['HYPER', 's'])['ok']


def test_click(mac):
    assert tools.computer_click(10, 20)['ok']
    assert mac.scripts == ['tell application "System Events" to click at {10, 20}']
    assert not tools.computer_click(10, 20, 'right')['ok']
    assert len(mac.scripts) == 1


def test_close_app_asks_first(mac):
    mac.answer = False
    assert tools.close_app('Notes')['cancelled']
    assert mac.scripts == []


def test_refused_copy_changes_nothing(mac, tmp_path):
    mac.answer = False
    (tmp_path / 'a.txt').write_text('x')
    assert tools.copy_path(str(tmp_path / 'a.txt'), str(tmp_path / 'new' / 'a.txt'))['cancelled']
    assert not (tmp_path / 'new').exists()


@pytest.mark.parametrize('command', ['ls -la', 'pwd', 'date'])
def test_safe_commands_run_without_asking(mac, command):
    assert tools.run_shell(command)['ok']
    assert mac.asked == []


@pytest.mark.parametrize('command', [
    'rm -rf x', '/bin/rm x', 'ls;rm x', 'ls && rm x', 'ls $(rm x)', 'ls > x', 'ls\nrm x',
    'find . -delete', 'python3 x.py', 'curl example.com', 'echo "', '',
])
def test_other_commands_need_approval(mac, command):
    mac.answer = False
    assert tools.run_shell(command)['cancelled']


def test_find_files_without_spotlight(monkeypatch, tmp_path):
    monkeypatch.setattr(tools.shutil, 'which', lambda name: None)
    (tmp_path / 'Report.txt').write_text('x')
    assert tools.find_files('report', str(tmp_path))['paths'] == [str(tmp_path / 'Report.txt')]


def test_every_tool_has_a_function():
    assert {t['function']['name'] for t in tools.TOOLS} == set(tools.FUNCTIONS)


def reply(text=None, calls=()):
    calls = [NS(id=f'c{i}', function=NS(name=n, arguments=a)) for i, (n, a) in enumerate(calls)]
    return NS(choices=[NS(message=NS(content=text, tool_calls=calls or None))])


@pytest.fixture
def make_agent(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_module, 'MEMORY_FILE', tmp_path / 'memory.json')

    def make(*replies):
        replies, sent = list(replies), []

        def create(**kw):
            sent.append(json.loads(json.dumps(kw['messages'])))
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        a = agent_module.Agent('test-key', 'test-model')
        a.client = NS(chat=NS(completions=NS(create=create)))
        a.sent = sent
        return a
    return make


def test_tool_result_reaches_the_model(make_agent, tmp_path):
    (tmp_path / 'note.txt').write_text('hello')
    a = make_agent(reply(calls=[('read_text_file', json.dumps({'path': str(tmp_path / 'note.txt')}))]), reply('It says hello.'))
    assert a.run('read it') == 'It says hello.'
    assert json.loads(a.sent[1][-1]['content'])['content'] == 'hello'


def test_bad_arguments_do_not_stop_the_agent(make_agent):
    a = make_agent(reply(calls=[('pwd', '{bad'), ('nothing', '{}')]), reply('ok'))
    assert a.run('x') == 'ok'
    assert [m['role'] for m in a.sent[1][-2:]] == ['tool', 'tool']


def test_screenshot_comes_after_all_tool_results(make_agent, monkeypatch, tmp_path):
    shot = tmp_path / 's.png'
    shot.write_bytes(b'png')
    monkeypatch.setattr(agent_module, 'SCREENSHOT_PATH', shot)
    monkeypatch.setitem(tools.FUNCTIONS, 'screenshot', lambda: {'ok': True, 'vision_image': True})
    a = make_agent(reply(calls=[('screenshot', '{}'), ('list_directory', '{"path": "/"}')]), reply('ok'))
    a.run('look')
    assert [m['role'] for m in a.sent[1][-3:]] == ['tool', 'tool', 'user']


def test_memory_keeps_only_the_conversation(make_agent):
    a = make_agent(reply(calls=[('list_directory', '{"path": "/"}')]), reply('Done.'))
    a.run('list')
    b = make_agent()
    assert b.messages[1:] == [{'role': 'user', 'content': 'list'}, {'role': 'assistant', 'content': 'Done.'}]


def test_failed_request_does_not_break_the_next_one(make_agent):
    a = make_agent(RuntimeError('offline'), reply('hi'))
    with pytest.raises(RuntimeError):
        a.run('one')
    assert a.run('two') == 'hi'
    assert [m['content'] for m in a.sent[1][1:]] == ['two']

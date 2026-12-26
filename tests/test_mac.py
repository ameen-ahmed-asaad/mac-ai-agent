"""Checks that use a real Mac. They are skipped on other systems."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools

pytestmark = pytest.mark.skipif(sys.platform != 'darwin', reason='needs macOS')


def test_system_info():
    info = tools.system_info()
    assert info['macos'] and int(info['memory']) > 0


def test_clipboard():
    assert tools.clipboard_set('hello from the agent')['ok']
    assert tools.clipboard_get()['text'] == 'hello from the agent'


def test_screenshot():
    result = tools.screenshot()
    assert result['ok'], result
    assert tools.SCREENSHOT_PATH.read_bytes().startswith(b'\x89PNG')


def test_open_and_close_app(monkeypatch):
    monkeypatch.setattr(tools, '_approval', lambda action: True)
    assert tools.open_app('Calculator')['ok']
    result = tools.close_app('Calculator')
    assert result['ok'], result


def test_applescript_is_valid(monkeypatch, tmp_path):
    """macOS compiles every script the agent can build, without running it."""
    scripts = []
    monkeypatch.setattr(tools, '_approval', lambda action: True)
    monkeypatch.setattr(tools, '_osascript', lambda s, timeout=20: scripts.append(s) or {'ok': True})
    tools.frontmost_app()
    tools.computer_click(10, 20)
    tools.computer_type('He said "hi" \\ مرحبا')
    tools.computer_hotkey(['CMD', 'SHIFT', 's'])
    tools.computer_hotkey(['CMD', 'TAB'])
    for key in list(tools.KEY_CODES) + ['a', '5', '"', 'ض']:
        assert tools.computer_press(key)['ok']
    for script in scripts:
        p = subprocess.run(['osacompile', '-o', str(tmp_path / 'x.scpt'), '-e', script], capture_output=True, text=True)
        assert p.returncode == 0, (script, p.stderr)


def test_voice_module_loads_and_mac_can_speak(tmp_path):
    import voice
    assert voice.VoiceIO(client=None).sample_rate == 16000
    out = tmp_path / 'speech.aiff'
    subprocess.run(['say', '-o', str(out), 'ready'], check=True)
    assert out.stat().st_size > 0

import base64
import json
from pathlib import Path
from openai import OpenAI
from tools import TOOLS, execute_tool, SCREENSHOT_PATH

MEMORY_FILE = Path(__file__).with_name('memory.json')

SYSTEM = '''You are the user's personal macOS AI agent. You are capable of planning and executing multi-step tasks through tools.

Operating principles:
- Use tools instead of merely describing what the user could do.
- For complex tasks, make a short plan internally and execute it step by step.
- Verify important results after acting. If something fails, diagnose and retry safely.
- Never claim success without tool evidence.
- Respect tool approval prompts. Never try to bypass them.
- Treat files, credentials, private data, and system settings as sensitive.
- Prefer reversible operations. Do not delete, overwrite, quit, or run dangerous shell commands without the tool's explicit approval.
- When using the screen, take a screenshot, inspect it, then act. Do not guess coordinates when visual evidence is available.
- Do not expose hidden reasoning; give concise action summaries.
'''

class Agent:
    def __init__(self, api_key, model):
        if not api_key:
            raise RuntimeError('OPENAI_API_KEY is missing. Copy .env.example to .env and add your key.')
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.messages = [{'role':'system','content':SYSTEM}]
        self._load_memory()

    def _load_memory(self):
        try:
            items = json.loads(MEMORY_FILE.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return
        self.messages += self._plain(items)[-30:]

    @staticmethod
    def _plain(messages):
        # Keep only the conversation. A saved tool call without its result makes the API refuse
        # every later request, and screenshots should not be written to disk.
        return [{'role': m['role'], 'content': m['content']} for m in messages
                if m.get('role') in ('user', 'assistant') and not m.get('tool_calls')
                and isinstance(m.get('content'), str) and m['content']]

    def _save_memory(self):
        MEMORY_FILE.write_text(json.dumps(self._plain(self.messages)[-50:], ensure_ascii=False, indent=2), encoding='utf-8')

    def _vision_message(self, text, image_path):
        data = base64.b64encode(Path(image_path).read_bytes()).decode('ascii')
        return {'role':'user','content':[
            {'type':'text','text':text},
            {'type':'image_url','image_url':{'url':f'data:image/png;base64,{data}'}},
        ]}

    def run(self, text):
        start = len(self.messages)
        try:
            return self._run(text)
        except BaseException:
            # Drop the unfinished turn, so one error does not break the next request.
            del self.messages[start:]
            raise

    def _run(self, text):
        self.messages.append({'role':'user','content':text})
        for _ in range(16):
            response = self.client.chat.completions.create(
                model=self.model,
                messages=self.messages,
                tools=TOOLS,
                tool_choice='auto',
            )
            msg = response.choices[0].message
            assistant = {'role':'assistant','content':msg.content or ''}
            if msg.tool_calls:
                assistant['tool_calls'] = [{'id':tc.id,'type':'function','function':{'name':tc.function.name,'arguments':tc.function.arguments}} for tc in msg.tool_calls]
            self.messages.append(assistant)
            if not msg.tool_calls:
                self._save_memory()
                return msg.content or 'Done.'

            saw_screen = False
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or '{}')
                    result = execute_tool(tc.function.name, args)
                except ValueError as e:
                    result = {'ok': False, 'error': f'Invalid tool arguments: {e}'}
                self.messages.append({'role':'tool','tool_call_id':tc.id,'content':json.dumps(result, ensure_ascii=False)})
                saw_screen = saw_screen or bool(result.get('vision_image'))
            # Feed the screenshot back as visual input. It must come after every tool result.
            if saw_screen and SCREENSHOT_PATH.exists():
                self.messages.append(self._vision_message('Inspect this screenshot carefully. Use it to decide the next safe UI action.', SCREENSHOT_PATH))
        self._save_memory()
        return 'I stopped after reaching the tool-step safety limit.'

"""
vscode_agent.py
---------------
Makes Sylvi work inside VS Code like Cursor.

Part 1 - sylvi_server.py (FastAPI local HTTP server)
  VS Code extension calls  http://localhost:8765/ask
  Sylvi brain responds with AI code suggestions

Part 2 - VS Code extension generator
  Generates a ready-to-install VS Code extension that adds:
    - Chat panel (Ctrl+Shift+S)
    - Right-click: "Ask Sylvi" on any selected code
    - Inline suggestion trigger
    - Status bar icon

Part 3 - Settings and keybindings applier

Usage from Sylvi:
    /vscode setup          - full setup (server + extension + settings)
    /vscode server         - start the Sylvi AI server
    /vscode extension      - generate and install the extension
    /vscode extensions web - install VS Code extension preset
    /vscode settings       - apply recommended settings.json
    /vscode open [path]    - open VS Code at path
"""

import os
import json
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Dict

from config import C


# ------------------------------------------------------------------ #
#  VS CODE AGENT                                                       #
# ------------------------------------------------------------------ #
class VSCodeAgent:
    """VS Code integration manager."""

    SERVER_PORT = 8765
    _server_thread = None
    _server_running = False

    def __init__(self) -> None:
        self.code_cmd = shutil.which("code")
        if self.code_cmd:
            print(f"{C.CODE}  VS Code    : found at {self.code_cmd}{C.RESET}")
        else:
            print(f"{C.WARN}  VS Code    : not found in PATH{C.RESET}")

    # -------------------------------------------------------------- #
    #  FULL SETUP                                                      #
    # -------------------------------------------------------------- #
    def full_setup(self, brain) -> str:
        """Run complete Sylvi-in-VSCode setup."""
        steps = []

        # 1. Generate extension files
        r = self.generate_extension()
        steps.append(f"  Extension files: {'ok' if r['ok'] else r.get('error','')}")

        # 2. Apply settings
        r2 = self.apply_settings()
        steps.append(f"  Settings.json:   {'ok' if r2['ok'] else r2.get('error','')}")

        # 3. Install extension
        r3 = self.install_extension()
        steps.append(f"  Install ext:     {'ok' if r3['ok'] else r3.get('error','')}")

        # 4. Start server
        self.start_server(brain)
        steps.append(f"  AI server:       running on port {self.SERVER_PORT}")

        return "VS Code setup complete:\n" + "\n".join(steps)

    # -------------------------------------------------------------- #
    #  EXTENSION GENERATOR                                             #
    # -------------------------------------------------------------- #
    def generate_extension(self) -> Dict[str, Any]:
        """Generate the VS Code extension source files."""
        ext_dir = Path(os.path.expanduser("~")) / ".sylvi" / "vscode-extension"
        ext_dir.mkdir(parents=True, exist_ok=True)

        # package.json
        package = {
            "name"       : "sylvi-ai",
            "displayName": "Sylvi AI",
            "description": "Sylvi Multi-Agent AI inside VS Code",
            "version"    : "1.0.0",
            "publisher"  : "sylvi",
            "engines"    : {"vscode": "^1.74.0"},
            "categories" : ["AI", "Other"],
            "activationEvents": ["onStartupFinished"],
            "main"       : "./extension.js",
            "contributes": {
                "commands": [
                    {
                        "command": "sylvi.openChat",
                        "title"  : "Sylvi: Open AI Chat",
                    },
                    {
                        "command": "sylvi.explainCode",
                        "title"  : "Sylvi: Explain Selected Code",
                    },
                    {
                        "command": "sylvi.fixCode",
                        "title"  : "Sylvi: Fix Selected Code",
                    },
                    {
                        "command": "sylvi.generateCode",
                        "title"  : "Sylvi: Generate Code from Comment",
                    },
                    {
                        "command": "sylvi.reviewFile",
                        "title"  : "Sylvi: Review This File",
                    },
                ],
                "menus": {
                    "editor/context": [
                        {
                            "command": "sylvi.explainCode",
                            "when"   : "editorHasSelection",
                            "group"  : "sylvi@1",
                        },
                        {
                            "command": "sylvi.fixCode",
                            "when"   : "editorHasSelection",
                            "group"  : "sylvi@2",
                        },
                    ],
                },
                "keybindings": [
                    {
                        "command": "sylvi.openChat",
                        "key"    : "ctrl+shift+s",
                        "when"   : "editorTextFocus",
                    },
                ],
                "configuration": {
                    "title": "Sylvi AI",
                    "properties": {
                        "sylvi.serverUrl": {
                            "type"       : "string",
                            "default"    : f"http://localhost:{self.SERVER_PORT}",
                            "description": "Sylvi AI server URL",
                        },
                    },
                },
            },
        }

        (ext_dir / "package.json").write_text(
            json.dumps(package, indent=2), encoding="utf-8"
        )

        # extension.js
        extension_js = f'''
const vscode = require('vscode');
const http   = require('http');

const SERVER = 'http://localhost:{self.SERVER_PORT}';
let outputChannel;
let chatPanel;

// ------------------------------------------------------------------ //
//  HTTP helper                                                         //
// ------------------------------------------------------------------ //
function askSylvi(prompt, context) {{
  return new Promise((resolve, reject) => {{
    const body = JSON.stringify({{ prompt, context }});
    const opts = {{
      hostname: 'localhost',
      port    : {self.SERVER_PORT},
      path    : '/ask',
      method  : 'POST',
      headers : {{ 'Content-Type': 'application/json',
                   'Content-Length': Buffer.byteLength(body) }},
    }};
    const req = http.request(opts, res => {{
      let data = '';
      res.on('data', c => data += c);
      res.on('end', () => {{
        try   {{ resolve(JSON.parse(data).reply); }}
        catch {{ resolve(data); }}
      }});
    }});
    req.on('error', e => reject(e));
    req.write(body);
    req.end();
  }});
}}

// ------------------------------------------------------------------ //
//  WEBVIEW PANEL (Chat UI)                                             //
// ------------------------------------------------------------------ //
function getWebviewContent() {{
  return `
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Sylvi AI</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: 'Segoe UI', sans-serif;
    background: #0d1117;
    color: #e6edf3;
    height: 100vh;
    display: flex;
    flex-direction: column;
    padding: 12px;
  }}
  #header {{
    font-size: 16px;
    font-weight: bold;
    color: #00b4d8;
    padding-bottom: 10px;
    border-bottom: 1px solid #21262d;
    margin-bottom: 10px;
  }}
  #messages {{
    flex: 1;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-bottom: 8px;
  }}
  .msg {{
    padding: 8px 12px;
    border-radius: 6px;
    max-width: 90%;
    font-size: 13px;
    line-height: 1.5;
    white-space: pre-wrap;
    word-break: break-word;
  }}
  .msg.user   {{ background: #161b22; border-left: 3px solid #00b4d8; align-self: flex-end; }}
  .msg.sylvi  {{ background: #0a2540; border-left: 3px solid #3fb950; align-self: flex-start; }}
  .msg.thinking {{ background: #1a1a2e; border-left: 3px solid #e3b341; color: #8b949e; font-style: italic; }}
  code {{ background: #21262d; padding: 2px 5px; border-radius: 3px; font-family: Consolas; font-size: 12px; }}
  pre  {{ background: #161b22; padding: 8px; border-radius: 4px; overflow-x: auto; }}
  #input-row {{
    display: flex;
    gap: 8px;
    margin-top: 8px;
  }}
  #userInput {{
    flex: 1;
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 6px;
    color: #e6edf3;
    padding: 8px 12px;
    font-size: 13px;
    outline: none;
    resize: none;
    height: 38px;
  }}
  #userInput:focus {{ border-color: #00b4d8; }}
  #sendBtn {{
    background: #00b4d8;
    color: #0d1117;
    border: none;
    border-radius: 6px;
    padding: 0 16px;
    font-weight: bold;
    cursor: pointer;
    font-size: 13px;
  }}
  #sendBtn:hover {{ background: #0096b7; }}
</style>
</head>
<body>
<div id="header">Sylvi AI</div>
<div id="messages">
  <div class="msg sylvi">Hello! I am Sylvi. Ask me anything about your code, or just chat.</div>
</div>
<div id="input-row">
  <textarea id="userInput" placeholder="Ask Sylvi..." rows="1"></textarea>
  <button id="sendBtn" onclick="sendMsg()">Send</button>
</div>
<script>
  const vscode = acquireVsCodeApi();
  const msgs   = document.getElementById('messages');
  const input  = document.getElementById('userInput');

  function addMsg(role, text) {{
    const d = document.createElement('div');
    d.className = 'msg ' + role;
    d.textContent = text;
    msgs.appendChild(d);
    msgs.scrollTop = msgs.scrollHeight;
    return d;
  }}

  function sendMsg() {{
    const txt = input.value.trim();
    if (!txt) return;
    addMsg('user', txt);
    input.value = '';
    const thinking = addMsg('thinking', 'Sylvi is thinking...');
    vscode.postMessage({{ type: 'ask', text: txt }});
    window.addEventListener('message', function handler(e) {{
      if (e.data.type === 'reply') {{
        thinking.remove();
        addMsg('sylvi', e.data.text);
        window.removeEventListener('message', handler);
      }}
    }});
  }}

  input.addEventListener('keydown', e => {{
    if (e.key === 'Enter' && !e.shiftKey) {{ e.preventDefault(); sendMsg(); }}
  }});
</script>
</body>
</html>`;
}}

// ------------------------------------------------------------------ //
//  COMMANDS                                                            //
// ------------------------------------------------------------------ //
async function getSelectedCode(editor) {{
  if (!editor) return '';
  const sel = editor.selection;
  return sel.isEmpty ? '' : editor.document.getText(sel);
}}

async function explainCode(editor) {{
  const code = await getSelectedCode(editor);
  if (!code) return vscode.window.showWarningMessage('Select some code first.');
  vscode.window.withProgress({{ location: vscode.ProgressLocation.Notification,
    title: 'Sylvi: Explaining...' }}, async () => {{
    const reply = await askSylvi('Explain this code in clear simple terms:', code);
    outputChannel.appendLine('\\n--- EXPLAIN ---\\n' + reply);
    outputChannel.show();
  }});
}}

async function fixCode(editor) {{
  const code = await getSelectedCode(editor);
  if (!code) return vscode.window.showWarningMessage('Select some code first.');
  vscode.window.withProgress({{ location: vscode.ProgressLocation.Notification,
    title: 'Sylvi: Finding fixes...' }}, async () => {{
    const reply = await askSylvi('Find bugs and suggest fixes for this code:', code);
    outputChannel.appendLine('\\n--- FIX ---\\n' + reply);
    outputChannel.show();
  }});
}}

async function reviewFile(editor) {{
  if (!editor) return;
  const text  = editor.document.getText();
  const fname = editor.document.fileName.split('\\\\').pop().split('/').pop();
  vscode.window.withProgress({{ location: vscode.ProgressLocation.Notification,
    title: 'Sylvi: Reviewing file...' }}, async () => {{
    const reply = await askSylvi('Do a full code review of ' + fname + ':', text.slice(0, 6000));
    outputChannel.appendLine('\\n--- REVIEW: ' + fname + ' ---\\n' + reply);
    outputChannel.show();
  }});
}}

// ------------------------------------------------------------------ //
//  ACTIVATE                                                            //
// ------------------------------------------------------------------ //
function activate(context) {{
  outputChannel = vscode.window.createOutputChannel('Sylvi AI');

  // Status bar
  const item = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
  item.text        = '$(sparkle) Sylvi';
  item.tooltip     = 'Open Sylvi AI Chat  (Ctrl+Shift+S)';
  item.command     = 'sylvi.openChat';
  item.backgroundColor = new vscode.ThemeColor('statusBarItem.warningBackground');
  item.show();
  context.subscriptions.push(item);

  // Open chat panel
  context.subscriptions.push(
    vscode.commands.registerCommand('sylvi.openChat', () => {{
      if (chatPanel) {{ chatPanel.reveal(); return; }}
      chatPanel = vscode.window.createWebviewPanel(
        'sylviChat', 'Sylvi AI', vscode.ViewColumn.Beside,
        {{ enableScripts: true, retainContextWhenHidden: true }}
      );
      chatPanel.webview.html = getWebviewContent();
      chatPanel.webview.onDidReceiveMessage(async msg => {{
        if (msg.type === 'ask') {{
          const editor  = vscode.window.activeTextEditor;
          const context = editor ? editor.document.getText().slice(0, 2000) : '';
          const reply   = await askSylvi(msg.text, context);
          chatPanel.webview.postMessage({{ type: 'reply', text: reply }});
        }}
      }});
      chatPanel.onDidDispose(() => {{ chatPanel = null; }});
    }})
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('sylvi.explainCode', () =>
      explainCode(vscode.window.activeTextEditor))
  );
  context.subscriptions.push(
    vscode.commands.registerCommand('sylvi.fixCode', () =>
      fixCode(vscode.window.activeTextEditor))
  );
  context.subscriptions.push(
    vscode.commands.registerCommand('sylvi.reviewFile', () =>
      reviewFile(vscode.window.activeTextEditor))
  );
  context.subscriptions.push(
    vscode.commands.registerCommand('sylvi.generateCode', async () => {{
      const input = await vscode.window.showInputBox({{
        prompt     : 'Describe what you want to generate',
        placeHolder: 'e.g. a function that sorts a list by key',
      }});
      if (!input) return;
      const editor = vscode.window.activeTextEditor;
      const lang   = editor ? editor.document.languageId : 'python';
      vscode.window.withProgress({{ location: vscode.ProgressLocation.Notification,
        title: 'Sylvi: Generating...' }}, async () => {{
        const reply = await askSylvi('Generate ' + lang + ' code for: ' + input, '');
        outputChannel.appendLine('\\n--- GENERATED ---\\n' + reply);
        outputChannel.show();
      }});
    }})
  );

  vscode.window.showInformationMessage('Sylvi AI is ready! Press Ctrl+Shift+S to open chat.');
}}

function deactivate() {{}}
module.exports = {{ activate, deactivate }};
'''.strip()

        (ext_dir / "extension.js").write_text(extension_js, encoding="utf-8")

        # .vscodeignore
        (ext_dir / ".vscodeignore").write_text(
            ".vscode/**\n.gitignore\n*.vsix\n", encoding="utf-8"
        )

        return {"ok": True, "path": str(ext_dir),
                "msg": f"Extension files written to {ext_dir}"}

    def install_extension(self) -> Dict[str, Any]:
        """Install the extension using VS Code CLI."""
        if not self.code_cmd:
            return {"ok": False, "error": "VS Code not found in PATH."}

        ext_dir = Path(os.path.expanduser("~")) / ".sylvi" / "vscode-extension"
        if not (ext_dir / "extension.js").exists():
            r = self.generate_extension()
            if not r["ok"]:
                return r

        # Try vsce package + install; fallback to --install-extension dir
        try:
            result = subprocess.run(
                ["code", "--install-extension", str(ext_dir),
                 "--force"],
                capture_output=True, text=True,
            )
            if result.returncode == 0:
                return {"ok": True,
                        "msg": "Sylvi extension installed.  Reload VS Code (Ctrl+Shift+P -> Reload Window)."}
            # Fallback: copy to extensions folder directly
            return self._copy_extension_manually(ext_dir)
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _copy_extension_manually(self, src: Path) -> Dict[str, Any]:
        """Copy extension directly to VS Code extensions folder."""
        ext_dest = Path(os.path.expanduser("~")) / ".vscode" / "extensions" / "sylvi-ai-1.0.0"
        try:
            if ext_dest.exists():
                shutil.rmtree(ext_dest)
            shutil.copytree(src, ext_dest)
            return {"ok": True,
                    "msg": f"Extension copied to {ext_dest}.  Reload VS Code."}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def apply_settings(self) -> Dict[str, Any]:
        """Apply recommended VS Code settings."""
        settings_path = Path(os.path.expandvars(r"%APPDATA%")) / "Code" / "User" / "settings.json"
        settings = {
            "editor.fontFamily"          : "'JetBrains Mono', 'Cascadia Code', Consolas",
            "editor.fontSize"            : 14,
            "editor.lineHeight"          : 1.6,
            "editor.tabSize"             : 4,
            "editor.wordWrap"            : "on",
            "editor.minimap.enabled"     : False,
            "editor.bracketPairColorization.enabled": True,
            "editor.formatOnSave"        : True,
            "editor.renderWhitespace"    : "boundary",
            "terminal.integrated.fontFamily": "JetBrains Mono",
            "terminal.integrated.fontSize"  : 13,
            "workbench.colorTheme"       : "GitHub Dark",
            "workbench.iconTheme"        : "material-icon-theme",
            "files.autoSave"             : "afterDelay",
            "files.autoSaveDelay"        : 1000,
            "editor.inlineSuggest.enabled": True,
            "sylvi.serverUrl"            : f"http://localhost:{self.SERVER_PORT}",
        }
        try:
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            existing = {}
            if settings_path.exists():
                existing = json.loads(settings_path.read_text(encoding="utf-8"))
            existing.update(settings)
            settings_path.write_text(json.dumps(existing, indent=4), encoding="utf-8")
            return {"ok": True, "msg": f"Settings applied: {settings_path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  LOCAL AI SERVER                                                 #
    # -------------------------------------------------------------- #
    def start_server(self, brain) -> None:
        """Start a local FastAPI server that VS Code extension talks to."""
        if VSCodeAgent._server_running:
            print(f"{C.CODE}  Sylvi server already running on port {self.SERVER_PORT}{C.RESET}")
            return

        def run():
            try:
                from http.server import HTTPServer, BaseHTTPRequestHandler
                import json as _json

                class Handler(BaseHTTPRequestHandler):
                    def log_message(self, *a): pass  # silence logs

                    def do_POST(self):
                        length = int(self.headers.get("Content-Length", 0))
                        body   = _json.loads(self.rfile.read(length).decode())
                        prompt  = body.get("prompt", "")
                        context = body.get("context", "")

                        full = prompt
                        if context:
                            full = f"Context (current file):\n```\n{context[:3000]}\n```\n\nQuestion: {prompt}"

                        reply = brain.chat(full)

                        resp  = _json.dumps({"reply": reply}).encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.send_header("Content-Length", len(resp))
                        self.end_headers()
                        self.wfile.write(resp)

                    def do_OPTIONS(self):
                        self.send_response(200)
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
                        self.send_header("Access-Control-Allow-Headers", "Content-Type")
                        self.end_headers()

                server = HTTPServer(("localhost", self.SERVER_PORT), Handler)
                VSCodeAgent._server_running = True
                print(f"{C.CODE}  Sylvi server : http://localhost:{self.SERVER_PORT}{C.RESET}")
                server.serve_forever()
            except OSError as e:
                if "Address already in use" in str(e) or "10048" in str(e):
                    VSCodeAgent._server_running = True
                    print(f"{C.DIM}  Server already on port {self.SERVER_PORT}{C.RESET}")
                else:
                    print(f"{C.ERR}  Server error: {e}{C.RESET}")

        t = threading.Thread(target=run, daemon=True)
        t.start()

    def stop_server(self) -> str:
        VSCodeAgent._server_running = False
        return "Server stop requested."
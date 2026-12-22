# Pipecat + Gemini Backend & Tool Bridge

Issue #11 adds an optional Pipecat + Google Gemini Live backend alongside the
default Toingg implementation, including full tool-calling support against the
local JARVIS launcher (`http://localhost:8766`).

## Backend switching (`config.json`)

Toingg remains the default backend and requires no Pipecat dependencies. To
switch to Pipecat + Gemini:

1. Install optional dependencies:
   ```bash
   pip install -r requirements-pipecat.txt
   ```
2. Update `config.json`:
   ```json
   {
     "BACKEND": "pipecat_gemini",
     "GEMINI_API_KEY": "your-gemini-api-key",
     "GEMINI_MODEL": "models/gemini-2.0-flash-exp",
     "GEMINI_VOICE": "Puck",
     "PIPECAT_WS_URL": "ws://localhost:8767"
   }
   ```
3. Run `python3 jarvis_launcher.py` (or run `python3 pipecat_gemini_proxy.py`
   standalone). When `BACKEND=pipecat_gemini`, the launcher starts
   `pipecat_gemini_proxy.py` and `jarvis_web.html` connects to `PIPECAT_WS_URL`.

## Tool bridge

`pipecat_gemini_tools.py` and `pipecat_gemini_proxy.py` wire Gemini function
calls to the local launcher:

1. Register the launcher tools with the Gemini/Pipecat LLM service via
   `build_tools_schema()` and `register_launcher_tools(llm)`.
2. `LauncherToolBridge` catches `FunctionCallFrame` frames in the Pipecat
   pipeline, calls `handle_function_call_frame(frame)` against `localhost:8766`,
   and pushes a `FunctionCallResultFrame` back so Gemini can verbally confirm.

Both modules keep Pipecat optional. If Pipecat is not installed, Toingg
continues to work with zero breakage, and tests use a compatible local
`LocalFunctionCallResultFrame` dataclass.

## Launcher endpoint mapping

| Gemini tool | Launcher endpoint | Notes |
| --- | --- | --- |
| `open_browser` | `POST /open_window` | Adds `https://` when the model omits a scheme. |
| `close_tabs` | `POST /close_tabs` | Supports the launcher's `auto` flag. |
| `open_file` | `POST /file_action` | Uses the existing validated native file manager path. |
| `run_playwright` | `POST /playwright_action` | Runs one Playwright action through the launcher. |
| `playwright_actions` | `POST /playwright_actions` | Runs an ordered batch of Playwright actions. |

## Verification

```bash
python3 -m unittest discover -s . -p "test_*.py" -v
python3 -m py_compile pipecat_gemini_tools.py pipecat_gemini_proxy.py jarvis_launcher.py
git diff --check
```

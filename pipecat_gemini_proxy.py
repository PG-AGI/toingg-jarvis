"""
Optional Pipecat + Google Gemini Live WebSocket proxy for J.A.R.V.I.S.

Speaks the same JSON WebSocket protocol as ``jarvis_web.html`` so switching
``"BACKEND": "pipecat_gemini"`` in ``config.json`` routes audio, transcripts,
and Gemini tool calls through Pipecat while leaving Toingg as the default.

This module is intentionally safe to import when ``pipecat`` or ``websockets``
are not installed.
"""

from __future__ import annotations

from array import array
import asyncio
import base64
from dataclasses import dataclass
import json
import os
import sys
from typing import Any, Callable
from urllib.parse import urlparse

from pipecat_gemini_tools import (
    DEFAULT_LAUNCHER_URL,
    build_function_result_frame,
    build_tools_schema,
    extract_function_call,
    handle_function_call_frame,
    post_json,
    register_launcher_tools,
)


DEFAULT_BACKEND = "toingg"
PIPECAT_GEMINI_BACKEND = "pipecat_gemini"
DEFAULT_PIPECAT_HOST = "127.0.0.1"
DEFAULT_PIPECAT_PORT = 8767
DEFAULT_PIPECAT_WS_URL = f"ws://localhost:{DEFAULT_PIPECAT_PORT}"
DEFAULT_GEMINI_MODEL = "models/gemini-2.0-flash-exp"
DEFAULT_GEMINI_VOICE = "Puck"
DEFAULT_SYSTEM_INSTRUCTION = (
    "You are J.A.R.V.I.S, a concise, helpful desktop voice assistant. "
    "Use the registered launcher tools (open_browser, close_tabs, open_file, "
    "run_playwright, playwright_actions) whenever the user asks to open URLs, "
    "manage browser tabs, open local files, or automate web pages, and briefly "
    "confirm the result after each tool finishes."
)

BROWSER_INPUT_SAMPLE_RATE = 8000
GEMINI_INPUT_SAMPLE_RATE = 16000
GEMINI_OUTPUT_SAMPLE_RATE = 24000
BROWSER_OUTPUT_SAMPLE_RATE = 22050

_PLACEHOLDER_KEYS = {"", "your-gemini-api-key", "your-api-key-here"}
_FUNCTION_CALL_FRAME_NAMES = {"FunctionCallFrame"}
_IN_PROGRESS_FRAME_NAME = "FunctionCallInProgressFrame"


@dataclass
class PipecatGeminiConfig:
    api_key: str
    model: str = DEFAULT_GEMINI_MODEL
    voice: str = DEFAULT_GEMINI_VOICE
    ws_url: str = DEFAULT_PIPECAT_WS_URL
    launcher_url: str = DEFAULT_LAUNCHER_URL
    system_instruction: str = DEFAULT_SYSTEM_INSTRUCTION

    @property
    def host(self) -> str:
        parsed = urlparse(self.ws_url)
        return parsed.hostname or DEFAULT_PIPECAT_HOST

    @property
    def port(self) -> int:
        parsed = urlparse(self.ws_url)
        return parsed.port or DEFAULT_PIPECAT_PORT


def load_proxy_config(
    config: dict[str, Any] | None = None,
    config_path: str | None = None,
) -> PipecatGeminiConfig:
    """Load Pipecat/Gemini settings from a config dict, config.json, and env."""
    cfg: dict[str, Any] = {}
    if config is not None:
        cfg = dict(config)
    else:
        path = config_path or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "config.json"
        )
        try:
            with open(path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
                if isinstance(loaded, dict):
                    cfg = loaded
        except (OSError, json.JSONDecodeError):
            cfg = {}

    api_key = str(
        cfg.get("GEMINI_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or ""
    ).strip()

    return PipecatGeminiConfig(
        api_key=api_key,
        model=str(cfg.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip(),
        voice=str(cfg.get("GEMINI_VOICE") or DEFAULT_GEMINI_VOICE).strip(),
        ws_url=str(cfg.get("PIPECAT_WS_URL") or DEFAULT_PIPECAT_WS_URL).strip(),
        launcher_url=str(cfg.get("LAUNCHER_URL") or DEFAULT_LAUNCHER_URL).strip(),
        system_instruction=str(
            cfg.get("SYSTEM_INSTRUCTION") or DEFAULT_SYSTEM_INSTRUCTION
        ).strip(),
    )


def validate_proxy_config(cfg: PipecatGeminiConfig) -> list[str]:
    """Return a list of human-readable configuration errors (empty if valid)."""
    errors: list[str] = []
    if not cfg.api_key or cfg.api_key.lower() in _PLACEHOLDER_KEYS:
        errors.append(
            "GEMINI_API_KEY is missing. Set GEMINI_API_KEY in config.json or environment."
        )
    parsed = urlparse(cfg.ws_url)
    if parsed.scheme not in ("ws", "wss"):
        errors.append(f"PIPECAT_WS_URL must use ws:// or wss:// (got {cfg.ws_url!r})")
    return errors


def _resample_floats(samples: list[float], src_rate: int, dst_rate: int) -> list[float]:
    if not samples or src_rate == dst_rate:
        return list(samples)
    out_len = max(1, int(round(len(samples) * dst_rate / src_rate)))
    if len(samples) == 1:
        return [samples[0]] * out_len
    ratio = (len(samples) - 1) / max(1, out_len - 1)
    result = []
    for idx in range(out_len):
        pos = idx * ratio
        i0 = int(pos)
        i1 = min(i0 + 1, len(samples) - 1)
        frac = pos - i0
        result.append(samples[i0] + frac * (samples[i1] - samples[i0]))
    return result


def browser_b64_f32_to_pcm16(
    payload_b64: str,
    src_rate: int = BROWSER_INPUT_SAMPLE_RATE,
    dst_rate: int = GEMINI_INPUT_SAMPLE_RATE,
) -> bytes:
    """Decode jarvis_web.html Float32 base64 audio to Int16 PCM bytes for Pipecat."""
    raw = base64.b64decode(payload_b64)
    usable = len(raw) - (len(raw) % 4)
    if usable <= 0:
        return b""
    floats = array("f")
    floats.frombytes(raw[:usable])
    if sys.byteorder != "little":
        floats.byteswap()
    resampled = _resample_floats(list(floats), src_rate, dst_rate)
    pcm = array(
        "h",
        (max(-32768, min(32767, int(round(sample * 32767.0)))) for sample in resampled),
    )
    if sys.byteorder != "little":
        pcm.byteswap()
    return pcm.tobytes()


def pcm16_to_browser_b64_f32(
    pcm_bytes: bytes,
    src_rate: int = GEMINI_OUTPUT_SAMPLE_RATE,
    dst_rate: int = BROWSER_OUTPUT_SAMPLE_RATE,
) -> str:
    """Encode Int16 PCM audio from Pipecat/Gemini to jarvis_web.html Float32 base64."""
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable <= 0:
        return ""
    pcm = array("h")
    pcm.frombytes(pcm_bytes[:usable])
    if sys.byteorder != "little":
        pcm.byteswap()
    floats = [sample / 32768.0 for sample in pcm]
    resampled = _resample_floats(floats, src_rate, dst_rate)
    out = array("f", resampled)
    if sys.byteorder != "little":
        out.byteswap()
    return base64.b64encode(out.tobytes()).decode("ascii")


def frame_to_browser_event(
    frame: Any,
    output_sample_rate: int = BROWSER_OUTPUT_SAMPLE_RATE,
) -> dict[str, Any] | None:
    """Convert an outgoing Pipecat frame into a jarvis_web.html WebSocket event."""
    cls_name = frame.__class__.__name__

    if cls_name in ("OutputAudioRawFrame", "TTSAudioRawFrame", "AudioRawFrame"):
        audio = getattr(frame, "audio", b"")
        if not audio:
            return None
        src_rate = int(getattr(frame, "sample_rate", GEMINI_OUTPUT_SAMPLE_RATE))
        payload = pcm16_to_browser_b64_f32(audio, src_rate=src_rate, dst_rate=output_sample_rate)
        if not payload:
            return None
        return {"event": "media", "media": {"payload": payload}}

    if cls_name in ("TranscriptionFrame", "InterimTranscriptionFrame"):
        text = str(getattr(frame, "text", "") or "").strip()
        if not text:
            return None
        return {"event": "transcription", "role": "user", "content": text}

    if cls_name in ("TextFrame", "LLMTextFrame", "TTSTextFrame"):
        text = str(getattr(frame, "text", "") or "")
        if not text:
            return None
        return {"event": "aiTextStream", "text_chunk": text}

    if cls_name in ("StartInterruptionFrame", "BotInterruptionFrame"):
        return {"event": "clear"}

    if cls_name in ("EndFrame", "CancelFrame"):
        return {"event": "close"}

    return None


class LauncherToolBridge:
    """Catch Pipecat FunctionCallFrame objects, invoke localhost:8766, and push results."""

    def __init__(
        self,
        launcher_url: str = DEFAULT_LAUNCHER_URL,
        http_post: Callable[[str, dict[str, Any]], dict[str, Any]] = post_json,
        handle_in_progress: bool = False,
    ) -> None:
        self.launcher_url = launcher_url
        self.http_post = http_post
        self.handle_in_progress = handle_in_progress
        self._handled_call_ids: set[str] = set()

    def is_function_call_frame(self, frame: Any) -> bool:
        name = frame.__class__.__name__
        if name in _FUNCTION_CALL_FRAME_NAMES:
            return True
        return self.handle_in_progress and name == _IN_PROGRESS_FRAME_NAME

    async def process_frame(
        self,
        frame: Any,
        push_frame: Callable[[Any], Any],
    ) -> Any | None:
        """Handle FunctionCallFrame -> localhost:8766 -> FunctionCallResultFrame."""
        if not self.is_function_call_frame(frame):
            maybe = push_frame(frame)
            if hasattr(maybe, "__await__"):
                await maybe
            return None

        call = extract_function_call(frame)
        if call.tool_call_id and call.tool_call_id in self._handled_call_ids:
            return None
        if call.tool_call_id:
            self._handled_call_ids.add(call.tool_call_id)

        try:
            result_frame = await asyncio.to_thread(
                handle_function_call_frame,
                frame,
                self.launcher_url,
                self.http_post,
            )
        except Exception as exc:
            result_frame = build_function_result_frame(
                call,
                {"ok": False, "error": str(exc)},
            )

        maybe = push_frame(result_frame)
        if hasattr(maybe, "__await__"):
            await maybe
        return result_frame


def check_pipecat_dependencies() -> tuple[bool, str]:
    """Check whether optional Pipecat + WebSocket server packages are installed."""
    missing: list[str] = []
    for mod_name, install_hint in (
        ("websockets", "websockets"),
        ("pipecat", "pipecat-ai[google]"),
    ):
        try:
            __import__(mod_name)
        except ImportError:
            missing.append(install_hint)

    if missing:
        pkg_list = " ".join(f'"{pkg}"' if "[" in pkg else pkg for pkg in missing)
        return (
            False,
            f"Optional Pipecat/Gemini dependencies are missing. Install with: pip install {pkg_list}",
        )
    return True, ""


def _import_gemini_live_service() -> Any:
    """Import Pipecat's Gemini Live LLM service across Pipecat versions."""
    candidates = (
        ("pipecat.services.gemini_multimodal_live.gemini", "GeminiMultimodalLiveLLMService"),
        ("pipecat.services.google.gemini_live.llm", "GeminiLiveLLMService"),
    )
    last_exc: Exception | None = None
    for module_name, attr_name in candidates:
        try:
            module = __import__(module_name, fromlist=[attr_name])
            return getattr(module, attr_name)
        except (ImportError, AttributeError) as exc:
            last_exc = exc
    raise ImportError(
        "Could not import Gemini Live service from pipecat. "
        'Install with: pip install "pipecat-ai[google]"'
    ) from last_exc


def create_pipecat_tool_processor(
    launcher_url: str = DEFAULT_LAUNCHER_URL,
    http_post: Callable[[str, dict[str, Any]], dict[str, Any]] = post_json,
) -> Any:
    """Create a real Pipecat FrameProcessor wrapping LauncherToolBridge."""
    from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

    bridge = LauncherToolBridge(launcher_url=launcher_url, http_post=http_post)

    class _PipecatLauncherToolProcessor(FrameProcessor):
        async def process_frame(self, frame: Any, direction: Any) -> None:
            await super().process_frame(frame, direction)
            if bridge.is_function_call_frame(frame):
                async def _push_result(result_frame: Any) -> None:
                    await self.push_frame(result_frame, FrameDirection.UPSTREAM)
                    await self.push_frame(result_frame, direction)

                await bridge.process_frame(frame, _push_result)
            else:
                await self.push_frame(frame, direction)

    return _PipecatLauncherToolProcessor()


def _create_browser_output_processor(websocket: Any) -> Any:
    from pipecat.processors.frame_processor import FrameProcessor

    class _BrowserOutputProcessor(FrameProcessor):
        async def process_frame(self, frame: Any, direction: Any) -> None:
            await super().process_frame(frame, direction)
            event = frame_to_browser_event(frame)
            if event is not None:
                try:
                    await websocket.send(json.dumps(event))
                except Exception:
                    pass
            await self.push_frame(frame, direction)

    return _BrowserOutputProcessor()


async def _handle_websocket_session(websocket: Any, cfg: PipecatGeminiConfig) -> None:
    from pipecat.frames.frames import EndFrame, InputAudioRawFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.runner import PipelineRunner
    from pipecat.pipeline.task import PipelineTask

    service_cls = _import_gemini_live_service()
    tools = build_tools_schema()
    llm = service_cls(
        api_key=cfg.api_key,
        model=cfg.model,
        voice_id=cfg.voice,
        system_instruction=cfg.system_instruction,
        tools=tools,
    )
    register_launcher_tools(llm, launcher_url=cfg.launcher_url)

    tool_processor = create_pipecat_tool_processor(launcher_url=cfg.launcher_url)
    browser_output = _create_browser_output_processor(websocket)

    pipeline = Pipeline([llm, tool_processor, browser_output])
    task = PipelineTask(pipeline)
    runner = PipelineRunner(handle_sigint=False)
    runner_task = asyncio.create_task(runner.run(task))

    input_sample_rate = BROWSER_INPUT_SAMPLE_RATE
    try:
        async for raw_message in websocket:
            if isinstance(raw_message, bytes):
                raw_message = raw_message.decode("utf-8", errors="ignore")
            try:
                msg = json.loads(raw_message)
            except json.JSONDecodeError:
                continue

            event = msg.get("event")
            if event == "start":
                input_sample_rate = int(msg.get("sampleRate") or BROWSER_INPUT_SAMPLE_RATE)
            elif event == "media":
                payload = (msg.get("media") or {}).get("payload")
                if not payload:
                    continue
                pcm_bytes = browser_b64_f32_to_pcm16(
                    payload,
                    src_rate=input_sample_rate,
                    dst_rate=GEMINI_INPUT_SAMPLE_RATE,
                )
                if pcm_bytes:
                    await task.queue_frame(
                        InputAudioRawFrame(
                            audio=pcm_bytes,
                            sample_rate=GEMINI_INPUT_SAMPLE_RATE,
                            num_channels=1,
                        )
                    )
    finally:
        await task.queue_frame(EndFrame())
        try:
            await runner_task
        except Exception:
            pass


async def run_proxy_server(cfg: PipecatGeminiConfig) -> None:
    """Start the local WebSocket proxy server for jarvis_web.html."""
    errors = validate_proxy_config(cfg)
    if errors:
        raise ValueError("; ".join(errors))

    ok, dep_error = check_pipecat_dependencies()
    if not ok:
        raise RuntimeError(dep_error)

    import websockets

    print(
        f"  [pipecat] Listening on ws://{cfg.host}:{cfg.port} "
        f"(model={cfg.model}, launcher={cfg.launcher_url})",
        flush=True,
    )
    async with websockets.serve(
        lambda ws: _handle_websocket_session(ws, cfg),
        cfg.host,
        cfg.port,
    ):
        await asyncio.Future()


def main() -> int:
    cfg = load_proxy_config()
    errors = validate_proxy_config(cfg)
    if errors:
        for err in errors:
            print(f"  [pipecat] ERROR: {err}", file=sys.stderr)
        return 1

    ok, dep_error = check_pipecat_dependencies()
    if not ok:
        print(f"  [pipecat] ERROR: {dep_error}", file=sys.stderr)
        return 1

    try:
        asyncio.run(run_proxy_server(cfg))
    except KeyboardInterrupt:
        print("\n  [pipecat] Stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

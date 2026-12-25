"""Provider-neutral primitives and transport for the BioImagingMCP LLM Gateway.

The gateway keeps provider metadata separate from credentials and exposes one
transport implementation for OpenAI-compatible endpoints. This covers hosted
OpenAI-compatible services and local runtimes such as Ollama and vLLM when they
expose the same API surface.
"""
from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Iterator, Mapping


@dataclass(frozen=True)
class ProviderCapabilities:
    """Declared capabilities of an LLM provider endpoint."""
    model_discovery: bool = True
    chat: bool = True
    responses: bool = True
    streaming: bool = False
    structured_output: bool = False
    tool_calling: bool = False


@dataclass(frozen=True)
class UsageMetadata:
    """Provider-neutral token usage extracted from a provider response."""
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_input_tokens: int | None = None

    def as_dict(self) -> dict[str, int]:
        """Return only usage fields actually supplied by the provider."""
        values = {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "cached_input_tokens": self.cached_input_tokens,
        }
        return {key: value for key, value in values.items() if value is not None}


@dataclass(frozen=True)
class ProviderConfig:
    """Provider address and capability metadata; credentials are never stored here."""
    name: str
    base_url: str
    api_key_env: str | None = None
    capabilities: ProviderCapabilities = ProviderCapabilities()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("LLM endpoint redirects are disabled to protect API credentials")


class OpenAICompatibleProvider:
    """OpenAI-compatible transport with explicit capability and size controls."""

    def __init__(self, config: ProviderConfig, *, api_key: str | None = None,
                 timeout_seconds: int = 120, max_response_bytes: int = 8 * 1024 * 1024,
                 max_retries: int = 1, retry_backoff_seconds: float = 0.0) -> None:
        parsed = urllib.parse.urlsplit(config.base_url.rstrip("/"))
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("provider base_url must be an HTTP(S) URL without embedded credentials")
        if not 1 <= timeout_seconds <= 900:
            raise ValueError("timeout_seconds must be 1..900")
        if not 1 <= max_response_bytes <= 64 * 1024 * 1024:
            raise ValueError("max_response_bytes must be 1..67108864")
        if not 0 <= max_retries <= 3:
            raise ValueError("max_retries must be 0..3")
        if not 0 <= retry_backoff_seconds <= 30:
            raise ValueError("retry_backoff_seconds must be 0..30")
        self.config = config
        self.timeout_seconds = timeout_seconds
        self.max_response_bytes = max_response_bytes
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self._api_key = api_key
        self._opener = urllib.request.build_opener(_NoRedirect())

    @classmethod
    def from_environment(cls, provider: str = "openai-compatible") -> "OpenAICompatibleProvider":
        profiles = builtin_providers()
        if provider not in profiles:
            raise ValueError(f"unknown LLM provider: {provider}")
        profile = profiles[provider]
        base_url = os.getenv("BIOIMAGINGMCP_LLM_BASE_URL", profile.base_url).rstrip("/")
        api_key = os.getenv(profile.api_key_env) if profile.api_key_env else None
        if not api_key and profile.api_key_env:
            api_key = os.getenv("OPENAI_API_KEY")
        timeout = int(os.getenv("BIOIMAGINGMCP_LLM_TIMEOUT_SECONDS", "120"))
        max_bytes = int(os.getenv("BIOIMAGINGMCP_LLM_MAX_RESPONSE_BYTES", str(8 * 1024 * 1024)))
        max_retries = int(os.getenv("BIOIMAGINGMCP_LLM_MAX_RETRIES", "1"))
        retry_backoff = float(os.getenv("BIOIMAGINGMCP_LLM_RETRY_BACKOFF_SECONDS", "0"))
        return cls(
            ProviderConfig(profile.name, base_url, profile.api_key_env, profile.capabilities),
            api_key=api_key,
            timeout_seconds=timeout,
            max_response_bytes=max_bytes,
            max_retries=max_retries,
            retry_backoff_seconds=retry_backoff,
        )

    @staticmethod
    def _validate_retries(retries: int) -> int:
        if not 0 <= retries <= 3:
            raise ValueError("retries must be 0..3")
        return retries

    @staticmethod
    def _retry_after_seconds(error: urllib.error.HTTPError) -> float | None:
        """Return a bounded numeric Retry-After hint from a provider response."""
        value = error.headers.get("Retry-After") if error.headers else None
        if value is None:
            return None
        try:
            seconds = float(value.strip())
        except (AttributeError, ValueError):
            return None
        if seconds < 0:
            return None
        return min(seconds, 30.0)

    def _retry_delay(self, attempt: int, *, retry_after_seconds: float | None = None) -> None:
        """Sleep before a retry, honoring a bounded provider Retry-After hint."""
        if retry_after_seconds is not None:
            time.sleep(retry_after_seconds)
            return
        if self.retry_backoff_seconds <= 0:
            return
        time.sleep(min(self.retry_backoff_seconds * (2 ** attempt), 30.0))

    def _require(self, capability: str) -> None:
        if not getattr(self.config.capabilities, capability):
            raise RuntimeError(f"provider {self.config.name!r} does not advertise {capability}")

    @staticmethod
    def normalize_usage(response: Mapping[str, Any]) -> UsageMetadata:
        """Normalize common OpenAI-compatible usage field names."""
        usage = response.get("usage")
        if not isinstance(usage, Mapping):
            return UsageMetadata()
        input_tokens = usage.get("input_tokens", usage.get("prompt_tokens"))
        output_tokens = usage.get("output_tokens", usage.get("completion_tokens"))
        total_tokens = usage.get("total_tokens")
        details = usage.get("prompt_tokens_details")
        cached = usage.get("cached_input_tokens")
        if cached is None and isinstance(details, Mapping):
            cached = details.get("cached_tokens")
        values = (input_tokens, output_tokens, total_tokens, cached)
        if any(value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0) for value in values):
            raise ValueError("LLM provider returned invalid token usage metadata")
        return UsageMetadata(input_tokens, output_tokens, total_tokens, cached)

    @classmethod
    def normalize_response(cls, response: Mapping[str, Any]) -> dict[str, Any]:
        """Return a provider response with provider-neutral usage metadata."""
        if not isinstance(response, Mapping):
            raise ValueError("LLM provider response must be an object")
        normalized = dict(response)
        usage = cls.normalize_usage(response)
        usage_dict = usage.as_dict()
        if usage_dict:
            normalized["_bioimagingmcp"] = {"usage": usage_dict}
        return normalized

    @classmethod
    def normalize_stream_event(cls, event: Mapping[str, Any]) -> dict[str, Any]:
        """Return an SSE event with provider-neutral usage metadata when present."""
        if not isinstance(event, Mapping):
            raise ValueError("LLM stream event must be an object")
        normalized = dict(event)
        usage = cls.normalize_usage(event)
        usage_dict = usage.as_dict()
        if usage_dict:
            normalized["_bioimagingmcp"] = {"usage": usage_dict}
        return normalized

    def build_request(self, *, model: str, input: Any, stream: bool = False,
                      response_format: Mapping[str, Any] | None = None,
                      tools: list[Mapping[str, Any]] | None = None,
                      temperature: float | None = None,
                      max_output_tokens: int | None = None) -> dict[str, Any]:
        """Build a Responses-style request payload without performing I/O."""
        if not model:
            raise ValueError("model is required")
        if temperature is not None and not 0 <= temperature <= 2:
            raise ValueError("temperature must be 0..2")
        if max_output_tokens is not None and not 1 <= max_output_tokens <= 1_000_000:
            raise ValueError("max_output_tokens must be 1..1000000")
        if stream:
            self._require("streaming")
        if response_format is not None:
            self._require("structured_output")
        if tools is not None:
            self._require("tool_calling")
        payload: dict[str, Any] = {"model": model, "input": input}
        if stream:
            payload["stream"] = True
        if response_format is not None:
            payload["response_format"] = dict(response_format)
        if tools is not None:
            payload["tools"] = [dict(tool) for tool in tools]
        if temperature is not None:
            payload["temperature"] = temperature
        if max_output_tokens is not None:
            payload["max_output_tokens"] = max_output_tokens
        return payload

    def _headers(self, *, stream: bool = False) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream" if stream else "application/json"}
        if self.config.api_key_env:
            if not self._api_key:
                raise RuntimeError(f"Set {self.config.api_key_env} or OPENAI_API_KEY")
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def request(self, path: str, payload: dict[str, Any] | None = None, *, retries: int | None = None) -> dict[str, Any]:
        retries = self.max_retries if retries is None else self._validate_retries(retries)
        raw = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.config.base_url}/{path.lstrip('/')}", data=raw,
            headers=self._headers(), method="POST" if raw else "GET",
        )
        for attempt in range(retries + 1):
            try:
                with self._opener.open(req, timeout=self.timeout_seconds) as response:
                    body = response.read(self.max_response_bytes + 1)
                    if len(body) > self.max_response_bytes:
                        raise RuntimeError("LLM response exceeds configured response limit")
                    try:
                        result = json.loads(body.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        raise RuntimeError("LLM provider returned invalid JSON") from exc
                    if not isinstance(result, dict):
                        raise RuntimeError("LLM provider returned a non-object JSON response")
                    return result
            except urllib.error.HTTPError as exc:
                if exc.code in {408, 429, 500, 502, 503, 504} and attempt < retries:
                    self._retry_delay(attempt, retry_after_seconds=self._retry_after_seconds(exc))
                    continue
                raise RuntimeError(f"LLM HTTP {exc.code}") from exc
            except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
                if attempt < retries:
                    self._retry_delay(attempt)
                    continue
                raise RuntimeError("LLM endpoint unavailable or request timed out") from exc
        raise RuntimeError("LLM request failed")

    def stream(self, path: str, payload: dict[str, Any], *, retries: int | None = None) -> Iterator[dict[str, Any]]:
        """Yield JSON objects from an SSE response with a cumulative byte limit.

        A stream is retried only before its first event is delivered. Retrying
        after yielding data would reconnect to the provider and could duplicate
        already-delivered output to the caller.
        """
        self._require("streaming")
        retries = self.max_retries if retries is None else self._validate_retries(retries)
        raw = json.dumps({**payload, "stream": True}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.config.base_url}/{path.lstrip('/')}", data=raw,
            headers=self._headers(stream=True), method="POST",
        )
        for attempt in range(retries + 1):
            emitted = False
            try:
                with self._opener.open(req, timeout=self.timeout_seconds) as response:
                    total = 0
                    for line in response:
                        total += len(line)
                        if total > self.max_response_bytes:
                            raise RuntimeError("LLM stream exceeds configured response limit")
                        text = line.decode("utf-8").strip()
                        if not text or text.startswith(":"):
                            continue
                        if text.startswith("data:"):
                            text = text[5:].strip()
                        if text == "[DONE]":
                            return
                        try:
                            item = json.loads(text)
                        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                            raise RuntimeError("LLM stream returned invalid JSON") from exc
                        if not isinstance(item, dict):
                            raise RuntimeError("LLM stream returned a non-object JSON event")
                        emitted = True
                        yield self.normalize_stream_event(item)
                    return
            except urllib.error.HTTPError as exc:
                if not emitted and exc.code in {408, 429, 500, 502, 503, 504} and attempt < retries:
                    self._retry_delay(attempt, retry_after_seconds=self._retry_after_seconds(exc))
                    continue
                raise RuntimeError(f"LLM HTTP {exc.code}") from exc
            except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
                if not emitted and attempt < retries:
                    self._retry_delay(attempt)
                    continue
                raise RuntimeError("LLM endpoint unavailable or request timed out") from exc

    def list_models(self) -> dict[str, Any]:
        self._require("model_discovery")
        return self.request("models")

    def chat(self, *, model: str, messages: list[Mapping[str, Any]], stream: bool = False,
             temperature: float | None = None, max_tokens: int | None = None,
             response_format: Mapping[str, Any] | None = None,
             tools: list[Mapping[str, Any]] | None = None,
             retries: int | None = None) -> dict[str, Any] | Iterator[dict[str, Any]]:
        """Call the OpenAI-compatible Chat Completions endpoint."""
        self._require("chat")
        if response_format is not None:
            self._require("structured_output")
        if tools is not None:
            self._require("tool_calling")
        payload: dict[str, Any] = {"model": model, "messages": [dict(m) for m in messages]}
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if response_format is not None:
            payload["response_format"] = dict(response_format)
        if tools is not None:
            payload["tools"] = [dict(tool) for tool in tools]
        if stream:
            return self.stream("chat/completions", payload, retries=retries)
        return self.normalize_response(self.request("chat/completions", payload, retries=retries))

    def complete(self, *, model: str, input: Any, stream: bool = False,
                 response_format: Mapping[str, Any] | None = None,
                 tools: list[Mapping[str, Any]] | None = None,
                 temperature: float | None = None,
                 max_output_tokens: int | None = None,
                 retries: int | None = None) -> dict[str, Any] | Iterator[dict[str, Any]]:
        self._require("responses")
        payload = self.build_request(model=model, input=input, stream=stream,
                                     response_format=response_format, tools=tools,
                                     temperature=temperature, max_output_tokens=max_output_tokens)
        if stream:
            return self.stream("responses", payload, retries=retries)
        return self.normalize_response(self.request("responses", payload, retries=retries))


def chat_with_mcp_tools(
    provider: OpenAICompatibleProvider,
    broker: Any,
    *,
    model: str,
    messages: list[Mapping[str, Any]],
    tool_names: list[str] | None = None,
    max_tool_rounds: int = 3,
) -> dict[str, Any]:
    """Run an explicit LLM → authorized MCP tool → LLM continuation loop.

    The broker is the authorization boundary: only tools it advertises and
    allowlists can execute. The model never receives permission to invoke a
    tool directly; it only returns a tool request that this function validates
    and routes through the broker. Execution is bounded by ``max_tool_rounds``.
    """
    if not 1 <= max_tool_rounds <= 8:
        raise ValueError("max_tool_rounds must be 1..8")
    if not messages:
        raise ValueError("messages must not be empty")

    advertised = broker.list_tools()
    available = {tool["name"]: tool for tool in advertised}
    selected = set(tool_names) if tool_names is not None else set(available)
    if not selected:
        raise ValueError("at least one MCP tool must be selected")
    unknown = selected - set(available)
    if unknown:
        raise RuntimeError("requested MCP tool is not advertised or allowlisted")
    tools = [{
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description") or "",
            "parameters": tool["inputSchema"],
        },
    } for tool in available.values() if tool["name"] in selected]

    conversation = [dict(message) for message in messages]
    executed: list[dict[str, Any]] = []
    for _ in range(max_tool_rounds):
        response = provider.chat(model=model, messages=conversation, tools=tools)
        if not isinstance(response, dict):
            raise RuntimeError("MCP tool lifecycle requires non-streaming chat responses")
        choice = response.get("choices", [{}])[0]
        message = choice.get("message", {}) if isinstance(choice, Mapping) else {}
        calls = message.get("tool_calls", []) if isinstance(message, Mapping) else []
        if not calls:
            result = dict(response)
            if executed:
                metadata = dict(result.get("_bioimagingmcp", {})) if isinstance(result.get("_bioimagingmcp"), Mapping) else {}
                metadata["mcp_tool_calls"] = executed
                result["_bioimagingmcp"] = metadata
            return result
        conversation.append(dict(message))
        for call in calls:
            if not isinstance(call, Mapping):
                raise RuntimeError("LLM returned an invalid tool call")
            function = call.get("function")
            if not isinstance(function, Mapping) or not isinstance(function.get("name"), str):
                raise RuntimeError("LLM returned an invalid tool call")
            name = function["name"]
            if name not in selected:
                raise RuntimeError("LLM requested an MCP tool that is not authorized")
            raw_arguments = function.get("arguments", "{}")
            try:
                arguments = json.loads(raw_arguments) if isinstance(raw_arguments, str) else raw_arguments
            except json.JSONDecodeError as exc:
                raise RuntimeError("LLM returned invalid MCP tool arguments") from exc
            if not isinstance(arguments, dict):
                raise RuntimeError("LLM MCP tool arguments must be an object")
            tool_result = broker.call_tool(name, arguments)
            call_id = call.get("id")
            if not isinstance(call_id, str) or not call_id:
                raise RuntimeError("LLM returned a tool call without an id")
            conversation.append({
                "role": "tool",
                "tool_call_id": call_id,
                "content": json.dumps(tool_result, ensure_ascii=False, default=str),
            })
            executed.append({"id": call_id, "name": name})
    raise RuntimeError("LLM MCP tool lifecycle exceeded max_tool_rounds")


def builtin_providers() -> dict[str, ProviderConfig]:
    """Return supported provider profiles without reading credential values."""
    return {
        "openai-compatible": ProviderConfig(
            "openai-compatible", "https://api.openai.com/v1", "BIOIMAGINGMCP_LLM_API_KEY",
            ProviderCapabilities(streaming=True, structured_output=True, tool_calling=True),
        ),
        "ollama": ProviderConfig(
            "ollama", "http://127.0.0.1:11434/v1", None,
            ProviderCapabilities(streaming=True),
        ),
        "vllm": ProviderConfig(
            "vllm", "http://127.0.0.1:8000/v1", "BIOIMAGINGMCP_LLM_API_KEY",
            ProviderCapabilities(streaming=True, structured_output=True, tool_calling=True),
        ),
    }

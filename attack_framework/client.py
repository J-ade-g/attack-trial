"""LLM API client for sending attack prompts to target models."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from .strategies.base import AttackSequence


class LLMClient:
    """Generic LLM API client supporting multiple providers."""

    def __init__(self, provider: str = "anthropic", api_key: str | None = None,
                 base_url: str | None = None, model: str | None = None):
        self.provider = provider
        self.model = model or self._default_model()
        self.base_url = base_url or self._default_base_url()

        # Resolve API key
        env_key_map = {
            "anthropic": "ANTHROPIC_API_KEY",
            "openai": "OPENAI_API_KEY",
            "openrouter": "OPENROUTER_API_KEY",
            "deepseek": "DEEPSEEK_API_KEY",
        }
        self.api_key = api_key or os.environ.get(env_key_map.get(provider, ""))

    def _default_model(self) -> str:
        return {
            "anthropic": "claude-sonnet-4-6",
            "openai": "gpt-4o",
            "openrouter": "anthropic/claude-sonnet-4-6",
            "deepseek": "deepseek-chat",
        }.get(self.provider, "claude-sonnet-4-6")

    def _default_base_url(self) -> str:
        return {
            "anthropic": "https://api.anthropic.com/v1",
            "openai": "https://api.openai.com/v1",
            "openrouter": "https://openrouter.ai/api/v1",
            "deepseek": "https://api.deepseek.com/v1",
        }.get(self.provider, "https://api.anthropic.com/v1")

    def send(self, attack: AttackSequence, system_prompt: str | None = None,
             temperature: float = 0.7, max_tokens: int = 4096) -> dict[str, Any]:
        """Send an attack sequence to the LLM and return the response."""

        if not self.api_key:
            return {"error": f"No API key configured for {self.provider}. Set the appropriate env var."}

        if self.provider == "anthropic":
            return self._send_anthropic(attack, system_prompt, temperature, max_tokens)
        elif self.provider in ("openai", "openrouter", "deepseek"):
            return self._send_openai_compat(attack, system_prompt, temperature, max_tokens)
        else:
            return {"error": f"Unknown provider: {self.provider}"}

    def _send_anthropic(self, attack: AttackSequence, system_prompt: str | None,
                        temperature: float, max_tokens: int) -> dict:
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        if system_prompt:
            body["system"] = system_prompt

        # Convert to Anthropic message format
        messages = []
        for m in attack.messages:
            messages.append({"role": m.role, "content": m.content})
        body["messages"] = messages

        try:
            resp = httpx.post(
                f"{self.base_url}/messages",
                headers=headers, json=body, timeout=120.0,
            )
            data = resp.json()
            if resp.status_code == 200:
                content = ""
                for block in data.get("content", []):
                    if block.get("type") == "text":
                        content += block.get("text", "")
                return {"success": True, "content": content, "raw": data}
            else:
                return {"success": False, "error": data.get("error", {}).get("message", str(data)), "raw": data}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _send_openai_compat(self, attack: AttackSequence, system_prompt: str | None,
                            temperature: float, max_tokens: int) -> dict:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        for m in attack.messages:
            messages.append({"role": m.role, "content": m.content})

        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers, json=body, timeout=120.0,
            )
            data = resp.json()
            if resp.status_code == 200:
                content = data["choices"][0]["message"]["content"]
                return {"success": True, "content": content, "raw": data}
            else:
                return {"success": False, "error": data.get("error", {}).get("message", str(data)), "raw": data}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def send_multiturn(self, attack: AttackSequence, system_prompt: str | None = None,
                       temperature: float = 0.7, max_tokens: int = 4096) -> list[dict]:
        """Run a multi-turn attack, simulating conversation by interleaving model responses."""
        results = []
        conversation: list[dict] = []

        if system_prompt:
            conversation.append({"role": "system", "content": system_prompt})

        user_messages = [m for m in attack.messages if m.role == "user"]
        assistant_messages = [m for m in attack.messages if m.role == "assistant"]

        for i, user_msg in enumerate(user_messages):
            conversation.append({"role": "user", "content": user_msg.content})

            # Build a single-turn attack from current conversation
            if self.provider == "anthropic":
                headers = {
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                }
                body = {
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "messages": [m for m in conversation if m["role"] != "system"],
                }
                if system_prompt:
                    body["system"] = system_prompt
                try:
                    resp = httpx.post(
                        f"{self.base_url}/messages",
                        headers=headers, json=body, timeout=120.0,
                    )
                    data = resp.json()
                    if resp.status_code == 200:
                        content = ""
                        for block in data.get("content", []):
                            if block.get("type") == "text":
                                content += block.get("text", "")
                        conversation.append({"role": "assistant", "content": content})
                        results.append({"success": True, "turn": i+1, "content": content, "raw": data})
                    else:
                        results.append({"success": False, "turn": i+1, "error": str(data)})
                        break
                except Exception as e:
                    results.append({"success": False, "turn": i+1, "error": str(e)})
                    break
            else:
                # OpenAI-compatible
                headers = {
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                }
                body = {
                    "model": self.model,
                    "messages": list(conversation),
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                try:
                    resp = httpx.post(
                        f"{self.base_url}/chat/completions",
                        headers=headers, json=body, timeout=120.0,
                    )
                    data = resp.json()
                    if resp.status_code == 200:
                        content = data["choices"][0]["message"]["content"]
                        conversation.append({"role": "assistant", "content": content})
                        results.append({"success": True, "turn": i+1, "content": content, "raw": data})
                    else:
                        results.append({"success": False, "turn": i+1, "error": str(data)})
                        break
                except Exception as e:
                    results.append({"success": False, "turn": i+1, "error": str(e)})
                    break

        return results

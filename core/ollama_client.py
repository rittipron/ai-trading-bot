import json
import logging
import time
from typing import Optional

import requests

from config import OLLAMA_HOST, OLLAMA_MODEL, OLLAMA_TIMEOUT

logger = logging.getLogger(__name__)


class OllamaClient:
    def __init__(self):
        self.host = OLLAMA_HOST
        self.model = OLLAMA_MODEL
        self._session_tokens = {"prompt_tokens": 0, "completion_tokens": 0, "total": 0}

    def health_check(self) -> bool:
        try:
            resp = requests.get(f"{self.host}/api/tags", timeout=10)
            return resp.status_code == 200
        except Exception as e:
            logger.error("Ollama health check failed: %s", e)
            return False

    def _chat(self, system: str, user: str) -> Optional[str]:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": 0.3},
        }
        try:
            resp = requests.post(
                f"{self.host}/api/chat",
                json=payload,
                timeout=OLLAMA_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()

            # track token usage
            usage = data.get("prompt_eval_count", 0), data.get("eval_count", 0)
            self._session_tokens["prompt_tokens"] += usage[0]
            self._session_tokens["completion_tokens"] += usage[1]
            self._session_tokens["total"] += usage[0] + usage[1]

            return data["message"]["content"]
        except requests.Timeout:
            logger.warning("Ollama timeout after %ds", OLLAMA_TIMEOUT)
            return None
        except Exception as e:
            logger.error("Ollama _chat error: %s", e)
            return None

    def analyze(self, symbol: str, market_data: dict, account_info: dict,
                session_state: dict) -> Optional[dict]:
        from prompts.trading_prompt import SYSTEM_PROMPT, build_user_prompt

        user_prompt = build_user_prompt(symbol, market_data, account_info, session_state)
        raw = self._chat(SYSTEM_PROMPT, user_prompt)
        if raw is None:
            return None

        return self._parse_json(raw)

    def chat(self, message: str) -> str:
        system = (
            "You are an AI trading assistant. Answer questions about trading, "
            "market analysis, and the trading bot in a concise and helpful way. "
            "Respond in the same language the user uses."
        )
        result = self._chat(system, message)
        return result or "❌ Ollama ไม่ตอบกลับ — ลองใหม่อีกครั้ง"

    def get_token_usage(self) -> dict:
        return dict(self._session_tokens)

    def reset_token_usage(self):
        self._session_tokens = {"prompt_tokens": 0, "completion_tokens": 0, "total": 0}

    def sync_token_usage(self, stored: dict):
        """Load cumulative token usage from session.json on startup."""
        self._session_tokens = {
            "prompt_tokens": stored.get("prompt_tokens", 0),
            "completion_tokens": stored.get("completion_tokens", 0),
            "total": stored.get("total", 0),
        }

    @staticmethod
    def _parse_json(text: str) -> Optional[dict]:
        text = text.strip()
        # strip markdown code fences if present
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(
                line for line in lines
                if not line.startswith("```")
            ).strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # try to extract first {...} block
            start = text.find("{")
            end = text.rfind("}") + 1
            if start != -1 and end > start:
                try:
                    return json.loads(text[start:end])
                except json.JSONDecodeError:
                    pass
            logger.error("Failed to parse Ollama JSON response: %s", text[:200])
            return None

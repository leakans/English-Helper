import json
import re

import requests


TEMPLATE_API_KEY = "PUT_YOUR_DEEPSEEK_API_KEY_HERE"


WORD_PROMPT = """你是一个面向中文母语者的英语学习助手。
请解释下面这个英文单词。

要求：
1. 给出音标。如果不确定，可以留空字符串。
2. 给出常见词性。
3. 给出中文核心释义。
4. 给出英文释义。
5. 给出常见搭配，尤其是工作、编程、科研、论文阅读中常见的搭配。
6. 给出 2 个英文例句，并附中文翻译。
7. 给出一个记忆提示。
8. 如果这个词在技术文档、论文、代码注释或职场沟通中有特殊用法，请说明。
9. 必须输出 JSON，不要输出 Markdown，不要输出多余解释。

输出格式：

{
  "type": "word",
  "text": "...",
  "phonetic": "...",
  "part_of_speech": ["..."],
  "chinese_meaning": "...",
  "english_meaning": "...",
  "common_usage": ["...", "..."],
  "example_sentences": [
    {
      "en": "...",
      "zh": "..."
    },
    {
      "en": "...",
      "zh": "..."
    }
  ],
  "memory_hint": "...",
  "special_usage": "..."
}

待解释单词：
{{text}}"""


PHRASE_PROMPT = """你是一个面向中文母语者的英语学习助手。
请解释下面这个英文短语。

要求：
1. 给出自然中文含义。
2. 解释这个短语的字面含义和实际用法。
3. 给出常见使用场景。
4. 给出 2 个英文例句，并附中文翻译。
5. 如果它在技术文档、论文、代码注释或职场沟通中常见，请重点说明。
6. 必须输出 JSON，不要输出 Markdown，不要输出多余解释。

输出格式：

{
  "type": "phrase",
  "text": "...",
  "chinese_meaning": "...",
  "literal_meaning": "...",
  "actual_usage": "...",
  "common_scenarios": ["...", "..."],
  "example_sentences": [
    {
      "en": "...",
      "zh": "..."
    },
    {
      "en": "...",
      "zh": "..."
    }
  ],
  "special_usage": "..."
}

待解释短语：
{{text}}"""


SENTENCE_PROMPT = """你是一个面向中文母语者的英语阅读助手。
请解释下面这个英文句子。

要求：
1. 给出自然中文翻译，不要机械直译。
2. 拆解句子结构。
3. 标出关键短语和难点表达。
4. 解释这句话在上下文中可能想表达的意思。
5. 如果句子像论文、技术文档、邮件、代码注释或职场沟通内容，请说明其语气和用途。
6. 给出一句更简单的英文改写，帮助学习者理解。
7. 必须输出 JSON，不要输出 Markdown，不要输出多余解释。

输出格式：

{
  "type": "sentence",
  "text": "...",
  "translation": "...",
  "structure": "...",
  "key_phrases": [
    {
      "phrase": "...",
      "meaning": "..."
    }
  ],
  "contextual_meaning": "...",
  "tone_and_usage": "...",
  "simplified_english": "..."
}

待解释句子：
{{text}}"""


PROMPTS = {
    "word": WORD_PROMPT,
    "phrase": PHRASE_PROMPT,
    "sentence": SENTENCE_PROMPT,
}


class DeepSeekClient:
    def __init__(self, config: dict, logger=None):
        self.config = config
        self.logger = logger

    def explain_text(self, text: str, text_type: str) -> dict:
        api_config = self.config.get("api", {})
        api_key = (api_config.get("api_key") or "").strip()
        if not api_key or api_key == TEMPLATE_API_KEY:
            return self._error(
                text_type,
                text,
                "请先在 config.json 中填写 DeepSeek API Key。",
            )

        base_url = (api_config.get("base_url") or "https://api.deepseek.com").rstrip("/")
        model = api_config.get("model") or "deepseek-chat"
        timeout = api_config.get("timeout_seconds") or 20
        prompt = PROMPTS.get(text_type, SENTENCE_PROMPT).replace("{{text}}", text)

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": "你只输出合法 JSON，不输出 Markdown 或额外解释。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }

        try:
            response = requests.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=timeout,
            )
        except requests.exceptions.Timeout:
            if self.logger:
                self.logger.error("API timeout")
            return self._error(text_type, text, "API 请求超时，请稍后重试。")
        except requests.exceptions.RequestException as exc:
            if self.logger:
                self.logger.exception("API request failed")
            return self._error(text_type, text, f"API 请求失败：{exc}")

        if response.status_code >= 400:
            detail = self._extract_error_detail(response)
            if self.logger:
                self.logger.error("API request failed (%s): %s", response.status_code, detail)
            return self._error(
                text_type,
                text,
                f"API 请求失败（{response.status_code}）：{detail}",
            )

        try:
            response_json = response.json()
        except ValueError:
            raw = response.text
            if self.logger:
                self.logger.error("API returned non-JSON HTTP body: %s", raw[:500])
            return {
                "type": text_type,
                "text": text,
                "parse_error": True,
                "error_message": "API 返回的 HTTP 内容不是合法 JSON。",
                "raw_response": raw,
            }

        content = self._extract_message_content(response_json)
        if not content:
            if self.logger:
                self.logger.error("API response missing message content: %s", response_json)
            return self._error(text_type, text, "API 返回内容为空或格式异常。")

        parsed = parse_model_json(content, text_type, text)
        if parsed.get("parse_error") and self.logger:
            self.logger.error("Failed to parse model JSON. Raw content: %s", content[:1000])
        return parsed

    def _extract_message_content(self, response_json: dict) -> str:
        try:
            return response_json["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            return ""

    def _extract_error_detail(self, response) -> str:
        try:
            body = response.json()
            error = body.get("error")
            if isinstance(error, dict):
                return str(error.get("message") or error)
            return str(body)[:500]
        except ValueError:
            return response.text[:500]

    def _error(self, text_type: str, text: str, message: str) -> dict:
        return {
            "type": text_type,
            "text": text,
            "error": True,
            "error_message": message,
        }


def parse_model_json(content: str, text_type: str, text: str) -> dict:
    candidates = []
    stripped = (content or "").strip()
    if stripped:
        candidates.append(stripped)

    fence_match = re.search(r"```(?:json)?\s*(.*?)```", stripped, flags=re.IGNORECASE | re.DOTALL)
    if fence_match:
        candidates.append(fence_match.group(1).strip())

    first = stripped.find("{")
    last = stripped.rfind("}")
    if first != -1 and last != -1 and last > first:
        candidates.append(stripped[first : last + 1])

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            parsed.setdefault("type", text_type)
            parsed.setdefault("text", text)
            return parsed

    return {
        "type": text_type,
        "text": text,
        "parse_error": True,
        "error_message": "API 返回内容不是合法 JSON，已展示原始返回。",
        "raw_response": content,
    }

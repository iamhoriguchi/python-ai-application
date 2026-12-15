"""Gemini API との通信をまとめたモジュール。"""

from collections.abc import Iterator

from google import genai
from google.genai import types
from pydantic import BaseModel


def stream_generate(
    api_key: str,
    model: str,
    system_instruction: str,
    prompt: str,
    temperature: float = 0.7,
) -> Iterator[str]:
    """Gemini にプロンプトを送り、生成テキストを少しずつ返す。"""
    client = genai.Client(api_key=api_key)
    stream = client.models.generate_content_stream(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
        ),
    )
    for chunk in stream:
        if chunk.text:
            yield chunk.text


def generate_json(
    api_key: str,
    model: str,
    system_instruction: str,
    prompt: str,
    temperature: float,
    schema: type[BaseModel],
) -> BaseModel:
    """Gemini に schema の形（JSON）で答えさせ、その型のオブジェクトにして返す。"""
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=schema,
        ),
    )
    if isinstance(response.parsed, schema):
        return response.parsed
    return schema.model_validate_json(response.text or "")


# APIからモデル一覧を取得できなかったときの既定値（2026年12月時点で動作確認済み）
FREE_MODELS = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
DEFAULT_MODELS = FREE_MODELS

# 起動時に選んでおくモデル。最新版（3.7 / 3.8）は混雑して応答に30〜70秒かかることがあったため、
# 安定して数秒で返る 3.5 を既定にする（2026年12月時点の実測）。
PREFERRED_MODEL = "gemini-3.5-flash"

# 文章生成に向かないモデル・使えなくなったモデルを一覧から外すための語
EXCLUDE_WORDS = (
    "embedding", "tts", "image", "audio", "live", "banana",
    "antigravity", "deep-research", "gemini-2",  # 2.x 系は新規ユーザーには提供終了
)


def is_free_model(name: str) -> bool:
    """無料枠（課金設定なしのAPIキー）で使えるのは、正式版の Flash / Flash-Lite 系。"""
    return "flash" in name and "preview" not in name


def is_quota_error(error: Exception) -> bool:
    """無料枠の回数制限（1分あたり・1日あたり）に達したエラーかどうか。"""
    text = str(error)
    return "429" in text or "RESOURCE_EXHAUSTED" in text


def _sort_key(name: str) -> tuple:
    """新しいバージョンを先に、同じバージョンなら Flash を Flash-Lite より先に並べる。"""
    version = name.removeprefix("gemini-").split("-")[0]
    try:
        num = float(version)
    except ValueError:
        num = 0.0
    return (-num, "lite" in name, name)


def is_busy_error(error: Exception) -> bool:
    """モデルが混雑していて一時的に使えないエラーかどうか。"""
    text = str(error)
    return "503" in text or "UNAVAILABLE" in text


def list_models(api_key: str, free_only: bool = True) -> list[str]:
    """APIキーで使えるテキスト生成モデルの一覧を返す。取得できなければ既定値を返す。

    free_only=True のときは、無料枠で使えるモデルだけを返す。
    """
    try:
        client = genai.Client(api_key=api_key)
        names = [
            m.name.removeprefix("models/")
            for m in client.models.list()
            if "generateContent" in (m.supported_actions or [])
            and "gemini" in m.name
            and not any(w in m.name for w in EXCLUDE_WORDS)
        ]
    except Exception:
        return FREE_MODELS
    if free_only:
        names = [m for m in names if is_free_model(m)]
    return sorted(names, key=_sort_key) or FREE_MODELS

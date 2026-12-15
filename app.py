"""AIライティングツール（個人用） - Streamlit + Gemini API"""

import os
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

from gemini_client import (
    DEFAULT_MODELS,
    FREE_MODELS,
    PREFERRED_MODEL,
    generate_json,
    is_busy_error,
    is_quota_error,
    list_models,
    stream_generate,
)
from tools import TOOLS, InputError, Request

load_dotenv(override=True)  # 起動中に .env を書き換えても再読み込みで反映する

PLACEHOLDER_KEY = "your-api-key-here"  # .env.example の仮の値
ENV_KEY = os.getenv("GEMINI_API_KEY", "").strip()
if ENV_KEY == PLACEHOLDER_KEY:
    ENV_KEY = ""


@st.cache_data(ttl=3600, show_spinner=False)
def available_models(api_key: str, free_only: bool) -> list[str]:
    if not api_key:
        return FREE_MODELS if free_only else DEFAULT_MODELS
    return list_models(api_key, free_only)


st.set_page_config(page_title="AIライティングツール", page_icon="✍️", layout="wide")

if "results" not in st.session_state:
    st.session_state.results = {}  # tool.key -> 最新の生成結果
if "history" not in st.session_state:
    st.session_state.history = []  # 生成履歴（新しい順）

# ---------------------------------------------------------------- サイドバー
with st.sidebar:
    st.title("✍️ AIライティング")

    tool = st.radio(
        "ツールを選択",
        TOOLS,
        format_func=lambda t: f"{t.icon} {t.label}",
        label_visibility="collapsed",
    )

    st.divider()
    with st.expander("⚙️ 設定", expanded=not ENV_KEY):
        api_key = st.text_input(
            "Gemini APIキー",
            value=ENV_KEY,
            type="password",
            help=".env の GEMINI_API_KEY が自動で読み込まれます",
        )
        free_only = st.toggle(
            "無料枠のモデルだけ使う",
            value=True,
            help="課金設定をしていないAPIキーは無料で使えます。無料で使えるのは Flash / Flash-Lite 系のモデルです。",
        )
        models = available_models(api_key, free_only)
        model = st.selectbox(
            "モデル",
            models + ["その他（手入力）"],
            index=models.index(PREFERRED_MODEL) if PREFERRED_MODEL in models else 0,
            help="新しいモデルほど高性能ですが、混雑して時間がかかることがあります。遅いときは別のモデルに切り替えてください。",
        )
        if model == "その他（手入力）":
            model = st.text_input("モデル名", placeholder="例: gemini-3.8-flash")
        temp_override = st.checkbox("創造性を手動で調整", value=False)
        temperature = (
            st.slider("創造性（temperature）", 0.0, 2.0, tool.temperature, 0.1)
            if temp_override
            else tool.temperature
        )

    st.caption(f"生成履歴: {len(st.session_state.history)} 件")

# ---------------------------------------------------------------- メイン
st.header(f"{tool.icon} {tool.label}")
st.caption(tool.description)

input_col, output_col = st.columns([1, 1], gap="large")

with input_col:
    request, error = None, None
    try:
        request = tool.render()
        if isinstance(request, str):  # 文字列だけ返すツールは Markdown 表示
            request = Request(request)
    except InputError as e:
        error = str(e)
    clicked = st.button("✨ 生成する", type="primary", width="stretch")


def generate(req: Request) -> dict:
    """Gemini で生成し、表示と保存に必要なものをまとめて返す。"""
    if req.schema:
        with st.spinner("生成中です…（見やすい形に整えて表示するため、出るまで少しかかります）"):
            data = generate_json(api_key, model, tool.system, req.prompt, temperature, req.schema)
        return {"text": data.to_markdown(req.context), "data": data, "request": req}
    # st.write_stream は環境によって pandas の読み込みで失敗するため自前で逐次表示する
    placeholder = st.container(border=True).empty()
    text = ""
    for chunk in stream_generate(api_key, model, tool.system, req.prompt, temperature):
        text += chunk
        placeholder.markdown(text + "▌")
    placeholder.markdown(text)
    return {"text": text, "data": None, "request": req}


def show_result(result: dict) -> None:
    """ツールのテーマに合った形で結果を表示する。"""
    req = result["request"]
    if result["data"] is not None:
        result["data"].show(req.context)
    elif req.view:
        req.view(result["text"], req.context)
    else:
        st.markdown(result["text"])


with output_col:
    st.subheader("出力")
    if clicked:
        if not api_key:
            st.error(
                "Gemini APIキーが設定されていません。"
                ".env の your-api-key-here を実際のキーに書き換えて保存し、ページを再読み込みしてください"
                "（サイドバーの「⚙️ 設定」に直接入力しても使えます）。"
            )
        elif not model:
            st.error("モデル名を入力してください。")
        elif error:
            st.warning(error)
        else:
            try:
                result = generate(request)
                st.session_state.results[tool.key] = result
                st.session_state.history.insert(
                    0,
                    {"time": datetime.now().strftime("%m/%d %H:%M"), "tool": tool, "text": result["text"]},
                )
                st.rerun()
            except Exception as e:  # APIエラーを画面に表示
                if is_quota_error(e):
                    st.error(
                        "無料枠の利用回数の上限に達しました。1分ほど待ってから再度お試しください。"
                        "1日の上限に達した場合は翌日に回復します。"
                        "設定で「gemini-3.5-flash-lite」など Flash-Lite 系に切り替えると、上限に余裕があることが多いです。"
                    )
                elif is_busy_error(e):
                    st.error(
                        f"「{model}」は現在混雑していて使えません。少し待つか、"
                        "サイドバーの「⚙️ 設定」で別のモデル（gemini-3.5-flash など）に切り替えてください。"
                    )
                else:
                    st.error(f"生成に失敗しました: {e}")

    result = st.session_state.results.get(tool.key)
    if isinstance(result, str):  # 以前の版で保存した結果（文字列）にも対応
        result = {"text": result, "data": None, "request": Request("")}
    if result:
        text = result["text"]
        preview, raw = st.tabs(["表示", "コピー用テキスト"])
        with preview:
            show_result(result)
        with raw:
            st.code(text, language=None, wrap_lines=True)
        c1, c2 = st.columns(2)
        c1.download_button(
            "⬇️ Markdownで保存",
            text,
            file_name=f"{tool.key}_{datetime.now():%Y%m%d_%H%M}.md",
            mime="text/markdown",
            width="stretch",
        )
        if c2.button("🗑️ クリア", width="stretch"):
            st.session_state.results.pop(tool.key, None)
            st.rerun()
    elif not clicked:
        st.info("左のフォームに入力して「生成する」を押してください。")

# ---------------------------------------------------------------- 履歴
if st.session_state.history:
    st.divider()
    st.subheader("🕘 生成履歴（このセッション内）")
    for item in st.session_state.history[:20]:
        t = item["tool"]
        with st.expander(f"{item['time']}　{t.icon} {t.label}　— {item['text'][:40].strip()}…"):
            st.code(item["text"], language=None, wrap_lines=True)

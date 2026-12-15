"""ライティングツールの定義。

各ツールは入力フォームを描画し、Gemini への依頼を組み立てる。
新しいツールを足すときは、render 関数を書いて TOOLS に1行追加するだけでよい。

render 関数の返し方は2通り:
- 文字列（プロンプト）を返す → 出力は Markdown のまま逐次表示する
- Request(prompt, schema=...) を返す → Gemini に決まった形（JSON）で答えさせ、
  outputs.py の各クラスの show() でテーマに合った形に表示する
"""

from dataclasses import dataclass, field
from typing import Callable

import streamlit as st

from outputs import (
    CopyIdeas,
    EmailReply,
    IdeaList,
    Output,
    ProsCons,
    Rewrite,
    SnsPosts,
    Summary,
    Translation,
    show_blog,
)


class InputError(Exception):
    """必須項目が未入力のときに送出する。"""


@dataclass
class Request:
    """Gemini への依頼内容と、結果の見せ方。"""

    prompt: str
    schema: type[Output] | None = None  # 指定すると JSON で受け取り schema.show() で表示する
    view: Callable[[str, dict], None] | None = None  # Markdown 出力の表示を変えたいときの関数
    context: dict = field(default_factory=dict)  # 表示に使う入力側の情報（元の文章など）


@dataclass(frozen=True)
class Tool:
    key: str
    label: str
    icon: str
    description: str
    system: str
    render: Callable[[], "str | Request"]  # フォームを描画し、プロンプトか Request を返す
    temperature: float = 0.7


def _require(value: str, name: str) -> str:
    if not value.strip():
        raise InputError(f"「{name}」を入力してください。")
    return value.strip()


def _optional(label: str, value: str) -> str:
    return f"\n{label}: {value.strip()}" if value.strip() else ""


# ---------------------------------------------------------------- ブログ記事
def render_blog() -> Request:
    theme = st.text_input("テーマ・タイトル", placeholder="例: 初心者向けPythonの始め方", key="blog_theme")
    keywords = st.text_input("含めたいキーワード（任意）", placeholder="例: 環境構築, VS Code", key="blog_kw")
    c1, c2, c3 = st.columns(3)
    reader = c1.text_input("想定読者", value="一般の読者", key="blog_reader")
    length = c2.selectbox("文字数の目安", ["約1,500字", "約3,000字", "約5,000字"], index=1, key="blog_len")
    tone = c3.selectbox("文体", ["です・ます調", "だ・である調", "カジュアル", "専門的"], key="blog_tone")
    notes = st.text_area("補足・盛り込みたい内容（任意）", height=100, key="blog_notes")
    prompt = (
        f"次の条件でブログ記事を書いてください。\n"
        f"テーマ: {_require(theme, 'テーマ・タイトル')}\n"
        f"想定読者: {reader}\n文字数: {length}\n文体: {tone}"
        f"{_optional('キーワード', keywords)}{_optional('補足', notes)}\n\n"
        "構成: 魅力的なタイトル(#) → 導入 → 見出し(##)ごとの本文 → まとめ。Markdownで出力してください。"
    )
    return Request(prompt, view=show_blog)


# ---------------------------------------------------------------- メール返信
def render_email() -> Request:
    received = st.text_area("受信したメール", height=200, key="mail_received")
    intent = st.text_area(
        "返信で伝えたいこと（箇条書きでOK）",
        placeholder="例: 日程はOK / 資料は来週送る",
        height=100,
        key="mail_intent",
    )
    c1, c2 = st.columns(2)
    relation = c1.selectbox("相手との関係", ["社外（取引先・顧客）", "社内（上司）", "社内（同僚・部下）", "友人・知人"], key="mail_rel")
    tone = c2.selectbox("トーン", ["丁寧", "標準", "フランク"], key="mail_tone")
    sender = st.text_input("差出人名（任意）", key="mail_sender")
    return Request(
        "次のメールへの返信文を作成してください。\n\n"
        f"【受信メール】\n{_require(received, '受信したメール')}\n\n"
        f"【伝えたいこと】\n{intent.strip() or '（特になし。内容に応じて適切に返信）'}\n\n"
        f"相手との関係: {relation}\nトーン: {tone}{_optional('差出人名', sender)}",
        schema=EmailReply,
    )


# ---------------------------------------------------------------- 要約
def render_summary() -> Request:
    text = st.text_area("要約したい文章", height=250, key="sum_text")
    c1, c2 = st.columns(2)
    style = c1.selectbox("形式", ["箇条書き", "短い文章", "3行まとめ", "見出し付きレポート"], key="sum_style")
    length = c2.selectbox("長さ", ["短め", "標準", "詳しめ"], index=1, key="sum_len")
    text = _require(text, "要約したい文章")
    return Request(
        f"次の文章を「{style}」形式・{length}で要約してください。"
        "重要なポイントを漏らさず、元の文章にない情報は加えないでください。\n\n"
        f"【文章】\n{text}",
        schema=Summary,
        context={"source_len": len(text)},
    )


# ---------------------------------------------------------------- 校正・リライト
def render_rewrite() -> Request:
    text = st.text_area("元の文章", height=250, key="rw_text")
    mode = st.radio(
        "目的",
        ["誤字脱字・文法チェック", "読みやすく改善", "ビジネス向け（敬語）に", "やわらかく親しみやすく", "簡潔に短縮", "詳しく膨らませる"],
        horizontal=True,
        key="rw_mode",
    )
    extra = (
        "誤りだけを直し、文体や言い回しは変えないでください。"
        if mode == "誤字脱字・文法チェック"
        else "元の意図や事実は変えないでください。"
    )
    text = _require(text, "元の文章")
    return Request(
        f"次の文章を「{mode}」の目的で書き直してください。{extra}\n\n【文章】\n{text}",
        schema=Rewrite,
        context={"original": text},
    )


# ---------------------------------------------------------------- 翻訳
def render_translate() -> Request:
    text = st.text_area("翻訳したい文章", height=250, key="tr_text")
    c1, c2 = st.columns(2)
    target = c1.selectbox("翻訳先の言語", ["英語", "日本語", "中国語（簡体字）", "韓国語", "スペイン語", "フランス語", "ドイツ語"], key="tr_target")
    style = c2.selectbox("スタイル", ["自然な表現", "直訳寄り", "ビジネス向け", "カジュアル"], key="tr_style")
    text = _require(text, "翻訳したい文章")
    return Request(
        f"次の文章を{target}に翻訳してください。スタイル: {style}。\n\n【文章】\n{text}",
        schema=Translation,
        context={"original": text, "target": target},
    )


# ---------------------------------------------------------------- SNS投稿
def render_sns() -> Request:
    topic = st.text_area("投稿したい内容", height=120, placeholder="例: 新しいブログ記事を公開した告知", key="sns_topic")
    c1, c2, c3 = st.columns(3)
    platform = c1.selectbox("プラットフォーム", ["X (Twitter)", "Instagram", "Threads", "LinkedIn", "Facebook"], key="sns_pf")
    count = c2.slider("案の数", 1, 5, 3, key="sns_count")
    hashtags = c3.checkbox("ハッシュタグを付ける", value=True, key="sns_tag")
    limit_note = "X は全角140字（半角280字）以内、" if platform.startswith("X") else ""
    return Request(
        f"{platform}向けの投稿文を{count}案、切り口を変えて作成してください。"
        f"{limit_note}プラットフォームの雰囲気に合わせ、{'ハッシュタグも付けて' if hashtags else 'ハッシュタグは付けずに'}ください。\n\n"
        f"【内容】\n{_require(topic, '投稿したい内容')}",
        schema=SnsPosts,
        context={"platform": platform},
    )


# ---------------------------------------------------------------- タイトル・キャッチコピー
def render_copy() -> Request:
    subject = st.text_area("対象（記事・商品・サービスなど）の説明", height=120, key="cp_subject")
    c1, c2 = st.columns(2)
    kind = c1.selectbox("作るもの", ["記事タイトル", "キャッチコピー", "メール件名", "YouTube動画タイトル", "商品名・ネーミング"], key="cp_kind")
    count = c2.slider("案の数", 3, 20, 10, key="cp_count")
    return Request(
        f"次の対象について「{kind}」の案を{count}個、切り口を変えて提案してください。"
        "その中からおすすめのトップ3を理由付きで選んでください。\n\n"
        f"【対象】\n{_require(subject, '対象の説明')}",
        schema=CopyIdeas,
        context={"kind": kind},
    )


# ---------------------------------------------------------------- アイデア・構成案
def render_ideas() -> "str | Request":
    theme = st.text_input("テーマ", placeholder="例: 在宅ワークの生産性を上げる方法", key="idea_theme")
    mode = st.radio("出力", ["アイデアを大量に出す", "記事・資料の構成案（目次）", "メリット・デメリット整理"], horizontal=True, key="idea_mode")
    notes = st.text_area("補足（任意）", height=80, key="idea_notes")
    head = f"テーマ: {_require(theme, 'テーマ')}{_optional('補足', notes)}\n\n"
    if mode == "アイデアを大量に出す":
        return Request(head + "多様な切り口でアイデアを20個出し、4〜6個のカテゴリに分けてください。", schema=IdeaList)
    if mode == "メリット・デメリット整理":
        return Request(head + "メリットとデメリットをそれぞれ4〜6個挙げ、最後に総合的な考察を書いてください。", schema=ProsCons)
    # 構成案は見出しの階層がそのまま伝わる Markdown が見やすい
    return head + "見出し(##/###)レベルの構成案と、各見出しで書くべき要点を Markdown で示してください。"


# ---------------------------------------------------------------- 自由指示
def render_free() -> str:
    text = st.text_area("指示を自由に入力", height=250, placeholder="例: 退職の挨拶文を書いて。在籍5年、感謝を中心に。", key="free_text")
    return _require(text, "指示")


BASE = "あなたは日本語が得意なプロのライター兼編集者です。前置きや挨拶は省き、成果物だけを出力してください。"

TOOLS: list[Tool] = [
    Tool("blog", "ブログ記事作成", "📝", "テーマからSEOを意識したブログ記事を執筆します。",
         BASE + "読者の役に立ち、検索にも強い記事を書きます。", render_blog, 0.8),
    Tool("email", "メール返信", "✉️", "受信メールと伝えたいことから返信文を作ります。",
         BASE + "日本のビジネスマナーに沿った、相手に配慮したメール文を書きます。", render_email, 0.5),
    Tool("summary", "要約", "📋", "長い文章を指定の形式でまとめます。",
         BASE + "事実に忠実で、要点を的確にまとめます。", render_summary, 0.3),
    Tool("rewrite", "校正・リライト", "✏️", "誤字チェック、敬語化、簡潔化などを行います。",
         BASE + "元の意図を保ちながら文章を改善します。", render_rewrite, 0.4),
    Tool("translate", "翻訳", "🌐", "自然な表現で多言語に翻訳します。",
         "あなたはプロの翻訳者です。原文の意図とニュアンスを正確に伝えます。前置きは不要です。", render_translate, 0.3),
    Tool("sns", "SNS投稿作成", "📣", "各SNSに合わせた投稿文を複数案つくります。",
         BASE + "SNSで反応を得やすい、簡潔で魅力的な文章を書きます。", render_sns, 0.9),
    Tool("copy", "タイトル・コピー案", "💡", "タイトルやキャッチコピーを大量に提案します。",
         BASE + "優秀なコピーライターとして、印象に残る言葉を考えます。", render_copy, 1.0),
    Tool("ideas", "アイデア・構成案", "🧠", "ブレスト、目次作成、論点整理を手伝います。",
         BASE + "発想力と論理的な整理力を兼ね備えています。", render_ideas, 0.9),
    Tool("free", "自由指示", "💬", "上にない文章作成を自由に依頼できます。", BASE, render_free, 0.7),
]

"""ツールごとの出力形式（Gemini に返してもらう JSON の型）と、その画面表示。

各クラスは Gemini への「この形で答えて」という指定（スキーマ）を兼ねる。
Field の description は Gemini への説明としてそのまま送られる。

- show(ctx)        : 画面にテーマに合った形で表示する
- to_markdown(ctx) : コピー・保存・履歴に使うテキストを作る
ctx には、表示に必要な入力側の情報（元の文章、SNSの種類など）が入る。

注意: st.dataframe / st.table は pandas を読み込むため、このPCでは使えない。表は Markdown で描く。
"""

import re

import streamlit as st
from pydantic import BaseModel, Field


class Output(BaseModel):
    """構造化出力の基底クラス。"""

    def show(self, ctx: dict) -> None:
        st.markdown(self.to_markdown(ctx))

    def to_markdown(self, ctx: dict) -> str:
        raise NotImplementedError


# ---------------------------------------------------------------- 表示の部品
def copyable(label: str, text: str) -> None:
    """見出し付きの、右上にコピーボタンが出るテキスト枠。"""
    st.markdown(f"**{label}**")
    st.code(text, language=None, wrap_lines=True)


def md_cell(text: str) -> str:
    """Markdown の表のセルに入れても崩れないようにする。"""
    return text.replace("|", "\\|").replace("\n", " ")


def bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


def x_length(text: str) -> int:
    """X (Twitter) の文字数の数え方（全角文字などは2、半角英数字は1）。"""
    light = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
    return sum(1 if any(a <= ord(c) <= b for a, b in light) else 2 for c in text)


# ---------------------------------------------------------------- ブログ記事（Markdown のまま + 記事情報）
def show_blog(text: str, ctx: dict) -> None:
    headings = re.findall(r"^##\s+(.+)$", text, re.M)
    c1, c2, c3 = st.columns(3)
    c1.metric("文字数", f"{len(text):,}字")
    c2.metric("読了目安", f"約{max(1, round(len(text) / 500))}分")
    c3.metric("見出し", f"{len(headings)}個")
    if headings:
        with st.expander("📑 目次"):
            st.markdown("\n".join(f"{i}. {h}" for i, h in enumerate(headings, 1)))
    st.divider()
    st.markdown(text)


# ---------------------------------------------------------------- メール返信
class EmailReply(Output):
    subject: str = Field(description="件名。受信メールの件名に「Re: 」を付けたもの。件名が不明なら内容から考える")
    body: str = Field(description="本文。宛名から結び・署名まで、そのまま送れる形")
    points: list[str] = Field(description="この返信で押さえたポイント（2〜4個、短く）")

    def show(self, ctx: dict) -> None:
        copyable("件名", self.subject)
        copyable("本文", self.body)
        st.caption(f"本文 {len(self.body):,}字")
        with st.expander("💡 この返信で押さえたポイント"):
            st.markdown(bullets(self.points))

    def to_markdown(self, ctx: dict) -> str:
        return f"件名: {self.subject}\n\n{self.body}"


# ---------------------------------------------------------------- 要約
class Summary(Output):
    one_line: str = Field(description="全体をひとことで表す1文")
    summary: str = Field(description="指定された形式・長さの要約（Markdown）")
    keywords: list[str] = Field(description="重要なキーワード（3〜6個）")

    def show(self, ctx: dict) -> None:
        src, out = ctx.get("source_len", 0), len(self.summary)
        c1, c2, c3 = st.columns(3)
        c1.metric("元の文章", f"{src:,}字")
        c2.metric("要約", f"{out:,}字")
        c3.metric("圧縮率", f"{out / src:.0%}" if src else "-")
        st.info(f"**ひとことで：** {self.one_line}")
        st.markdown(self.summary)
        st.markdown("**キーワード：** " + "　".join(f"`{k}`" for k in self.keywords))

    def to_markdown(self, ctx: dict) -> str:
        return f"**ひとことで：** {self.one_line}\n\n{self.summary}\n\nキーワード: {', '.join(self.keywords)}"


# ---------------------------------------------------------------- 校正・リライト
class Change(BaseModel):
    before: str = Field(description="修正前の表現（該当箇所を短く抜き出す）")
    after: str = Field(description="修正後の表現")
    reason: str = Field(description="修正の理由（短く）")


class Rewrite(Output):
    revised: str = Field(description="書き直した文章の全文")
    changes: list[Change] = Field(description="主な修正点（重要なものから最大8個）")

    def show(self, ctx: dict) -> None:
        original = ctx.get("original", "")
        c1, c2 = st.columns(2)
        c1.metric("修正前", f"{len(original):,}字")
        c2.metric("修正後", f"{len(self.revised):,}字", delta=f"{len(self.revised) - len(original):+,}字", delta_color="off")
        copyable("書き直した文章", self.revised)
        if self.changes:
            st.markdown("**主な修正点**")
            rows = [f"| ~~{md_cell(c.before)}~~ | **{md_cell(c.after)}** | {md_cell(c.reason)} |" for c in self.changes]
            st.markdown("| 修正前 | 修正後 | 理由 |\n|---|---|---|\n" + "\n".join(rows))
        with st.expander("🔍 元の文章と並べて比較"):
            left, right = st.columns(2)
            left.markdown("**修正前**")
            left.text(original)
            right.markdown("**修正後**")
            right.text(self.revised)

    def to_markdown(self, ctx: dict) -> str:
        changes = "\n".join(f"- {c.before} → {c.after}（{c.reason}）" for c in self.changes)
        return f"{self.revised}\n\n## 主な修正点\n{changes}" if changes else self.revised


# ---------------------------------------------------------------- 翻訳
class Translation(Output):
    translation: str = Field(description="翻訳文")
    notes: list[str] = Field(description="訳注（意訳した箇所や訳し分けの補足）。特になければ空")

    def show(self, ctx: dict) -> None:
        left, right = st.columns(2)
        with left:
            st.markdown("**原文**")
            with st.container(border=True):
                st.text(ctx.get("original", ""))
        with right:
            copyable(f"訳文（{ctx.get('target', '')}）", self.translation)
        if self.notes:
            st.markdown("**訳注**\n" + bullets(self.notes))

    def to_markdown(self, ctx: dict) -> str:
        notes = f"\n\n訳注:\n{bullets(self.notes)}" if self.notes else ""
        return self.translation + notes


# ---------------------------------------------------------------- SNS投稿
SNS_LIMITS = {"X (Twitter)": 280, "Instagram": 2200, "Threads": 500, "LinkedIn": 3000, "Facebook": 63206}


class SnsPost(BaseModel):
    text: str = Field(description="投稿本文（ハッシュタグは含めない）")
    hashtags: list[str] = Field(description="ハッシュタグ（#付き）。付けない指示なら空")
    aim: str = Field(description="この案の狙い（短く）")

    def full_text(self) -> str:
        return self.text + ("\n\n" + " ".join(self.hashtags) if self.hashtags else "")


class SnsPosts(Output):
    posts: list[SnsPost] = Field(description="投稿案のリスト")

    def show(self, ctx: dict) -> None:
        platform = ctx.get("platform", "")
        limit = SNS_LIMITS.get(platform, 0)
        is_x = platform.startswith("X")
        for i, post in enumerate(self.posts, 1):
            with st.container(border=True):
                st.markdown(f"**案{i}**　<small>{post.aim}</small>", unsafe_allow_html=True)
                st.code(post.full_text(), language=None, wrap_lines=True)
                n = x_length(post.full_text()) if is_x else len(post.full_text())
                if limit:
                    st.progress(min(n / limit, 1.0))
                    unit = "（X換算：全角は2文字）" if is_x else "文字"
                    msg = f"{n:,} / {limit:,} {unit}"
                    st.caption(f"⚠️ 文字数オーバー　{msg}" if n > limit else msg)

    def to_markdown(self, ctx: dict) -> str:
        return "\n\n---\n\n".join(f"案{i}（{p.aim}）\n{p.full_text()}" for i, p in enumerate(self.posts, 1))


# ---------------------------------------------------------------- タイトル・コピー案
COPY_LENGTH_HINT = {
    "記事タイトル": "検索結果で全文が見えるのは、およそ30字前後までです。",
    "メール件名": "スマホの受信一覧で見えるのは、およそ15〜20字です。",
    "YouTube動画タイトル": "一覧画面で目に入るのは、最初の20〜30字程度です。",
}


class CopyIdea(BaseModel):
    text: str = Field(description="案")
    aim: str = Field(description="狙い（一言）")


class TopPick(BaseModel):
    text: str = Field(description="おすすめの案（ideas の中から選ぶ）")
    reason: str = Field(description="おすすめする理由")


class CopyIdeas(Output):
    ideas: list[CopyIdea] = Field(description="切り口を変えた案のリスト")
    top3: list[TopPick] = Field(description="おすすめ上位3つ")

    def show(self, ctx: dict) -> None:
        st.markdown("**🏆 おすすめトップ3**")
        for medal, pick in zip(["🥇", "🥈", "🥉"], self.top3):
            with st.container(border=True):
                st.markdown(f"{medal} **{pick.text}**")
                st.caption(pick.reason)
        st.markdown(f"**全{len(self.ideas)}案**")
        rows = [f"| {i} | {md_cell(c.text)} | {len(c.text)} | {md_cell(c.aim)} |" for i, c in enumerate(self.ideas, 1)]
        st.markdown("| # | 案 | 字数 | 狙い |\n|---|---|---|---|\n" + "\n".join(rows))
        if hint := COPY_LENGTH_HINT.get(ctx.get("kind", "")):
            st.caption(f"目安：{hint}")

    def to_markdown(self, ctx: dict) -> str:
        top = "\n".join(f"{i}. {p.text}（{p.reason}）" for i, p in enumerate(self.top3, 1))
        ideas = "\n".join(f"- {c.text}（{c.aim}）" for c in self.ideas)
        return f"## おすすめトップ3\n{top}\n\n## 全案\n{ideas}"


# ---------------------------------------------------------------- アイデア出し
class IdeaCategory(BaseModel):
    name: str = Field(description="カテゴリ名")
    items: list[str] = Field(description="そのカテゴリのアイデア")


class IdeaList(Output):
    categories: list[IdeaCategory] = Field(description="カテゴリ分けしたアイデア")

    def show(self, ctx: dict) -> None:
        total = sum(len(c.items) for c in self.categories)
        st.caption(f"{len(self.categories)}カテゴリ・合計{total}個")
        cols = st.columns(2)
        for i, cat in enumerate(self.categories):
            with cols[i % 2], st.container(border=True):
                st.markdown(f"**{cat.name}**\n" + bullets(cat.items))

    def to_markdown(self, ctx: dict) -> str:
        return "\n\n".join(f"## {c.name}\n{bullets(c.items)}" for c in self.categories)


# ---------------------------------------------------------------- メリット・デメリット
class Point(BaseModel):
    point: str = Field(description="要点（短く）")
    detail: str = Field(description="補足説明（1〜2文）")


class ProsCons(Output):
    pros: list[Point] = Field(description="メリット")
    cons: list[Point] = Field(description="デメリット")
    conclusion: str = Field(description="総合的な考察・結論")

    def show(self, ctx: dict) -> None:
        left, right = st.columns(2)
        for col, title, points in ((left, "✅ メリット", self.pros), (right, "⚠️ デメリット", self.cons)):
            with col, st.container(border=True):
                st.markdown(f"**{title}**")
                for p in points:
                    st.markdown(f"**{p.point}**  \n{p.detail}")
        st.success(f"**結論：** {self.conclusion}")

    def to_markdown(self, ctx: dict) -> str:
        pros = "\n".join(f"- {p.point}：{p.detail}" for p in self.pros)
        cons = "\n".join(f"- {p.point}：{p.detail}" for p in self.cons)
        return f"## メリット\n{pros}\n\n## デメリット\n{cons}\n\n## 結論\n{self.conclusion}"

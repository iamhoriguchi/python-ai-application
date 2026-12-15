# CLAUDE.md

このファイルは、このリポジトリで作業する Claude Code (claude.ai/code) 向けのガイドです。

## 概要

個人用（利用者は1人）のAIライティングツール。Python、Streamlit、Gemini API（`google-genai` SDK）で作っている。データベースと認証は意図的に入れていない。画面の文言とプロンプトは日本語。

## コマンド

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py          # http://localhost:8501 で起動
```

- pip は `python -m pip` で呼ぶ。このPCでは `pip` コマンド本体の実行がブロックされる（Permission denied）。
- APIキーは `.env` の `GEMINI_API_KEY` から読む（`.env.example` を参照）。起動後にサイドバーの「⚙️ 設定」へ入力してもよい。
- テストとリンターはない。APIキーなしで動作確認するときは Streamlit の `AppTest` を使う。`gemini_client.stream_generate` と `gemini_client.generate_json`（構造化出力のツール用。`schema(**サンプル)` を返す偽物にする）を差し替え、`gemini_client.list_models` も差し替える（差し替えないと、無効なキーで約5秒待たされる）。実行時は `PYTHONPATH=.` を付け、`AppTest.from_file` には絶対パスを渡す。

## 構成

- **`tools.py`**：ツールの一覧。各 `Tool`（frozen な dataclass）は、システム指示 `system`、既定の `temperature`、`render()` 関数をまとめたもの。`render()` は入力欄を描画し、プロンプトの文字列か `Request` を返す。文字列なら Markdown を逐次表示する。`Request(prompt, schema=…, context=…)` なら Gemini に JSON で答えさせ（非ストリーミング）、`outputs.py` の型の `show(ctx)` で表示する。`Request(prompt, view=関数)` は Markdown を逐次表示した後の見せ方だけを変える（ブログ記事で使用）。必須項目が空なら `InputError` を送出する（`_require()` ヘルパーを使う）。ツールを追加するときは、`render_*` 関数を1つ書いて `TOOLS` に1行足す。`app.py` は変更しなくてよい。
  - ウィジェットの `key` はツール間で重複してはいけない。既存のツールはツール名を接頭辞にしている（`blog_`、`mail_` など）。
  - システムプロンプトの多くは、共通の人物設定 `BASE` を土台にしている。
- **`outputs.py`**：構造化出力の型（pydantic の `Output` を継承）。各クラスは Gemini に渡すスキーマを兼ね、`Field(description=…)` はそのまま Gemini への説明になる。`show(ctx)` が画面表示、`to_markdown(ctx)` がコピー・保存・履歴用テキスト。`ctx` は `Request.context`（元の文章や SNS の種類など、表示に必要な入力側の情報）。表は `st.table` ではなく Markdown で描く（pandas が使えないため）。
- **`app.py`**：ツールに依存しない共通の画面。サイドバーにはツール選択、APIキー、モデル・temperature の設定がある。メイン部分は2列で、左で `tool.render()` を呼び、右に出力を表示する。生成結果は `st.session_state.results[tool.key]` に `{text, data, request}` の形で、セッション内の履歴は `st.session_state.history`（新しい順）に保存する。どちらもメモリ上だけに保存される。生成が終わると `st.rerun()` を呼び、保存した結果を通常の表示処理（タブ、ダウンロード、クリア）で描画し直す。
- **`gemini_client.py`**：APIの呼び出しをすべて担当する。`stream_generate()` は生成テキストを少しずつ返す。`generate_json()` は schema の型のオブジェクトを返す。`list_models()` は `generateContent` に対応したモデルの一覧を返し、エラーが起きたら `DEFAULT_MODELS` を返す。`app.py` はこの一覧をAPIキーごとに1時間キャッシュする。

## 環境の制約

- **このPCでは pandas を import できない。** Windows のアプリ制御（Smart App Control）が `pandas._libs.join` の DLL をブロックする。`st.write_stream`、`st.dataframe`、グラフ系の関数など、内部で pandas を読み込む Streamlit の機能は使わない。そのため、ストリーミング出力は `st.empty().markdown()` で自前で描画している。
- `gemini-2.5-*` は新規ユーザーには提供終了、`gemini-flash-latest` などの `*-latest` エイリアスはこのキーでは存在しない（404）。モデルIDは `list_models()` が返すものを使い、既定値は `gemini_client.FREE_MODELS`（動作確認済みのID）にする。
- APIキーは無料枠（課金設定なし）。正式版の Flash / Flash-Lite 系のみ動く。`*-preview` は無料枠では 429 になる。
- 最新の `gemini-3.8-flash` / `3.7-flash` は混雑しやすく、503 や 30〜70秒の遅延が出た。既定は `gemini_client.PREFERRED_MODEL`（`gemini-3.5-flash`、構造化出力で7〜20秒）。実APIで動作確認するときもこれを使う。
- `.env` は起動中に書き換えても再読み込みで反映される（`load_dotenv(override=True)`）。
- 実行環境は Windows 上の Python 3.15。
- Claude がバックグラウンドでアプリを起動するときは `--server.headless true` を付ける。Streamlit の初回メール入力プロンプトなどで止まるのを防ぐため。
- 起動中のアプリはファイルを保存すると変更を検知する。再起動は不要で、画面右上の「Rerun」で反映される。

## 作業ルール

- 返答、コードのコメント、画面の文言はすべて日本語で書く。
- 利用者はプログラミング初心者。説明は専門用語を避けるか、使うときは一言で補足する。
- 新しいライブラリを追加する前に、理由を説明して確認を取る。追加するときは `requirements.txt` も更新し、pandas に依存していないか確かめる（上記の制約のため）。
- ツールを追加・変更したら、`README.md` の機能表も更新する。
- 変更後は、`AppTest` で全ツールの画面が例外なく描画されることを確認してから完了を報告する。
- DB、認証、ユーザー管理、外部へのデータ保存は、明示的に頼まれない限り追加しない。

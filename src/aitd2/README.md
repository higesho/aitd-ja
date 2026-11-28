# アローン・イン・ザ・ダーク2 日本語化 ソース

GOG 版 Alone in the Dark 2 用の `winmm.dll`（ゲームのフォルダの `DOSBOX` に置くと、文を日本語に差し替えて描く）と、訳からデータを作る道具です。

- `dll/` … winmm.dll の本体。`tools/build.py` で作った `dll/aitd2jp.bin`（字の形と訳のデータ）を埋め込み、`build.bat`（Visual Studio の x86 の cl）で組み立てます。`build.bat test` は試験用の仕組み（`AIJP_TEST`）を入れた版を作ります（配布しません）
  - AITD2.EXE は LZEXE で縮めてあるので、DLL が読み込みのときに展開し、字を描く関数と幅を測る関数を書き換えて差し出します
- `tools/pak.py` … ゲームの PAK を読む・書く
- `tools/unlzexe.py` … LZEXE で縮めた EXE を展開する（調べるとき用）
- `tools/layout.py` … 本や手紙・字幕のページの並べ方をまねて、あふれを確かめる
- `tools/extract.py` … 英文を `translation/en/` に抜き出す
- `tools/make_batches.py` / `tools/check_ja.py` … 訳の組を作る・訳を検査する
- `tools/build.py` … 訳から `dll/aitd2jp.bin` を作る（破れた紙の切れ端は、全体の訳から作る）
- `tools/showpak.py` … 組み立てた書類を日本語に戻して表示する
- `tools/make_dist.py` … 配布用の zip を作る
- `tools/iso.py` / `tools/idis.py` … CD 像の中を見る・実行ファイルを逆アセンブルする

必要なもの: Python 3（capstone、Pillow）、Visual Studio。
ゲーム本体（GOG 版）、訳のファイル、東雲フォント（BDF、`font/` に置く）は各自で用意してください。

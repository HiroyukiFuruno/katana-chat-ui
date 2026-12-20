# 0.3.0 への移行

汎用の AiRequest、AiResponse、AiProvider を使う場合と、SDK 型を直接使う場合で影響が異なる。

- ACP の AcpContentEncoder と AcpTransportEvent::SessionUpdate を扱う実装は ACP 5.9、schema 1.25 の型で再ビルドする。
- EguiKucView::render に渡す Ui は egui 0.38 系に揃える。GPUI の Context を使うホストは GPUI 0.3 系に揃える。

## 改行の削除

KUC 0.8.5 は CRLF を1つの書記素として扱う。直後の Backspace と直前の Delete は、ともに CRLF 全体を削除する。旧版では末尾の CRLF に対して Backspace を押すと CR が残っていた。

## Markdown の解釈

Comrak 1.4 への移行に伴い、16入力のうち次の9件で構造またはプレーンテキストが変わる。コピー結果の比較にも影響する。

- crlf-code、cr-code、crlf-html、source-copy では改行を LF に正規化する。
- crlf-inline ではコードスパン内の CRLF を空白1文字にする。
- task-marker-boundary では空白を伴わない `[x]*a*` の先頭をチェックボックスにしない。
- table-pipe-boundary ではバックスラッシュ2個の直後のパイプを列境界として扱う。
- email-entity では `foo&#x40;bar.com` をメールリンクに変換しない。
- strike-mismatch では対応しないチルダの後にある有効な強調を保持する。

各入力の構造とプレーンテキストは [回帰テストの期待値](../../../crates/katana-chat-ui/tests/markdown_contracts/migration.json) に記載する。

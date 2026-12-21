# Linux の画像検査とローカルの証跡保存

## 使い方

自分が内容を確認した checkout と信頼済みの Docker デーモンだけで有効にする。未確認の PR、CI、共有デーモンに信頼できない書き手がいる環境では有効にしない。通常の検証コマンドは従来どおり利用できる。

1. Linux aarch64 の [sccache 0.22.0](https://github.com/mozilla/sccache/releases/tag/v0.22.0) の musl 版 tar.gz を用意する。検査は絶対パスと SHA-256 `cacd62d3ca19167f6ab9a0aeb571bef7b1da368ef008817f3f40074ffa5aceb0` をホストで確認し、コンテナでも展開前に再照合する。
2. `KCU_TRUSTED_LOCAL_CACHE=1` と `KCU_SCCACHE_ARCHIVE` に設定したアーカイブの絶対パスをそのコマンドにだけ渡して `just release-verify` を実行する。CI の環境変数や既存の rustc ラッパーを検出した場合は共有オブジェクトを使わない。
3. 単独測定は画像検査のイメージ `kcu-screenshot-linux-arm64:local` を構築後、同じ環境変数で `python3 -B -m scripts.verification.probe_registry_cache tmp/cache-probe` を実行する。出力先は毎回新しくする。全量検証中はその checkout をマウントしない。結果は `measure.json` と各実行ログに残る。

## 共有範囲

- 取得用 Cargo レジストリとコンパイル済みオブジェクトは別管理。事前検査の取得用キャッシュは checkout、Cargo home、実行イメージの設定とレイヤーで分ける。古い世代の回収時は保存した admission の binding と名前、内容、稼働・停止コンテナ両方からの未参照を確認し、一致する旧世代だけを非強制で回収する。現在のキャッシュや出所不明の volume は残す。
- 画像検査は 7 manifest を取得後にネットワークを無効化し、毎回専用 target でビルドする。Docker Linux aarch64、UID 0 用の `katana-rust-deps-v1-aarch64-0` を `/var/cache/katana-rust` にマウントする。`objects` だけに保存し、同じ領域の `.lock` を排他取得できない場合は通常ビルドに戻す。起動したコンテナ固有のサーバーだけを終了する。
- 対象は crates.io の外部 lib と rlib。自社 crate、プロジェクト本体、proc macro、最終バイナリ、計測や incremental の出力は対象外。既存の cargo-llvm-cov の設定、対象行、画像照合、入力検査を維持する。

## 実測

Linux aarch64、Rust 1.100.1、3 jobs、debug 情報と incremental を無効化。各ビルドは新規 target を使用した。

| 対象 | 上限 | 初回 | 再実行 | 再実行のヒット / ミス | 使用量 |
|---|---:|---:|---:|---:|---:|
| manual-host-egui | 512 MiB | 99.527 秒 | 41.515 秒 | 400 / 0 | 390 MiB |
| manual-host-egui | 1 GiB | 101.737 秒 | 50.499 秒 | 400 / 0 | 390 MiB |
| kcu-linter 単体 | 512 MiB | 7.252 秒 | 3.421 秒 | 39 / 0 | 34,748 KiB |
| 3 ホストの画像検査 | 512 MiB | 788.719 秒 | 782.010 秒 | 0 / 1,393 | 524,448 KiB |
| 3 ホストの画像検査 | 2 GiB | 779.484 秒 | 205.974 秒 | 1,393 / 0 | 1,554,316 KiB |

画像検査には 2 GiB を採用した。512 MiB では egui 単独の依存は収まるが、3 ホストを順に検査すると次回までに必要な依存が追い出された。512 MiB の 2 回はイメージ ID が異なる。ファイルシステムの全 13 層、設定、7 個の lockfile は一致した。2 GiB の 2 回はソース、イメージ ID も同一で、両方とも 15 枚の原画の SHA-256 が基準と一致した。他のプロジェクトによる共有領域の使用や上限変更でヒット率は変わる。

単体測定は同じコンパイラでイメージ ID を変更し、最適化変更時に 39 件すべてが再コンパイルされた。無効時、通常時、競合するプロセスを終了した後の再実行で実行ファイルの SHA-256 が一致した。表の時間に全量検査や依存取得は含まない。

## 保存済み証跡の再利用

手元で明示的に指定した借用 target に限り、同じ checkout の `tmp/verification/managed-runs/<実行ID>/target-evidence.json` の絶対パスを `KCU_VERIFY_PRIOR_RECEIPTS` に指定できる。複数なら OS のパス区切りを使う。

保存元と保存先の内容が一致し、所有者・モード・実パスの検査が通った場合にだけ保存先を再利用する。`reused` が真の記録は以前の保存先を参照するため、その保存先を削除しない。今回の検証結果、終了コード、カバレッジは毎回新たに取得する。

## 開発機の Mac で完了した UI 検査

Mac の標準 pre-push は全量検査に成功すると、表示した `run.json` の隣に `mac-ui.json` を作る。Draft PR の作成後、保守者は次の手順で検査結果をその PR に結び付けられる。実行 ID は `run.json` の親ディレクトリ名を使う。

```sh
python3 -B -m scripts.hooks.mac_receipt "$RUN_ID" --pr "$PR_NUMBER"
python3 -B -m scripts.hooks.mac_receipt "$RUN_ID" --pr "$PR_NUMBER" --publish
```

最初のコマンドで公開内容を確認し、次のコマンドで PR に投稿する。ログ、画像本体、パスは公開しない。ベースと HEAD が変わっていない間に Ready にする。Draft 中のスキップは合格に数えず、Ready 後の実行結果を確認する。

CI はベース側の検査コードで所有者の最新の未編集コメントを確認する。発行から 24 時間以内で、PR、両コミット、ツリー、Apple Silicon、Rust、検査項目、macOS に対応した画像ハッシュが一致する場合に限り、PR の `just ci-ui` の重複実行を省く。実行とログの正当性は保守者の申告に依存する。証跡がない場合や対象のずれ、定義変更、照会失敗時は macOS で検査する。マージ後は常に再検査し、専用ランナーでの実 IME 検査にもこの記録を流用しない。

## OS 別の再実行

実行機の割り当て失敗時は Actions で対象ジョブを指定して再実行する。依存するジョブも再実行される。Linux の計測だけが失敗した場合は `native`、集計だけなら `coverage` を選ぶ。Mac 計測のやり直し時はそれを入力とする Linux 計測も必要になる。

同じ実行 ID の中で GitHub が成功を引き継いだ場合に限り、元のジョブの時刻・実行機・各ステップ、測定対象、ワークフローと成果物を照合する。元の成果物が消失したときは該当する計測からやり直す。集計は毎回 7 件すべての成功、全行到達、未到達 0 を要求する。

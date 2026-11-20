# KCU 0.2.3 再開時の引継ぎ

更新日: 2026-11-21 JST。**人間の指示で中断中。引継ぎの作成は開発・公開の再開指示ではない。**

## 最初に読むもの

1. 最新の人間の指示と、このファイル。
2. 同ディレクトリの `tasks.md`、`proposal.md`、`design.md`、`specs/`。
3. ローカル証跡 `tmp/verification/release-resume-20261119/pause-20261121/FINAL-STATE.json`。
4. 同証跡ルートの `CURRENT-RESUME.md` の末尾。途中のrunning・旧測定値は履歴であり、最新状態ではない。
5. 作業台帳 `~/.codex/hooks/task-state/01a06f58-8c6b-7ae0-a2ba-8a5fb453d179.json`。

以下で証跡ルートを `E = tmp/verification/release-resume-20261119/` と表記する。`tmp/` はGit管理外のこの端末に残した実証跡で、別端末のcloneだけでは取得できない。再生成可能なcacheと混同して削除しない。証跡がない場合は過去の成功を再検証済みと扱わない。

## 保存したGit状態

- repo: `/Users/hiroyuki_furuno/works/private/katana-chat-ui`
- branch: `release/v0.2.3`。新しいworktree・stash・重複セッションを作らない。
- 開発差分の保存地点: `5ea6fd92f6ce395c7a626999189c99b1a1c91e6d`。この引継ぎ文書のコミットはその後に付く。
- 保存時点は未コミット0、stash0、worktree1。masterは `fa33e365dbc898f52f39ab7907c0598325f5be2e` のまま。
- 今回はローカル保存のみ。push・PR作成・merge・公開を行っていない。既存PRやremote状態は再開時にライブ確認して再利用する。古い0.2.1／PR12の前提を現在のHEADへ流用しない。

| 保存コミット | 関心事 |
|---|---|
| `72968232ce908854faf0bd68b54ba58798c9b20b` | 0.2.3向け依存、7 lock、依存評価証跡 |
| `f756e95d7be024d7baf4253f465008374a09e5ba` | provider・3 host入力、回帰検査、native観測example |
| `4dd82484ce8591bf79c5812d624284b5480b2ac1` | KUC共通UI、空貼り付け修正、UI回帰、画像基準 |
| `5ea6fd92f6ce395c7a626999189c99b1a1c91e6d` | 共通coverage/CI導線、OpenSpec、中断時の残条件 |

中断用commitの成功をリリース品質の合格としない。最終source・HEADが変わったため、正式な同一source/package/lock/binaryの検査を回収する必要がある。

## 検証済みの範囲と証跡

| 実施結果 | 証跡（Eからの相対パス） | 境界 |
|---|---|---|
| Core全targets/features 325件、失敗0・ignored0 | `ui-b0-runtime-layout-fix/usage-before-input-tests/core-all-attempt3.json`、同 `.log` | Core単位。全workspace coverageではない |
| fmt/lint/AST最終成功、AST20件 | 同ディレクトリの `fmt-final.json`、`lint.json`、`ast.json` | 最終正式gateの代替ではない |
| 上記33証跡memberと独立HighのSHAをRoot再照合 | `root-ui-b0-final-test-seal-proof.json` | 限定検証の同一性 |
| MacのCPU画像5件 strict成功、Root原画確認 | `ui-b0-root-adoption/strict-mac5/result.json`、`root-eye-observations.json` | 公開app・実vendor通信・実IMEではない |
| Linux 5画面×3 host strict15件成功、実行中source差0、Storybook smoke成功 | `ui-b0-native-capture/strict-final/result.json`、`root-strict-proof.json` | 公開版の対話Storybook受入ではない |
| #27 空貼り付け回帰: red3件中2失敗・非空対照1成功 → green3件 | `issue27-real-regression/focused-result.json`、`root-final-high-pins.json` | 正規公開版consumerは未確認 |

注意事項:

- `core-all-after-root-fix.json` は旧actual101。名前だけで最終成功と取り違えない。
- 初期Linux画像検査は旧goldenとの不一致でactual1。失敗logと、旧hash一致を確認した14原画を保存している。
- 診断15画像の収集器はignored targetまでsource hashに含めたため、診断の前後manifestを正式なsource同一性の証拠に使わない。その後の `strict-final/result.json` はGit列挙の全sourceを前後比較して差0を確認済み。
- 同一シナリオの3 host画像はbytes一致。Rootは5種類の代表原画を実viewし、各hostとの一致をSHAで照合した。新しい単色画像やUsage欠落は確認されなかったが、UIデザイン全体の改善完了とは判断していない。
- 旧source868のMac測定は11,494行・11,329到達・165未到達（約98.564%）で不合格。184未到達という別旧測定と混ぜない。現在HEADのcoverage測定ではない。

## 未完のIssue・上流境界

以下は中断前に取得した状態。再開時はGitHub一次情報で更新する。未検証のままCloseしない。

| 対象 | 残条件 |
|---|---|
| KCU [#22](https://github.com/HiroyukiFuruno/katana-chat-ui/issues/22) | cache保護・cleanup修正の最終検査、正式公開 |
| KCU [#25](https://github.com/HiroyukiFuruno/katana-chat-ui/issues/25) | 0.2.3完全品質、review/CI/公開、同公開版受入、整理 |
| KCU [#26](https://github.com/HiroyukiFuruno/katana-chat-ui/issues/26) | Floem focus修正を最終source・実IME・公開consumerへ再接続 |
| KCU [#27](https://github.com/HiroyukiFuruno/katana-chat-ui/issues/27) | 実装修正・focused回帰は済み。全coverage、公開版consumer・公開工程は未完 |
| KCU [#7](https://github.com/HiroyukiFuruno/katana-chat-ui/issues/7) / [#11](https://github.com/HiroyukiFuruno/katana-chat-ui/issues/11) | 人間が後続版へ延期した既知Linux IME表示2種。解決扱いしないが、今回の先行公開を止める条件へ戻さない |
| Core [#158](https://github.com/HiroyukiFuruno/katana-ui-core/issues/158) / [#161](https://github.com/HiroyukiFuruno/katana-ui-core/issues/161) / [#162](https://github.com/HiroyukiFuruno/katana-ui-core/issues/162) | 入力部品・Card surface・進捗メーターの公開CPU契約。起票と修正公開は別。新しい公開阻止条件へ勝手に拡大しない |
| Floem [#1095](https://github.com/lapce/floem/issues/1095) | 新規の初回Ctrl modifier通知欠落。#7/#11の延期対象ではない |

Floem1095はKCU/Floem本体なしの公開SDK consumerで再現済み。`floem-winit 0.29.5` は初回Ctrl通知が欠け、同じコードの公式 `winit 0.29.15` は正常。raw XKB triggerまでは未観測で断定しない。Floemのmenu/Reopen拡張があるため公式winitへの単純差替えを互換修正とみなさない。証跡: `E/root-sdk-modifier-seal-proof.json`、`E/floem-modifier-handoff/`。

native pointer freshnessの9ファイル案は通常treeへ採用済み、UNIT364件と独立Highは成功。ただし採用後のRust/native実行は未再検証。実PointerMove ack→公開request_paint→同runtimeのfresh frameを既存30秒内で確認し、古いframe・異なる座標・cleanup後の状態を受理しない。証跡: `E/native-adoption/`、`E/native-pointer-fresh-and-closure-proposal/`。observerは採用後rustfmtのみ追加したので、旧候補SHAや旧binaryを現在値へ付け替えない。

## 再開後の実行順

1. **人間から再開指示を受けてから**、最新指示、上記OpenSpec・台帳・Git状態と実行中processを再確認する。既存release branch上で継続し、他sessionと重複実装しない。
2. 7 manifest/lockとActionsの新しい公開更新を調査する。`docs/dependency-update.md` と `issues/25/dependency-update-evidence.json` の採否根拠を再利用し、非互換更新を機械的に強制しない。必要なら正規公開版へ更新し、source/checksumと7 lockを照合する。
3. 独立して進められるcoverage残行とnative freshnessの実検証を進める。上流待ちへ全作業を寄せない。古い診断runnerのsource869b/旧image/旧binary引数をそのまま再実行せず、現在sourceと現在の公式入口へ結び直す。
4. 既存 `rtk proxy just check` を最終sourceで回収する。入口はMac検査→Linux画像→公式coverage。coverage単独は `rtk proxy just coverage`。初めに `Justfile` / `just --list` を確認する。開始したbuild/test/CI/reviewは結果を回収し、失敗と未検証を残す。
5. line coverage100%・未到達0、既存完全gate、Linux実IBus/Mozcで3 hostの入力/表示を同一source/package/lock/binaryで確認する。初回Ctrlの新規失敗を延期済み表示2種の免除へ含めない。本人による実機確認をClose条件に足さない。
6. 最終HEADのDraft PR→レビュー2回→指摘修正・各thread reply/resolve→P0/P1ゼロ→Ready→required CI→mergeの順で進める。merge後のsource/CIも照合する。
7. 既存GitHub Actionsで公開し、registry全5crate・独立consumerを確認する。その同じ公開版appと対話Storybookをbackgroundで自分が起動・操作・描画・終了まで確認する。
8. 担当Issue/OpenSpecを実証拠で更新し、branch-hygieneを行う。実際に公開・受入・整理まで終わった時だけリリース完了とする。

## 維持する禁止事項・承認境界

- 共有desktop/window/keyboard/clipboardを操作しない。専用display/runner/Docker/Xvfbだけを使用する。
- 課金、trial、追加モデルDL、認証・秘密値の取得変更、余計なprovider CLI起動をしない。Claudeの元180秒問題をtimeout延長・承認条件の緩和で解決扱いしない。有償Copilot契約を前提にしない。
- coverageの除外・対象縮小・閾値低下、unsafeなSDK偽装、商用コードへのテスト専用seam、入力/描画の補正で数値を作らない。未回答のcoverage方針質問を許可として扱わない。
- 別repo編集は対象Open Issue・外部編集許可・寄稿規約を確認する。lapce/winitのIssue無効例外は不許可のまま。親Issueを使って拒否を迂回せず、maintainerの公開権限を推測しない。
- 最終リリースへ未公開path/git/patch overrideを残さず、旧ctext0.4.1案を再採用しない。
- 元の単色画像1件だけは原因未確定の独立追跡での公開を人間が承認済み。新しい画像失敗・他の必須受入へ免除を広げない。
- 他chatのread/send/waitはこのsessionでは禁止。Goalと元の開発taskはpausedを維持し、再開指示前に自動実行を戻さない。

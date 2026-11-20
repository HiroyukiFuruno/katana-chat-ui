# 実装と受入

再開時はまず [RESUME.md](RESUME.md) を読む。2026-11-21の人間指示で中断中。

## 既存の実装と公開受入

- [x] 最新人間指示、Issue、OpenSpec、既存差分と公開状態を確認する。
- [x] #22の初期化処理と実Cargo回帰を実装し、共通lease欠落を再現して修正する。
- [ ] 安全性・競合・実Cargo回帰と完全品質ゲートを最終sourceで確認する。
- [x] 7 manifest/lockとActions、major ACP移行の具体的API互換性を評価する。
- [x] 採用する最新互換依存と7 lock、公開source/checksumを照合する。
- [ ] 0.2.3へ更新し、通常commit/pushとDraft PRを作成する。
- [ ] 最終HEAD review2回・各指摘reply/resolve・Ready・required CI・通常mergeを回収する。
- [ ] 既存Actions公開と全5crate、独立consumerを確認する。
- [ ] 同公開版appと対話Storybookをbackgroundで起動・操作・描画・終了し、原画を確認する。
- [ ] #22の実target保護・cleanupを記録し、公開後Issue/OpenSpecと担当branchを整理する。

証跡: `tmp/verification/release-resume-20261119/`。未検証を完了扱いしない。IME #7/#11と歴史的Claude180秒因果は既存の未解決境界を維持する。

## User Review Phase

- [/] line coverage 100%を公開の必須品質ゲートにする。86.72%は途中結果であり受入済みとしない。
- [ ] 未到達行を実際のテストでゼロにし、除外追加・coverage対象縮小・商用ロジックのテスト専用変更で数値を作らない。
- [ ] CIとrelease/pre-pushが同じ100%条件を使用し、低い閾値指定が拒否されることを回帰検査する。

## User Review Phase: UI品質と責任分界

- [ ] 提示された実画面を古いWebアプリのようで公開品質に達していないという指摘として扱う。機械check成功・host間pixel一致だけで外観完成とは判断しない。
- [/] 公開KUC0.6.1とKCUの実sourceで責任を確認した。小型entry132×18固定・Card surface未描画はKUC経路、配置・codeのrole/フォント上書き・diff平文化・composer/ring追加描画はKCU。片側のみの責任と説明しない。
- [/] KCUで先行可能なUI改善とKUCの共有rendererに必要な能力を分けて具体化する。新しい完成themeが存在するとの推測、host固有描画、未承認の別repo編集で回避しない。

証跡: tmp/verification/release-resume-20261119/ui-design-audit/report.md とevidence-sha256.json。ユーザー参照原画: .codex-attachments/.../7416.png。改善実装や公開版視覚受入を完了したとは扱わない。

## コード表示の局所修正

- [x] KUC標準code role・等幅catalog・既存テーマの文書コードサイズを適用し、明示document-codeと本文System設定を保持する。
- [x] glyph/hitと選択advanceを分けたcopy/selection回帰、標準2テーマの等幅性とrun高、明示字体指定を検査する。
- [x] Macの原画3サイズとLinux候補全15/strict再取得全15を確認し、変更領域がcode矩形内だけであることと3host一致を数値照合して期待SHAを更新する。
- [ ] 更新後の最終sourceで既存完全check・必須100%/未到達0・公開後の同版受入を回収する。
- [ ] 操作寸法・diff階層・余白等の全体UI改善を、局所コード表示修正と分けて詰める。

証跡: `tmp/verification/release-resume-20261119/ui-code-fix/`。旧原画・過大コード表示・旧期待SHAの不一致を保持し、期待画像の自動更新や比較条件の緩和で合格させない。

## 共通UIの構成改善

- [x] KUC #158を起票し、公開registry 0.6.1の独立consumerで固定entry描画を6ケース再現する。上流修正・公開は未完了。
- [x] 主送信・停止・出力副操作を44px高へ改善し、compact SVG・disabled表示・usageの非重複を実paintで検査する。
- [x] headerの44px操作、長titleの実測、左右余白と最大lane幅、input/IMEの共通geometryを実装・検証する。
- [x] provider/settingsの全文値と同じ選択作用を保持し、候補末尾までの独立scrollと背後hit抑止を検証する。
- [x] 全出力kindのmetadata/source/statusを構造化し、payload・改行・操作集合の回帰を検査する。
- [x] local details/settings面と追加keyboard操作の実装状況を分け、未実装の範囲を完了扱いしない。settingsは実装済み、details開閉と追加keyboard navigationは未実装で、導入を完了とは報告しない。
- [ ] 統合後に数値契約・入力回帰・原画を確認し、新sourceで完全check、coverage100%/未到達0とnative受入を再回収する。

## User Review Phase: 上流Issueの実施記録

- [/] 自分が未起票の作業を「起票済みか確認する」と言い換えて先送りしない。未実施を明示し、対象公開版・再現根拠と実際の起票URLを報告する。
- [/] KUC #158/#159/#161/#162の実起票結果を保存した。Issue作成、上流修正、正規公開、KCUでの採用・検証は別の実施状態として記録する。

アンチパターン: 自分が起票していないのに状態確認の提案だけで止める。正: 未起票と認め、再現根拠を付けて実起票しURLを示す。検索語: `upstream issue receipt`, `未起票`, `実施状態`。証跡: `kuc-entry-public-repro/`、`kuc-empty-scroll-public-repro/`（共に `tmp/verification/release-resume-20261119/` 配下）。

## 統合後の実再現と是正

- [x] 複数添付時のnormal操作域欠落とshortのMissingComposerBoundsを実再現し、公開composer実測と可視input geometryを共有して修正する。削除も既存typed作用を持つOutline44と全文表示で構成する。
- [x] 長文全選択cut後のinner scroll残留を実再現し、copy/変更各1回・送信0・caret/placeholder可視を通常高/短高・scale1/2で検査する。
- [x] 空flow threadによるpaint/hitの1px差を公開KUC対照で特定し、実childrenの無いthreadを構成から省く。座標補正・比較許容・viewport外hitを追加しない。
- [x] 共通UI185件（添付/Cutのfocused9件を含む）、正式fmt/lint/AST20件、公開API境界4件を回収し、独立High reviewで商用11fileの確定P0/P1/P2が0件であることを確認する。
- [x] 通常のjust checkにも既存100%/未到達0 coverageを必須接続し、実recipe graphと低threshold拒否を含むhook/cleanup unit37件を確認する。
- [ ] この修正と最新7lockを含む同一sourceで完全gate/coverage/nativeを実測する。修正前714sourceの11327行・214未到達・98.11%は不合格の履歴として保持し、新sourceへ流用しない。

証跡: `tmp/verification/release-resume-20261119/ui-attachment-cut-repair/`、`ui-attachment-cut-final-review/ADDENDUM.md`、`ui-boundary-contracts/root-exact-draft-result.json`、`ui-final-dependency-adoption/`、`ui-integrated-quality/full-current-check/hook-quality-result.json`。

公開KUC 0.6.1だけの独立consumerでも空Columnあり/なし・scale1/2を照合し、空ありの厳密検査2件は101、空なし2件は0だった。完全な独立sourceと数値を[KUC #159](https://github.com/HiroyukiFuruno/katana-ui-core/issues/159)へ起票済み。KCUは空sectionを作らない構成で回避し、KUC側の修正・公開を完了とは扱わない。証跡: `tmp/verification/release-resume-20261119/kuc-empty-scroll-public-repro/`。

## 修正後の固定sourceでの測定結果

- [x] 添付・cut修正と最新7lockを含む721 sourceで、完全checkの終了結果を回収した。OpenSpec10件・既存Mac/Linux検査・画像20件の完全一致は通過し、最後のcoverageは11465行中201未到達で実exit1だった。
- [x] 同じsource/compiler/lockのfresh Linux native cohortを専用環境で取得し、起動・操作・描画・正常終了とsource不変を確認した。Storybookはsmoke検査であり、公開版の対話受入とは扱わない。
- [x] 公式LLVM49呼出しの同source matrixを回収した。11468行中11349到達・119未到達、実exit1/admission=false。Linuxで加わる3行を保持し、Mac単体と分母を混同しない。
- [ ] 公開UI操作とadapterエラー伝播の追加回帰を統合し、新しい最終sourceで完全検査・100%/未到達0を再測定する。到達不能と未確定の分類を、除外や合格判定に置き換えない。
- [ ] 正式matrix入口の独立レビュー指摘を修正し、CIの実repo/head/run/artifact対応まで接続・検証する。未適用案のUNIT成功だけで正式CI完成とはしない。

証跡: `tmp/verification/release-resume-20261119/ui-integrated-quality/repaired-final-gates/`、`native-coverage/ui-repaired-current/`、`coverage-residual-721-kuc/`、`coverage-residual-721-outer/`、`coverage-required-gate-proposal-review/`。100%/未到達0は未達で、公開・Issue Closeは未完。

## 742 sourceの実回収とFocusLost修正

- [x] 新しい有意なprivate helper/Markdown契約を検証し、固定742 sourceの完全検査を回収した。OpenSpec0、check1、fresh export3件0、source/7locks不変。Macは11465行中11288到達・177未到達で、100%合格ではない。
- [x] 同sourceのprivate consumerをRust1.97.1でoffline locked buildし、実SDK/IBusで二つのfocus移動を測定した。同window内はcallback後のpaint22〜36がmarked=trueのまま30秒条件で失敗、別windowへの移動は成功。cleanup開始後のpaintは通常観測と分離し、両app自然終了0を記録した。
- [x] 新しい不具合をKCU #26へ実起票した。SDK listener配送とKCUのevent_before_children処理が未接続であることを一次sourceと実ログで特定した。
- [x] SDKのFocusLost/WindowLostFocus listenerからprivate messageとView::updateを通して既存FocusLost処理へ接続し、解除/draft保持/late input/再focus/observer共存を検証する。
- [x] 未公開source3bの同一private consumer/binaryで、同じ専用環境・30秒条件の二つの実IME操作と原画・自然終了を再検証する。最終sourceと公開版の受入は別に残す。
- [ ] 最終sourceの完全品質検査・必須100%/未到達0・review/CI/Actions公開・同公開版consumer/app/対話Storybookを回収してからIssueをCloseする。

742の証跡は `tmp/verification/release-resume-20261119/ui-integrated-quality/post-helper-full-gates/` と `floem-focus-lost-reproduction-742/root-reproduction-proof-v2.json`。旧733 matrixの93未到達を742の集約値として流用しない。現在は追加テストと#26修正を進める次sourceであり、742の結果を新sourceの合格にはしない。

## native測定の正規化と最終依存更新

- [x] 未公開source3b3710…で両focus listenerを実装し、focused26件・形式検査・独立review・実SDK/IBus/Mozcの2操作を回収する。draft保持/再入力/送信0/自然終了と原画6枚は成功したが、完全coverageは11494行中184未到達で失敗した。
- [ ] 公開APIだけのfocus検証exampleを通常sourceへ追加し、型/形式/実入力回帰を検証する。source追加だけを受入済みにしない。
- [ ] 既存2役割を維持し、document extent契約testとfocus exampleを加えた厳密な4役割をbuilder・probe・producer・schema・CIへ結合する。
- [ ] 宣言されたCI imageを実buildし、同版compiler/LLVM・source/全7lock・実binary・全raw・case別自然終了を検証する。私有環境の合格を流用しない。
- [x] clap4.6.9とComrak1.1を意味互換性・正規checksum・MSRV・全lock graphで評価する。clapのみ採用し、Comrakは16公開意味回帰中9差で0.59を維持する。非対象依存の降格は残さない。最終統合gateは未完。
- [ ] 新しい最終sourceで全検査と公式集約を回収し、100%/未到達0・実CI・通常/pre-push/release入口の受入を確認する。
- [ ] 最終HEADのreview・公開・同公開版app/対話Storybook・Issue Closeと整理を完了する。元の単色画像と明示承認された既知2表示不具合の後続追跡を、新しい失敗の免除に拡大しない。

## 残行の再監査と追加回帰

- [x] source3bの公式184残を全function groupへ照合し、追加可能な入力・不変条件・未確定を区別する。分類だけで未到達を減算しない。
- [x] 誤semantic入力hit、Ollama連続stream、行高測定不足、GPUI未合成のNone-range入力、終了済みSDK handleのエラーと許可取消を6件のUNITで検証する。5testfileだけの変更でworkspace全539件・lint/fmt/ASTと独立High reviewを回収する。
- [x] 新probeの本文投影・終了後busy状態への誤期待は初101を保存して訂正する。既存製品DoDや商用コードをテストのために変更しない。
- [ ] 最小3段CI・通常/pre-push/release/preflightの共通入口を実装・実行し、最終sourceの全測定と100%・未到達0を回収する。未適用案のUNITだけで完了にしない。

証跡: `tmp/verification/release-resume-20261119/real-source-hit-negative/final-batch-root-proof.json`、`coverage-residual-source750-readonly/REPORT.md`。539件成功は新coverageや公開版受入の証明ではない。

## 空の貼り付けによる選択削除（#27）

- [x] 公開runtimeの3対照で空貼り付けによる選択削除を実再現し、Issue #27へ起票する。
- [x] 修正前の回帰3テストで空貼り付け2件の失敗と非空対照1件の成功を確認する。
- [x] 空ClipboardPasteのみを無作用にし、同じ3テストの成功を確認する。
- [ ] 最終sourceの形式検査・静的検査・必須100%/未到達0と独立レビューを回収する。
- [ ] 修正版の正規公開後、独立consumerで同じ入力回帰を確認してからIssue #27をCloseする。

証跡: `tmp/verification/release-resume-20261119/issue27-real-regression/`。初回CtrlのSDK modifier欠落と、native検証のpointer後fresh条件は別の未解決作業として維持する。

## 人間指示による作業中断（2026-11-21）

- [/] 「切りの良いところで作業を中断」「未コミットを残さない」の指示を受け、新規実装・公開を停止し、実行中検査を終端まで回収する。未完差分は既存release/v0.2.3のローカル履歴へ保存する。
- [x] Usage公開Text化に伴う入力paint重なりを修正し、全Core325件、fmt/lint/AST20件、Mac画像5件・Linux厳密画像15件を実測成功。Linux画像検査は同一ソース前後不変で、Storybook smokeも成功した。
- [ ] 再開後、最終source/package/lock/binaryを固定して完全品質ゲート・line coverage100%/未到達0・実Linux IME/focusを再回収する。今回の画像・smoke成功を公開版アプリ/対話Storybook/実IME受入へ付け替えない。
- [ ] 初回Ctrl modifier欠落はFloem1095で独立追跡する。既知表示不具合#7/#11の延期を新規不具合へ拡張しない。
- [ ] Core158/161/162の修正・公開、KCUへの採用は未完。現UIをデザイン改善完了としない。
- [ ] 最終HEADのDraftレビュー2回、指摘処理、Ready、required CI、merge、Actions公開、全5crate/consumer、同公開版appと対話Storybookのbackground受入、Issue Closeと整理は未完のまま保持する。

証跡: `tmp/verification/release-resume-20261119/root-ui-b0-final-test-seal-proof.json`、`ui-b0-root-adoption/strict-mac5/`、`ui-b0-native-capture/strict-final/root-strict-proof.json`、`pause-20261121/`。中断用のローカル保存は公開承認・品質ゲート合格・Issue解決を意味しない。

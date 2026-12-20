# 実装と受入

再開時はまず [RESUME.md](RESUME.md) を読む。2026-11-27の人間指示で再開済み。

## 最新の公開範囲（2026-11-28の人間指示）

制御できない外部ライブラリの修正・PR提出・merge・公開はKCUの公開条件にしない。#7/#11は本家対応後取込みの後続IssueとしてOpenで残し、今回のreleaseと完了は#22/#25/#26/#27および既存の必須品質・公開版受入を対象とする。過去の「全Issue Close」や上流公開待ちという記述を、この2件を閉じるまでKCUを止める根拠に使わない。KUCはこの外部依存の劣後方針と区別する。100%/missing0、正式入力・描画、review/CI/Actions公開・同公開版app/Storybook・担当範囲の整理は維持する。

Floem1095の本家修正を含む互換公開版の取込みは後続[#28](https://github.com/HiroyukiFuruno/katana-chat-ui/issues/28)で追跡する。現行adapterの入力回帰と#27の空貼り付けは引き続き先行版で検査する。

## 既存の実装と公開受入

- [x] 最新人間指示、Issue、OpenSpec、既存差分と公開状態を確認する。
- [x] #22の初期化処理と実Cargo回帰を実装し、共通lease欠落を再現して修正する。
- [ ] 安全性・競合・実Cargo回帰と完全品質ゲートを最終sourceで確認する。
- [x] 7 manifest/lockとActions、major ACP移行の具体的API互換性を評価する。
- [x] 採用する最新互換依存と7 lock、公開source/checksumを照合する。
- [ ] 0.3.0へ更新し、通常commit/pushとDraft PRを作成する。
- [ ] 最終HEAD review2回・各指摘reply/resolve・Ready・required CI・通常mergeを回収する。
- [ ] 既存Actions公開と全5crate、独立consumerを確認する。
- [ ] 同公開版appと対話Storybookをbackgroundで起動・操作・描画・終了し、原画を確認する。
- [ ] #22の実target保護・cleanupを記録し、公開後Issue/OpenSpecと担当branchを整理する。

証跡: `tmp/verification/release-resume-20261119/`。未検証を完了扱いしない。IME #7/#11と歴史的Claude180秒因果は既存の未解決境界を維持する。

## User Review Phase

- [/] line coverage 100%を公開の必須品質ゲートにする。86.72%は途中結果であり受入済みとしない。
- [/] KUC 0.8.5・KAL 0.6.0の候補で、既存の正式集計が12,342行中12,342行、未到達0。除外や閾値緩和は追加していない。以降の変更でも再計測する。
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

## 2026-11-27〜28 再開後の実検証

- [x] 保存HEAD285c95cの正式checkを開始し、source874前後不変・actual101として回収する。host-e2e旧期待の7pass/1failを保存し、coverage/nativeへ未到達と区別する。
- [x] Usageの実Textを入力上に置く公開構成に合わせ、E2Eの横並び期待を実rectによる上下非重複・画面内・入力88・主操作44・全文保持へ移管する。初回Clippyの関数39/30行失敗も保持し、helper分離で閾値を緩めずhost-e2eをactual0へ戻す。商品コードは変更しない。
- [x] 既存update-safeで7lockを更新し、7locked metadataと追加38版のregistry checksum/非yankedを照合する。MSRV未宣言3版は不明のまま記録する。
- [x] 初回Ctrlの公式winit修正とforkの修正前source一致を確認し、Floem1095へ根拠・未検証境界を追記する。上流コード編集・公開権限の推測・未公開依存の採用は行わない。
- [ ] 新しい同一source/7lockで完全check・coverage100%/未到達0・native4役割の実結果を回収する。限定E2Eの成功を全品質合格としない。
- [ ] 最終HEADレビュー/CI/Actions公開、公開版consumer/app/対話Storybook、Issue Closeと整理を回収する。

証跡: `tmp/verification/resume-20261127/{full-check,usage-e2e-fix,dependency-adoption,coverage-rca/sdk-ctrl-source-audit}/`。外部コメント: https://github.com/lapce/floem/issues/1095#issuecomment-7221546537 。

## 2026-11-28 計測回収と検証座標の是正

- [x] 同じ874 source/7lockで通常検査・Mac5/Linux15画像・Storybook smokeを通過後、古いPython cache3件で停止したactual2を回収する。生成cacheだけを照合・削除し、guardを緩めずcoverage段を再実行する。
- [x] 再計測actual2/1599.834秒・source前後不変を回収する。新Macは11472行/11306到達/166未到達で不合格。native4役割のbuildは成功したが、focus2caseはpointer座標の不一致で失敗し、Ctrl+Vによるdraft `v`も保持する。自然cleanup終了を受入成功へ付け替えない。
- [x] Floemのon_resizeがcurrent layout_rect更新前に動くことと、同rectがchild unionであることを公開sourceで特定する。検証exampleの同一ViewId/compute_layoutで公開window_originとown sizeを記録し、固定64pxを使わず入力位置を導く修正を行う。
- [x] 受信側の完全geometry/composer/input導出不足という独立P1指摘を修正し、不正receiptを拒否する19件を確認する。型修正後のFloem clippy/check/test54件と独立再レビューP0/P1/P2ゼロを回収する。
- [x] 実document renderer由来のinput-y overflowと通常originへの回復を追加し、既存x対照と合わせ2件成功を確認する。分岐到達の追加を166未到達行の削減実績とは扱わない。
- [ ] 是正後の最終sourceで全Python unit・完全gate・100%/未到達0・実native/IMEを再回収する。修正前288unitや画像だけを新sourceの品質成功へ流用しない。

証跡: `tmp/verification/resume-20261127/{full-check-after-fix,coverage-after-cache-cleanup,collector-authority-fix,native-pointer-origin-rca,flow-input-y-regression}/`。旧Mac測定の必要60object/rawをSHA照合して保持し、使用済みの再生成可能な10GB targetのみ削除済み。

## User Review Phase: 重い再検査の非効率を再発させない

- [/] 最小の実再現で既知失敗を解消してからsourceを固定し、正式検査へ進む順序を `~/.codex/AGENTS.md` へ明文化する。native失敗をunit成功だけで解消扱いしない。人間の最新AGENTS.mdにも同じ規則が反映された。
- [ ] 既存の重い検査入口へ軽量preflightを必須接続し、既知失敗・証跡欠落・古いbinaryで重いコマンドが実際に未起動になることを回帰検証する。毎回の小さい実実行を優先し、自己申告だけの成功stateや複雑な履歴システムで代替しない。
- [x] 同じprivate Docker user/mountで、同一Storybook binaryの同じ保存先への二重保存を先に確認する。既存objectを再利用する場合もregular/non-symlink・size/SHA一致を必須とし、異なるbinaryを上書きしない。`object-preservation-replay/native-bytecopy-llvm/result.json` actual0/1.585秒で0644 objectの実LLVM exportまで確認した。正式preflight・coverageの成功へは付け替えない。
- [ ] 初回Ctrl+Vの実入力を小さいnative検証で確認する。公開SDKのcontrol-character情報を根拠にしたadapter修正の可否を判断し、未観測のC/X/A等へ広げない。modifier偽装・SDK改変・固定座標補正はしない。
- [ ] 上記の最小再現が成功するまで、全体検査・全coverage・native matrixの正式工程を開始しない。既存Justの先頭dependencyとして実preflightを一回実行し、成功時だけ同一呼出しの正式工程へ進む。失敗時は後続未起動、100%/未到達0と正式4役割の条件を維持する。
- [ ] 独立レビューで見つかったCI hand-offの無条件省略と旧target再利用のP1二件を修正し、最終sourceの回帰・再レビュー・実native検証を回収する。dependency cacheと既存binaryの再利用を混同しない。

### 強制入口の実RED回収

- [x] 既知CI4 contextを検証し、macOS2 consumerだけhandoff、Linux2 jobはcontrollerへ進むよう修正する。fresh target/cargo-only cacheとPython直接入口へ是正し、43UNITと独立レビューP0/P1/P2ゼロを回収する。
- [x] 実 `just recheck-admission` を専用Dockerで実行し、source876/7lock前後不変・actual2/506.533秒を回収する。Storybook smoke/interactiveは正常終了、focusは初回Ctrl+Vによるdraft `v`で拒否し、全check/coverage/matrixを追加開始しなかった。fresh targetのcleanup0も回収する。
- [x] 初回入力でlogical/base/textが全て`v`、all-modifiers textが厳密0x16、control/meta/alt/altgr/shiftが全falseであることを同じ実native logで確認する。2回目はControl=trueで正常だったことも保持する。
- [ ] この実測組だけをLinux Floem adapterで貼り付けと分類する最小修正を行い、通常文字・他キー・追加modifier・IMEの回帰を確認する。条件を広げず、同じprivate native入力でgreenを回収してから正式検査へ戻る。

証跡: `tmp/verification/resume-20261127/recheck-admission/REAL-RED-RESULT.json`、`tmp/verification/recheck-admission/1795803091624968000-86480/`。事前検査の実行をcoverage100%や公開版受入の完了へ置き換えない。

### 軽量検査をnative前へ移す

- [x] source876/7lock固定の実native greenを回収し、Storybookとfocus両caseの正常終了、全source後比較・authority・target cleanup成功を確認する。原画もagentが確認し、既知候補窓重なりを解消済みとはしない。
- [x] 後続workspace lintのactual101/724.640秒・source不変を回収する。追加test2関数32/30を責務別に分割し、同じ正規workspace lint actual0と入力境界10test成功を物理log/resultへ回収する。allowや行数閾値は変更しない。
- [x] local/macOSの入口をsettings→fmt/lint/unit/AST→native→正式工程とし、Docker専用Linux入口の契約は維持する。fmtと実clippy、unit、ASTの失敗でnativeが始まらない49UNITを、実Cargo/Docker拒否sentinel環境で確認する。Root回収は15.636秒/actual0/source876不変。
- [ ] この順序の最終sourceで完全品質ゲート・coverage100%/未到達0を回収する。native greenや限定unitを正式集約の代替にしない。

証跡: `tmp/verification/resume-20261127/source-bound-gated-check-1795804816495333000/`、`floem-control-character-audit/{lint-after-test-split,event-boundaries-unit-after-test-split}/`、`recheck-admission/root-quality-prefix-unit-1795806586708978000/`。

### real Cargo fixtureの環境隔離

- [x] ordered-quality-checkのactual1/855.355秒/source876不変を回収する。574件とnative両role/caseは成功したが、guard integrationへ親CARGO_TARGET_DIRが漏れてoutside-root拒否になったことを切り分ける。商用guardは変更しない。
- [x] integration testの親環境保存・無指定fixture環境・cleanup復元を修正し、同じ親target指定でreal Cargo7件と外側19件を成功させる。途中のconfig precedence失敗も保持し、成功ログは上書きされるglobal logからSHA一致で同じartifactへ保存する。
- [x] 安価なcache/保守検査もnative前へ移し、全軽量段ごとの失敗でnativeが未起動となる50UNITを確認する。これは実gate成功の代替には使わない。
- [ ] 更新後の全source/7lockを固定して全体結果・100%/missing0を回収する。

証跡: `tmp/verification/resume-20261127/ordered-quality-check-1795806678852539000/`、`floem-control-character-audit/build-cache-guard-after-parent-target-isolation/attempt2/`、`recheck-admission/UNIT-QUALITY-GATE-20261128.log`。

実回収: `full-check-pointer-origin-fixed/result.json` はactual2/1778.523秒/source874不変。Macは11472/11307/165未到達。停止箇所はStorybookの正常描画/終了後の二回目object copy2におけるcopystat権限エラー。同一binaryのfocus-only recoveryはactual1/25.680秒で、座標ack/fresh paintは通過、初回siblingはCtrl+Vのdraft `v`で失敗、window-blurは実IME確定/取消まで成功。これらを正式品質の合格へ置き換えない。

### selected targetとcleanup協調の再発防止

- [x] complete-prefix-check actual2/1472.238秒/source876不変を回収し、Linux matrixのhardcoded root targetが既存CARGO_TARGET_DIRを無視した失敗と特定した。旧targetの必要証跡は保持する。
- [x] 既存Linux/Just入口の出力先をselected targetへ統一する。未指定の子環境を新規exportせず、非所有target・symlink・outside-rootは実guardで拒否する。UNIT55件とrouting13件が成功。
- [x] 修正した入口の実Docker Storybook smoke actual0/6.194秒/source877不変と、既存workspace/repo両leaseの実exclusive競合拒否を回収した。正式coverage・公開版受入の代替にはしない。
- [ ] 最新source/7lock固定・既存両lease保持で完全品質ゲートを回収し、100%/missing0と正式4役割を満たす。未達は原因と最小再現から対応する。

証跡: `tmp/verification/resume-20261127/recheck-admission/{real-selected-storybook-1795811350413525000,real-selected-target-lease-1795811317666050000,run-matrix-target-routing}/`。同dir `UNIT-RESULT.md` は55件のUNITと実nativeを区別する。

### 独立レビューで発見した継続検査の接続漏れ

- [x] 55 admission UNITが通常保守検査へ未接続だったP1を回収し、Justfile既存repository-maintenance-checkへ同moduleだけ追加した。routing13は既存native discoveryへ接続済みなので重複追加しない。
- [x] 修正が必要になった旧sourceの全体検査を後続正式計測前に停止し、actual143/source877不変として回収した。専用container停止とfresh target volume cleanup0を確認し、検査合格・admission発行へ置き換えない。
- [x] 正規 `just repository-maintenance-check` でhooks/release/admission72件（37.421秒）とsecurity26件が成功した。物理logはtool session94215の全chunkから保存、独立したstarted/source-before receiptがない点はresultへ明記した。
- [ ] 最終sourceの全体gate、正式coverage100/0、公開後の同版受入を回収する。入口の成功で代用しない。

証跡: `tmp/verification/resume-20261127/selected-target-full-check-1795811666686270000/`、`tmp/verification/recheck-admission/1795811889412921000-5731/interrupted-finalization.json`、`tmp/verification/resume-20261127/recheck-admission/permanent-unit-gate-{result.json,log}`。

- [x] 上記永久導線と中断回収の独立再レビューP0/P1ゼロを確認した。正式four-role・100%・公開は未確認のまま維持する（`recheck-admission/independent-review/FINAL-READONLY-REVIEW.md`）。

### formal nativeの別入口に残った固定target

- [x] permanent-gate-full-check-1795812551394792000をactual2/1783.459秒/source877不変で回収した。通常quality・CPU5・Linux15は成功、Mac正式測定は11505/11324/missing181でquality_admission=false。formal native開始前に別caller `native/run.py` がsubject/targetを固定し所有検査で拒否した。同classを全callerで潰せていなかった事実を保持する。
- [x] production initializerの全caller3箇所（Justfile/Linux matrix/formal native）を列挙し、最後のnative入口もselected targetへ統一した。raw parent/symlinkをresolveせず既存guardへ渡し、CIのrelative base/guard rootはcode checkoutではなくsubjectとする。
- [x] 恒久moduleの37 UNIT actual0/8.479秒と、正規保守gate actual0/37.137秒/source不変を回収した。独立レビューP0/P1ゼロ、coverage配下pyc0も確認した。
- [x] 実native CLIの同層最小再現でselected ownershipを通過した。古いsource pinを意図的に与えたため次のsource authorityがrun.py SHA mismatchでactual1となる正しい拒否を確認した。assertion0/5.495秒であり、native成功や全体合格ではない。
- [x] 当該Mac実測100 filesをZIPへ保存し、全entryを原物SHAと照合した。原物も保持し、古いsourceのMac値を新nativeへ合算しない。
- [ ] 同じsourceでformal4roleと100/0を再回収する前に、今回Mac181のcore残行について公式LLVM line/region判定と再現可能性のread-only RCAを詰める。意味のないテスト追加・既知未解消での重い全体再実行を避ける。

証跡: `tmp/verification/resume-20261127/permanent-gate-full-check-1795812551394792000/{result.json,FAILURE-ADMISSION.json,mac-measurement-preservation.json}`、`recheck-admission/native-target-routing/`、`recheck-admission/real-native-entry-routing-1795814813276268000/`、`coverage-rca/current-mac-181/REPORT.md`。

### 同じ未到達を無意味に再計測しないための限定判断

- [x] 既存29object/30raw/profdataだけで公式LLVM22 showを実行し、tree139/flow53の成功regionが正でも`?` error-return lineは0と確認した。Result取り違え・仮のparser値に読み替えない。
- [x] closed ChatUiActionのserdeJSON Errorを有効public入力で構成できないことと、既存API/serde表現を維持する合法なinfallible置換案が現制約にないことを独立設計reviewで確認した。unsafe/fakeSDK/manual JSON/unwrap/line隠しで回避しない。
- [ ] 本人判断待ち: `action.rs`1商用ファイル＋unit2ファイルの未適用patchに限り、unit時の値一致・一回故障注入を適用/検証する例外を許可するか。AGENTS54のため現許可では適用しない。async request acceptedは質問受付であり承認ではない。100%条件は維持する。
- [ ] 許可された場合だけ、既存の正規surfaceからprivate output_handoffの失敗伝播/消費1/不変性/同入力回復を検査する。full root/native/全100の成功と取り違えない。

未適用差分・設計・静的reviewは `tmp/verification/resume-20261127/coverage-rca/infallible-action-design/`。実compile/testは未実行。通常保守gateは現sourceで74+26 actual0、source前後一致。今回のrelease/公開版受入は未完了。

### Issue22の暗黙のcoverage親target作成

- [x] 実workspaceの専用targetで、build0→shared/read-FD保護拒否各3→clean0→再build0→clean0を回収した。追加のtarget/env binding replayでは各clean前の全7 manifest解決先が専用target1個で一致し、実環境・元root参照fileの不変も記録した。通常guard19＋実Cargo integration7も成功。これは全品質/公開/Closeの成功ではない。
- [x] capture.pyだけでなく正式measure_mac.pyも、Root/target/coverage-requiredの親を所有タグなしで作る経路と確認した。leafの実guard初期化後も親はunownedのまま、後のdefault metadata/cleanに拒否されることを実helper・Cargo metadata・現guardの小さい再現で確認した。version queryが書き込むという推測は原因に数えない。
- [x] 両Mac producerで親を既存guardで安全初期化してからfresh leafを作る。ambient CARGO_TARGET_DIRは親の選択として扱い、未指定/relative/absolute、CIのsubject/code分離を保つ。旧untagged rootや必要な証跡へタグを後付け・移動・削除せず、override時は非接触。
- [x] 親/leafの初期化順・実target/environmentを既存receiptとstrict validatorへ束縛する。独立reviewで見つかった測定commandのleaf環境・実時刻順・legacy出力先の照合不足3件も修正し、改竄receiptの拒否を恒久UNITで確認。source/全7lock、cohort fresh、原object/raw、100/0、4roles、CI/CodeAuthorityは維持した。
- [x] 既存恒久gate104件（78＋security26）とconsumer25件がactual0、対象8ファイルSHA前後一致。実小さいdefault/relative/absolute初期化とCargo metadata/guardも成功し、fixtureは回収済み。独立再review P0/P1ゼロ。これは正式coverage/native/公開の成功ではない。

追加証跡: `capture-parent-fix/{consumer-binding-unit/result.json,real-minimal/result.json,FINAL-REVIEW.md}`。商用unit faultの限定許可は未受領のまま。最小再現GREENなしの重い検査開始・古いsourceの成功採用・同じclassの再発を既存receiptで追跡し、期間と分母なしに再発率ゼロと呼ばない。

証跡: `tmp/verification/resume-20261128-issues-continuation/`。商用Rustのunit fault patch許可待ちとは独立した検証infra修正であり、その未許可patchは適用しない。

### 人間FB: 外部maintainerへ我々の都合を押し付けない

- [/] 外部Issue/PRの実物を再取得し、文字重複の再現済みdecoder問題と、Floem旧APIのposition-onlyという仕様制限を区別した。Zed66087・winit4802/4803・Floem1093は公開版・最小再現・既存修正・保守経路相談を記載し、KCU都合の期限や公開義務を要求していない。未merge PRを承認済みと扱わず、未提出のGPUI依存更新/Floem fork PRも提出済みと呼ばない。
- [/] design.mdへ再現根拠、仕様と改善要求の区別、maintainerの採否・保守・公開判断の尊重、期限要求・反復催促の禁止と具体例を固定した。今回、外部Issue/PRへの新規投稿・編集は行っていない。
- [/] 人間指定の「不具合ではないか／根拠／最小再現／試験修正前後／該当PR」を基本形式とし、未確認範囲と相談を加えた報告テンプレートをdesign.mdに固定した。修正版の非再現を未測定で補わず、未提出PRや別回帰のPRを当該修正PRとして示さない。
- [/] 未提出のGPUI依存更新とFloem対応を、提出済みPR61/4803のreview・公開待ちと分離した。続く人間指示により、外部側の対応・提出を先行公開条件にせず、#7/#11の後続範囲へ移した。未提出を公開済み・提出済みと呼ばない。
- [/] 本家対応後の正規公開版source/checksum・互換graph照合、最小再現・実IME・描画の再検証、取込み版公開は後続#7/#11へ分離した。先行公開を止めず、未検証でCloseしない。撤回済案・拒否済例外・未公開依存を使わない。これは外部不具合の解決完了ではなく、追跡先の分離である。

## 2026-12-19 最新依存・検証ライフサイクル

外部後続#7/#11/#28を公開条件へ戻さない。今回の公開対象には#31の一時出力ライフサイクルも含む。旧sourceの数値を新sourceへ流用しない。

- [x] 公開KUC0.8.3、ACP5.9/schema1.25、egui0.38.1、GPUI/platform0.3、Comrak1.4へ移行し、全7lockを更新する。専用接続口の型変更はPUBLIC-API-IMPACT.mdで区別し、公開版番号の方針は確認中とする。
- [x] Rust1.100.1/LLVM23.1.5/cargo-llvm-cov0.9.4を同じ実compiler・公式asset checksum・小さい実LLVM JSONで確認し、CI/native/verifierの契約へ反映する。global CLI/default toolchainは変更しない。
- [x] ACP84 UNIT、core/3adapter/Storybookの最小test-checkをRust1.100.1で回収する。後続分割を含むcore/adapterの全UNITと正式native受入は別に残す。
- [x] 全言語200行gate、201行負例、型定義/schema、未知形式、symlink拒否、commit/lint/CIを接続する。変更対象の実測0違反と全域の既存残件を区別する。
- [x] #31のhost/volume所有・保存・回収を実装し、実Docker成功/実コマンド失敗/参照container、host/nativeの実SIGTERM143で証跡保持とown resource回収を確認する。
- [x] CodeAuthorityを新helperへ同じ強さで拡張し、相対importの改変拒否を検査する。新helperを既存のsource/checksum保護から除外しない。
- [ ] 同じ最終sourceの既存完全品質検査・line100%/未到達0・実native/画像・全7manifestを回収し、#31の正規全量入口で最後の利用後回収まで確認する。
- [ ] 最終HEAD Draft review2回・指摘reply/resolve・P0/P1ゼロ・Ready・required CI・merge、既存Actions公開、全5crateと独立consumerを確認する。
- [ ] 同公開版appと対話Storybookを専用background環境で起動・操作・描画・通常終了し、原画を確認してから担当IssueをCloseし整理する。

証跡: `tmp/verification/resume-20261219/`。変更対象のline gate成功、型検査、少数の実resource検証を、完全coverage・IME・公開版受入の完了としない。

### 2026-12-19 同層の実失敗を先に解消

- [x] 全独立manifest compile、Clippy/AST/fmt、Storybook21 UNITを回収。GPUI0.3の公式platform feature移管と非同期open_windowへ対応する。
- [x] 正規native事前検査のStorybook両case正常終了を回収。focus sealのproducer12/verifier13不足を回帰REDで特定し、observationsを登録、実binaryで同seal/IBus focusだけの最小replayを成功させる。正式一式の合格とはしない。
- [x] HTTP応答close漏れを3経路のREDで固定して修正。通常保守146件、警告をerrorにしたentry62件、変更実装566件/200行違反0とdiff checkを回収する。
- [/] 推奨案提示後の「進めて」を受け、0.3.0で専用SDK型とMarkdown9件の意味変更を採用する。
- [ ] 同sourceの正式native/全品質/100%/公開/同公開版受入を実施する。

最新の実receipt・失敗層・再開手順は `tmp/verification/resume-20261219/CURRENT.md`。外部#7/#11/#28の公開待ちをKCUの公開条件へ戻さない。

### 2026-12-19 #31の残るmatrix/optional IME経路

- [x] default Linux matrix/smokeを実行単位の所有volumeへ移し、同じrun-checks・15ケースを維持した。optional IMEはbuildから入力検証までtargetを維持し、最後のalways工程で保存検証後に既存guardから非force回収する。共有registryは区別する。
- [x] 関連UNIT35件、実Docker資源fixtureの成功0/失敗17/SIGTERM143、実run-matrix.sh Storybook smokeのexit0・source不変・実ELF保存SHA・専用2volume除去を確認。今回のhost routing targetも既存guarded cleanで消滅を確認した。
- [x] 変更実装573件の200行違反0、diff check成功。既存repository-maintenance-checkは46＋13＋88＋26＝173件成功。確認操作で生成した4件のbytecodeによる初回拒否は記録し、生成物を除去して同じgateを再実行した。検査は緩めていない。
- [ ] 最終sourceの完全coverage・15枚画像・3host実IME・公開版受入は未完。前記smoke/資源fixture/UNITだけで#31やリリースを完了扱いしない。

証跡: `tmp/verification/resume-20261219/matrix-entry-smoke-attempt1/`、`matrix-volume-real-attempt1/`、`post-matrix-maintenance/`、`post-matrix-maintenance-attempt2/`。外部ライブラリの公開は先行公開条件ではなく、元patch指定と最新公開契約の変更判断とは分離する。

### 2026-12-19 最新GPUIの実runtime診断

- [x] 正規GPUI/platform0.3・KUC0.8.3をprivate Dockerで実buildし、同ELFで実IBus/Mozcの確定1/送信0/取消後2source marked=false・draft保持を確認。source/7lock/binaryの不変を照合した。
- [x] 同保存ELFのPID/WM_PROTOCOLSを照合したWM_DELETEで、30秒内の自然終了0を確認。入力のTERM回収と正常終了の別runを混同しない。必要ELF・画像・trace保存後、fresh2volumeの非force回収を確認した。
- [x] 初回runnerのUID0指定でMozc変換が動かない設定不備を、専用uid成功→UIDだけrootへ戻す失敗対照とroot mozc_server exit255で切り分けた。診断runtimeを専用uidへ修正し、GPUIの新不具合や過去単色1件の原因としない。
- [ ] これは単独GPUI・未公開候補の診断。最終sourceの正式3host/全画像/100%/公開版受入・Issue Closeは引き続き未完。

証跡: `tmp/verification/resume-20261219/gpui-private-diagnostic/RESULT.md`。Markdownの16入力/9期待値・0.3.0への移行は未承認のまま変更していない。

### KUC 0.8.5 への更新と再検査

- [x] 公開パッケージのSHA-256と全7 lockのregistry・checksumを照合し、入力・描画・エラー回復の限定回帰を実行する。
- [x] 専用Linuxで共有ファイルの時計差とStorybook初回提示前の単色を再現し、判定基準を維持して保存経路と描画待ちを修正する。
- [ ] 更新後の同一ソースで全品質ゲート、100%・未到達0、各ホストの入力・画像検証と公開後の確認を完了する。

### Linux画像検査と証跡保存

- [x] unittest の探索と同じ方法でテスト補助モジュールを読み込み、13件を実行した。
- [x] 3ホストを release でビルドし、実際に起動したバイナリ、Storybook、単体テスト実行ファイルの保存を確認した。5画面×3ホストのSHA-256が既存基準と一致し、専用volumeの回収を確認した。
- [ ] 公開版の操作確認は候補版の画像検査と分けて記録する。

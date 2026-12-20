## ADDED Requirements

### Requirement: external library followups do not block KCU publication
こちらで公開を制御できない外部ライブラリの修正・PR提出・merge・公開をKCU先行公開の必須条件にしてはならない MUST。既知の外部依存表示問題#7/#11および初回Ctrl通知の互換公開版取込み#28は、本家対応後取込みの後続IssueとしてOpenで維持 MUST。KUCはこの外部依存の劣後方針と区別 MUST。KCU自身の必須品質・現行adapterの入力回帰・公開版受入を省略してはならない MUST。

#### Scenario: a deferred upstream fix is not published
- **WHEN** #7/#11の修正済み互換公開依存はまだ取得できないが、KCUの既存必須品質と公開前検査はすべて成功している
- **THEN** 当該外部公開やIssue Closeを待たず、レビュー・CI・既存Actions公開・同公開版受入へ進める
- **AND** 既知問題は未解決で後続Issueに残し、解決済みと報告しない

#### Scenario: a new KCU failure is found
- **WHEN** 必須検査でKCU側の新しい入力・描画・品質失敗を検出する
- **THEN** 外部依存の劣後を理由に免除せず、最小再現と修正・再検証を行う

#### Scenario: the canonical corrected dependency becomes available
- **WHEN** 本家修正を含む正規registry版と互換依存経路を取得できる
- **THEN** 後続Issueでsource/checksumと再現の修正前後を検証し、同sourceの実IME・原画・既存品質を確認して取込み版を公開する
- **AND** 公開版の受入を確認するまで後続IssueをCloseしない

### Requirement: mandatory complete line coverage
公開前のworkspace/all-featuresのRust line coverageは100%、未到達行は0でなければならない MUST。通常検査、pre-push、CI、releaseは同じ条件を使用 MUST。対象除外、分母縮小、低い閾値overrideで受入を成立させてはならない MUST。

#### Scenario: threshold is lowered
- **WHEN** 実行者がCOVERAGE_MIN_LINES=99を指定する
- **THEN** coverageはRust検査を起動する前に失敗し、100%条件を緩和しない

#### Scenario: coverage is incomplete
- **WHEN** 最終測定に未到達行が1行以上残る
- **THEN** 品質ゲートが失敗し、公開とIssue Closeへ進まない

#### Scenario: coverage is complete
- **WHEN** 最終sourceの既存全対象・全featureで未到達行0を実測し、他の必須検査も成功する
- **THEN** 最終HEADのreview・CI・GitHub Actions公開と同公開版受入へ進める

### Requirement: reproducible native coverage inputs
native補完測定は既存StorybookとFloem appを維持し、document extentの契約testと公開APIのfocus検証exampleを加えた4役割を検査 MUST。各実Cargo artifactのname・kind・manifest・source、同版compiler/LLVM、全7lock、binary・全raw profile・自然終了を最終sourceへ結合 MUST。対象除外やcounterの独自集約で100%を成立させてはならない MUST。

#### Scenario: Mac measurement is complete but below the threshold
- **WHEN** 全検査・source照合・公式export・profile保存は成功し、Mac単体の100%条件だけが失敗する
- **THEN** 元の失敗を維持したまま、完全性を検証した測定物でnative補完を開始できる
- **AND** 他の検査失敗・保存欠落・source不一致では補完物を受理しない

#### Scenario: focus composition is transferred and cancelled
- **WHEN** 専用displayの実SDK/IBus/Mozcで同window内と別windowへのfocus移動を行う
- **THEN** callback後のfresh frameで未確定状態が解除され、下書き保持・送信0・再入力・自然終了を確認する
- **AND** 同じ計測binaryが生成したcase別rawを全て保持し、既存30秒条件を緩めない

#### Scenario: CI creates its native environment
- **WHEN** CIが宣言されたDockerfileと一次baseから専用環境をbuildする
- **THEN** 実image IDを回収して以後の実行へ固定し、私有image・共有desktop・認証情報を必要としない
- **AND** 新環境の検証結果を、過去の私有環境と同一の実行だったとは扱わない

#### Scenario: final combined coverage is accepted
- **WHEN** 最終sourceのMacとnative全対象を公式LLVMで集約し、同じ公式JSONで100%かつ未到達0を得る
- **THEN** 他の必須検査・実CIの結果も回収して正式入口の受入を判断する
- **AND** 案のunit成功や過去sourceの測定だけで正式入口・公開版受入を完了扱いしない

#### Scenario: a required producer or check does not succeed
- **WHEN** 同じCIの測定producerまたは既存必須jobが失敗・skip・cancelとなる
- **THEN** 最終coverage jobは必ず起動して非0で拒否し、欠落した測定を他の結果で代替しない
- **AND** 測定段の正常終了を100%の品質合格とは扱わない

#### Scenario: interactive Storybook exits normally
- **WHEN** 同じ計測binaryを専用displayで無引数起動し、描画後に通常のwindow closeを要求する
- **THEN** 既存30秒内の自然終了0と当該caseの全rawを保持する
- **AND** 既存smokeを維持し、強制終了の成功や過去版の操作記録を対話起動の代わりにしない

### Requirement: empty clipboard paste preserves the editor
共通runtimeの空ClipboardPasteは無作用でなければならない MUST。下書き・選択・未確定文字を保持し、DraftChangedと送信を発行してはならない MUST。通常Textと非空ClipboardPasteの既存編集契約は維持 MUST。

#### Scenario: empty clipboard is pasted into selected or composing text
- **WHEN** 文字列を選択中、または実公開runtimeでIME未確定文字を保持中に空ClipboardPasteを渡す
- **THEN** 下書き・UTF-8選択範囲・未確定文字を保持し、変更通知と送信を発行しない
- **AND** 公開renderと実hitを使う入力回帰で検査し、修正版の正規公開後も独立consumerで確認する

#### Scenario: nonempty clipboard replaces selected text
- **WHEN** 選択中の文字列へ非空ClipboardPasteを渡す
- **THEN** 選択範囲を一度置換し、変更通知1回・送信0・UTF-8選択範囲の整合を維持する

# Design

## 必須のcoverage条件（最新人間指示）

workspace/all-featuresのline coverageは100%、未到達行は0を公開必須条件とする。通常のcoverage、pre-push、CI、releaseの共通入口で強制し、閾値overrideによる低下を拒否する。86.72%は変更前の実測であり新しい受入条件を満たさない。テスト除外や対象縮小、テスト専用の商用ロジック変更で達成扱いしない。

アンチパターンは「既存閾値を通過した86%を公開準備完了とする」「除外で100%へ揃える」。正しい手順は未到達行をファイル・機能別に特定し、実際の成功・失敗・境界入力を検査し、最終sourceの完全ゲートで100%と未到達0を回収する。検索語: coverage 100, fail-uncovered-lines, 必須品質ゲート。

coverageは最初にworkspace/all-featuresの全検査を診断無効で通常実行し、標準の事前cleanupで古いprofileを除去する。続いて同じsourceで3 adapterの診断環境を明示的に有効にしたunit検査を実行し、`--no-report`で新しい実profileを追加する。最終reportだけで100%・未到達0を判定する。通常環境での全対象を削らず、表示レポートと閾値判定には同じprofile集合を使用する。

Cargo producerはmetadataで得た7 manifestの実targetを初期化する。新規または空のrepository内directoryだけへCargo標準CACHEDIR.TAGを書き、既存の非空・不正タグ・source・Git metadata・外部・symlinkは拒否する。初期化同士は専用exclusive lockで直列化する。

通常Cargoの既存shared leaseは維持する。standalone initializerも共通build-cache lockのshared leaseを取り、指定された子commandが終了するまで保持する。Linux画像取得entry pointはこのwrapperから再実行し、Docker処理とreport書込みをlease内に置く。cleanupは従来どおりnonblocking exclusive leaseとopen-file/Git内容検査に従う。

依存更新は公開source/checksumと7 lockを照合し、直接依存を最新安定版へ移行する。旧ACP3.6維持案は最新安定版のみをサポートする人間指示により採用しない。現candidateはACP5.9/schema1.25、KUC0.8.5、Comrak1.4へ移行しているが、SDK専用接続口の公開型とMarkdown9ケースの意味が変わるため、0.3.0で移行する。詳細は [移行ガイド](migration-0.3.md) に示す。旧版専用互換層、期待値の無断更新、未検証の互換性保証で解決しない。

旧ctext0.5.0単独への差替え案は採用しない。現candidateのGPUI0.3/platform0.3は正規registryのzed-xim/zed-xim-ctext0.3へ接続する。報告された実byte列の旧decoder重複と新版非再現、選択lockのchecksum一致は確認したが、KCU実GPUI IME・原画・公開consumerの成功とは区別する。winit/Floemの候補窓表示を含む後続Issueも、decoder単体成功だけでCloseしない。

2026-11-28の人間指示により、制御できない外部ライブラリの修正・PR提出・merge・正規公開はKCU先行公開の条件にしない。既存#7/#11を「本家対応後の取込み」の後続Issueとして維持し、未解決のまま優先度を下げる。外部依存の新公開がないことや当該IssueがOpenであることを、今回のrelease/完了停止理由に戻さない。新規KCU不具合、100%/missing0、正式native入力、review/CI、Actions公開と公開版app/Storybookの受入は引き続き必須とし、既知表示2件の失敗と区別する。KUCの修正・公開はこの外部依存の劣後方針とは別に扱う。

Floem1095の本家修正版取込みもKCU #28へ分離し、外部SDKの公開を先行release条件にしない。現行adapterの初回Ctrl+V分類・通常文字・IME・空/非空貼り付けの実回帰はKCU側の必須検証として残す。#28の劣後を現行入力の失敗を免除する理由にしない。

## UI品質の是正フィードバック

表示が成立し同一frameが3hostへ渡ることは、見た目の完成の証明ではない。ユーザーが提示原画を受け入れ難いと指摘した事実を、機能テストやcoverageの成功で上書きしない。旧KUC0.6.1当時の調査ではentryが132×18固定、Cardに通常surfaceがなく、KCUにも独自code role/比例幅設定/diff全文連結があった。現candidateはKUC0.8.5へ移行しており、旧調査を現版の不具合証明へ読み替えない。KUC標準部品の構成で直せる範囲と公開描画契約の不足は実sourceで分け、全体のデザイン完成や公開版受入をバージョン更新だけで宣言しない。

アンチパターン: 『pure KUCだから外観も完成済み』『サイズDTOを増やせば固定描画も変わる』『新themeへ切り替えれば解決する』。正しくは実際に呼ぶ公開rendererのpaint/measure/hit契約、字形・コード表示、操作領域、階層と余白を検証して改善対象を確定する。別repoに必要な修正はIssue/外部編集許可/既存担当・寄稿手順を守る。新しいhost固有paintやconsumerフォント回避を追加して共有UI能力の不足を隠さない。検索語: UI品質、2026、132x18、KUC core、code role、monospace。

### コード表示の局所修正

fenced codeは公開KUCのcode text/font roleを使用し、言語情報をaccessibility labelに保持する。独立code rendererは既定monospace catalogを使い、本文System rendererは維持する。KUCの文書描画が参照するdocument-codeが未指定の場合だけ、呼び出し元の既存code FontTokenをその名前へコピーする。明示document-codeを上書きせず、新しい字体候補や配色を追加しない。

リンクhitのglyph幅と選択advance幅は異なる契約なので同幅を要求しない。実canvasのglyph左右端とhitを厳密照合し、hitのadvance内包含、選択画素のadvance内限定、全文とcode-only copyの保持を検査する。標準light/darkの選択run高と等幅性、明示document-codeの保持も回帰化する。

原画のagent確認と自動の変更領域検査により、3サイズでコード矩形内だけの変更、empty/thinkingの完全不変、Linux全5ケースで3host一致を確認して期待SHAを更新する。画像の完全一致、viewport、対象数、30秒条件は維持する。これはコード表示の修正であり、操作部品・diff階層・余白を含む画面全体のデザイン完成ではない。

### 共通UIの構成と入力geometry

headerは公開rendererの実descendant境界から高さを求め、左右16pxと最大560pxの会話laneを同じprivate geometryで扱う。新規会話・履歴・主操作・設定入口には実44pxのButtonを使う。providerと設定値の全文は別のWrap Textへ置き、固定entryへ高さだけ指定する回避はしない。固定entry能力はKUC #158で独立追跡する。

設定と候補は共有runtimeのprivate表示状態で切り替える。既存のvendor/control ID・raw value・typed actionを保持し、現surfaceで無効または削除された選択肢は古いframeからもdispatchしない。通常の選択面は独立ScrollAreaで背後会話を除き、入力欄の内部scrollとは分離する。公開enumやsurfaceの必須fieldを増やさない。

短高ではheader・全会話または選択面・composerをin-flow Columnへ並べ、外側のScrollAreaで辿る。Columnの自然高は公開KUCがusizeで合算するため、全会話をu16の絶対位置へ押し込まない。composerの原点は実TextAreaのdocument hitから求める。空のlayout containerにはhitがないので、そのIDがあると推測して位置を取得しない。選択面の初期位置は実測headerと同じ明示geometryに従う。入力開始時には入力欄とcaretを可視領域へ戻す。

TextSurfaceのlayout・caret・preeditはsignedなglobal座標を維持し、描画だけを既存underlay付きlocal Canvasへ行い、可視intersectionを公開blitで戻す。sourceの行位置はCanvas契約のphysical scaleへ変換する。返すinput hitとviewport clipには同じintersection式を使う。内部scroll分はglyphとlayoutの両方へ反映し、通常の正位置描画では変更前の全pixelと一致させる。

messageは既存role labelを見出しへ、status・本文・thinking等を別の階層へ投影する。実測した全in-flow descendantと上下paddingから行高を得る。本文の元ID/sourceを幅付きColumn内に保持し、本文自身のwidthだけでhitの幅も変わると推測しない。末尾のhit outsetを含めてlane内へ収める。

outputは種類・summary・path等のmetadata・元source・status・操作を分ける。Diffの前後sourceは現段階で常時全文を保持する。private details開閉と追加keyboard navigationは、この構造化だけで実装済みとしない。全体の機能回帰・原画確認・完全品質ゲート・同じ公開版の受入は、各componentのfocused成功とは別に回収する。

## 実SDK入力を再現できるnative測定

FloemはviewのFocusLostとWindowLostFocusを別に配送する。双方を同じprivate updateへ接続し、KUCの既存FocusLost処理を共用する。Continueを返して既存observerを妨げず、二重通知・遅着IME・再focusの契約を保持する。未公開source3b3710…では両実IME操作が成功したが、公開版と最終依存更新後の受入を代替しない。

focus検証のプログラムは公開mount APIだけの通常exampleとして管理し、商用コードへ検証専用の入力口を増やさない。既存Storybook/Floem appとdocument extent契約testを維持した4役割について、Cargoの実artifact identityとsource・全7lock・compiler・全rawを照合する。example/testには既定の対象境界を使用し、新しい除外で計測不能なconsumerを隠さない。

Mac単体の閾値失敗を成功に変えず、全検査と測定保存が成功した場合だけnative補完へ進める。最終の受入には、同じ公式LLVM JSONによる100%/未到達0と実CIを要求する。共通入口は通常sourceへ実装済みだが、100%・native全役割・実CI・公開の受入は未完であり、完了扱いしない。

CIは宣言されたDockerfileと一次baseから必要なGUI/フォント/IBus/Mozc環境をbuildし、取得した実image IDを固定する。ローカル比較用imageの輸送や新registry公開を条件にしない。共有display・利用者のkeyboard/clipboard・provider認証は使用せず、検証自身が起動・入力・描画・終了を回収する。

### 共通の測定とCIの実行順

既存CIにMac測定、Mac測定成功後のnative測定、最終集約の3段を置く。測定段の正常終了は全検査・保存・照合の完全性であり、100%の品質合格ではない。最終集約だけが同じ公式JSONの100%・未到達0を判定する。過去のMac閾値失敗を成功へ書き換えない。

集約は依存jobが失敗・skip・cancelでも必ず起動し、両測定と既存必須jobの全成功を先に検査する。source・全7lock・compiler/LLVM・全rawとGitHubのrun/attempt/job/upload/artifactを照合し、片側欠落や古いattemptの混在を拒否する。実行コードはworkflowのGit checkoutから読み、測定artifactから復元・importしない。

通常のローカル検査は自足したfresh測定と同じ最終判定を使い、pre-pushにはclean HEAD照合を加える。未来のCI結果やRootコメント配送をローカル検査の前提にしない。CI集約自身は完了したproducerを確認し、run全体の成功を待つ自己循環を作らない。merge後は公開対象Mで新しい同CIを実行し、公開側が完了したrun全体と最終review対象Hとの関係を確認する。HのprofileをMへ付け替えない。

Storybookは同じ計測binaryで既存smokeと無引数の対話起動を分けて確認する。後者は専用displayで描画後に通常のwindow closeを要求し、既存30秒内の自然終了を確認する。終了のための強制signalを正常終了に読み替えない。通常sourceへ実装しローカルで結果を回収しているが、実CI・100%・公開版受入の完了ではない。

### 重い検査前の小さい実再現

通常の `just check` は、既知失敗を対象とするnative preflightを先に必須実行する。現在のsource/全7lockから構築したStorybookのsmoke・interactiveと、公開mountのfocus exampleだけを既存builder/probeで確認する。source前後不変、Cargo artifact・実行binary・保存objectのSHA、private display、実入力、既存30秒、自然終了を照合し、失敗または証跡欠落なら重いMac測定・全native matrix・coverageを起動しない。キャッシュは再ビルドの高速化に使い、古いsource/binaryの成功は受け入れない。

local/macOSの `check`・`check-macos`・`coverage` は、100%閾値の確認、既存fmt/lint/unit/AST/cache/保守検査、native preflight、正式工程の順とする。親アプリのlintだけでは依存crate自身のテスト関数を検査できないため、workspaceの正規lintを先行する。Justの同一呼出し内で依存を重複実行しない。Docker専用Linux CIはhostのGTK等を前提にしないため、従来のnative専用経路を維持する。UNITには実Cargo/Dockerを拒否するsentinelを置き、各軽量段の失敗でcontrollerが未起動であることを確認する。

preflightは正式測定4役割や100%判定の代替ではない。CIの3段集約、既存のexact role・raw/profile・source/compiler検証を維持する。実行順の回帰では、preflight失敗時に後続コマンドが未起動であることも検証する。

### Linux初回Ctrl+Vの入力分類

SDKのcontrol flagがfalseでも、公開の `text_with_all_modifiers()` がCtrl由来のU+0016を報告する実測がある。Linux Floem adapterに限定し、logical key・通常text・`key_without_modifiers()`がすべてASCII V、all-modifiers textが厳密にU+0016、Alt/Meta/Shift/AltGrがすべてfalseという実入力を先に観測した場合だけ、既存のpaste経路として扱う候補とする。modifier自身の書換え、任意の制御文字の一般化、未観測のC/X/Aへの展開は行わない。

876 source/7 lockを固定した実入口 `1795803091624968000-86480` で、このtupleと初回のdraft `v`を確認した。`key_input` と `is_paste` は同じ `paste_shortcut` を参照し、このLinux限定tupleでは通常文字の挿入を返さず、既存clipboard経路へ渡す。通常Control/Metaによる既存shortcutとC/X/Aは変更しない。通常V・日本語・欠損値・複数文字・余分なmodifierの拒否を回帰で保持する。限定検査成功だけを実native修正成功とは扱わず、新sourceで同じ実入力と描画・終了を再検証する。

事前実行は失敗側でも全source/7 lockのafter snapshotまたはsnapshot失敗receiptを自動保存し、authority検証とtemporary target cleanupを試みる。二次的な保存・cleanup失敗は元の失敗を覆わず別receiptへ記録し、全てのfinalizationが成功したときだけadmission receiptを発行する。

実装前の小さいnative再現で上記値を記録し、実装後は一回だけpaste処理へ到達して `Text("v")` がdispatchされないこと、空clipboard・確定draft・IME取消・focus・送信0を確認する。通常V、IME文字、他modifierの入力をpasteに誤分類する候補は採用しない。SDK互換修正版の公開や上流不具合解消とは区別する。

## Mac測定targetの親所有権

Macのcohort leafがtag済みでも、先行mkdirで作られたdefault target親がuntaggedなら、次のdefault Cargo metadataがその親を返しcleanup guardは拒否する。buildがdefault targetへ漏れたという原因ではない。親の所有初期化とfresh leaf隔離を別々に保証する。

Mac producerの親はambient CARGO_TARGET_DIR（相対ならsubject起点、未指定ならsubject/target）。既存initializerの安全検査を経て新規/空/既所有だけを受理し、source/.git/外部/symlink/未知の非空を拒否する。既存legacy rootへタグ後付けしない。fresh cohort leafもversion/compiler/Cargo前に安全初期化し、receiptとconsumerが親/leaf/環境を照合する。source/lock/公式LLVM集合・coverage100/0/4rolesの範囲は変えない。

## 外部ライブラリへの報告・寄稿の基準（2026-11-28の人間指摘）

外部maintainerにKCUの納期・リリース都合・品質条件を義務として押し付けない。報告は再現した公開版と依存経路、最小再現、期待値の根拠、実際の結果を示し、既存仕様の制限と契約違反の不具合を区別する。現在のmainでも再現したと未検証で主張しない。

GPUI経路の文字重複は旧decoder単独の再現と公開graphの問題として報告する。一方、Floem旧forkのAPIはX11でpositionのみの対応を明記しているため、size非対応を契約違反と断定せず、既存winit改善の互換backportについて相談する。

既存Issue/PRと保守方針を先に確認し、修正案・検証結果を提供する。採否、保守対象、MSRV/version方針、merge・公開時期はmaintainerの判断とする。外部CI成功や当方の再現だけをmaintainerの承認と呼ばない。KCU公開が待つことを理由に期限指定・公開要求・同じ催促の反復をしない。既存repo境界・寄稿・許可規則は維持する。

アンチパターン: 「KCUをリリースできないので、こちらの期限までに修正版を公開してほしい」。正しい例: 「この公開版・入力でこの結果を観測した。既存修正の互換backportを提案するが、この保守branchが適切か相談したい」。検索語: `external maintainer autonomy`, `compatibility request not contract violation`, `no downstream deadline pressure`。

### 外部報告の基本形式

1. **仮説**: 「この動作は不具合ではないか」。仕様上の制限や改善提案の可能性も残し、未承認の原因を断定しない。
2. **根拠**: 期待する動作の仕様・既存実装・関連Issue/commitと、観測した差を示す。
3. **再現方法**: 正確な公開版、OS・環境、最小入力・コマンド、期待値、実際の値を示す。現在のmainの結果と混ぜない。
4. **修正前後の比較**: 同一条件の修正前で再現し、試験修正版では再現しなかった実結果を示す。試したケース数・範囲を明記し、一般的な解決や公開版採用を未検証で主張しない。
5. **提案PR**: 実在する該当PRと状態を示す。別の不具合を直す関連PRと混同せず、未提出なら未提出と書く。
6. **相談**: 見落としや仕様上の意図がないか、修正方向・保守branchが適切かを尋ね、採否と公開判断を相手に委ねる。

## ADDED Requirements

### Requirement: コード表示は公開KUCの意味とテーマ設定を維持する

KCU SHALL fenced codeを公開KUCの`code` text roleとfont roleで描画し、等幅の意味、source text、stable node ID、言語情報を維持する。KCU SHALL 本文System rendererを変更せず、公開KUCの独立code rendererで既定のmonospace catalogを使用する。文書描画の`document-code`が明示されていない場合だけ、既存テーマの`code`字体設定をその文書roleへ渡す。明示された`document-code`設定を上書きしてはならない。

#### Scenario: 標準テーマでコードを描画する
- **WHEN** 標準lightまたはdarkテーマでinline codeとfenced codeを描画する
- **THEN** 等しい長さのLatin iとWは同じadvance幅となり、fenced codeの選択run高がinline codeより過大にならない
- **AND** fenced codeはKUCのcode背景と等幅字体を使用し、言語情報をaccessibility labelへ保持する

#### Scenario: 呼び出し元が文書コード字体を指定する
- **WHEN** テーマに明示的な`document-code`設定がある
- **THEN** KCUはその設定を保持し、標準`code`設定へ置換しない

#### Scenario: コード内リンクを選択する
- **WHEN** 双方向文字と段落区切りに続くinline codeリンクを選択する
- **THEN** hitの左右端は実glyphの左右端に一致し、hitは選択advance内に収まり、選択画素はadvanceの外へ漏れない
- **AND** 全文copyは元の段落区切りを保持し、code-only copyはそのcode文字列だけを返す

#### Scenario: 意図したコード表示変更を画像基準へ反映する
- **WHEN** コードの字体と背景を修正する
- **THEN** 変更前後の原画を保持し、geometryとcopyの自動回帰、変更画素の領域検査、agentの原画確認後にだけ期待画像を更新する
- **AND** 完全一致比較、対象数、viewport、timeoutを緩めず、コード領域以外の不変と3hostの同一表示を検証する
- **AND** この局所修正を画面全体のデザイン改善完了と扱わない

### Requirement: 主送信と副操作を共有KUC部品で区別する

KCU SHALL 通常幅の主送信を既存のlabelを持つ塗り付きButtonとして表示し、幅96px・高さ44pxを基準とする。停止と出力の適用等の副操作はOutline、高さ44pxで表示する。KCU SHALL 既存のtyped action、stable ID、payload、label、enabled、送信と停止の排他性を維持し、共通KUC tree以外のhost固有描画を追加しない。

#### Scenario: 送信と停止を表示する
- **WHEN** 送信が利用可能で有効、かつ停止中ではない
- **THEN** 送信labelを表示する主Buttonだけが塗り付きとなり、同じ位置に停止を同時表示しない
- **WHEN** 通常幅の送信がdisabledである
- **THEN** 送信はOutlineへ切り替わり、描画とdispatchの両方で有効な送信と区別する
- **WHEN** 停止操作を表示する
- **THEN** 停止は既存Stop actionを持つOutlineとなり、disabled状態は入力時にも維持する

#### Scenario: 主操作の幅が不足する
- **WHEN** 利用可能幅に通常の主Buttonが収まらない
- **THEN** 既存iconと完全なaccessibility labelを用いる共有KUC構成へ切り替え、描画とhitを利用可能領域内に収める
- **AND** footerの配置と高さ計算は同じ操作寸法に従う

#### Scenario: 出力の操作を表示する
- **WHEN** output surfaceが操作を許可する
- **THEN** 許可された同じ操作集合・順序・payloadをOutlineで表示し、標準hostの未対応操作を復活させない
- **AND** この段階だけで設定選択面・会話構成を含む全体UI改善を完了扱いしない

### Requirement: 会話画面の階層と操作寸法を共通treeで構成する

KCU SHALL header、会話、出力、composerを公開KUCの共有treeで構成する。通常の左右余白は16px、会話laneの最大幅は560pxとし、狭いviewportでは44pxの操作幅を可能な限り残す。headerの新規会話・履歴と選択操作は実際に44px高で描画される公開Buttonを使用する。公開action enumおよびsurfaceの必須field集合を変更してはならない。

#### Scenario: 長い会話名と狭い画面を表示する
- **WHEN** 日本語・emojiを含む長い会話名を狭いviewportへ表示する
- **THEN** titleを折り返し、公開rendererの実測からheader高を求め、会話や操作と交差させない
- **AND** composer描画・input hit・caret・OS向けIME boundsは同じgeometryに従う
- **AND** 極小viewportでもpanicせず、物理viewport外の入力受付を発生させない

#### Scenario: vendor設定を表示して選択する
- **WHEN** providerまたはmodel等の設定候補を開く
- **THEN** 現在値と候補の完全な文字列へのアクセスを保持し、raw vendor ID・control key・raw valueを従来と同じtyped actionで返す
- **AND** disabledの操作は描画とdispatchの両方で無効となる
- **AND** 多数候補は独立したviewportで末尾まで到達でき、背後会話の操作と混ざらない

#### Scenario: 構造を持つ出力を表示する
- **WHEN** Text・Code・File・Diff・Tool・Permissionの出力を表示する
- **THEN** 種類・summary・path等のmetadata・元source・状態・許可された操作を区別できる構造で表示する
- **AND** 保存payload、改行、source、stable ID、状態ごとのaction集合を保持する
- **AND** 前後sourceの開閉を導入する場合は共有runtimeのprivate表示状態だけを変更し、保存payloadやvendorへの作用を発生させない

#### Scenario: 発言者と本文を区別する
- **WHEN** 会話のmessageを描画する
- **THEN** 既存のrole labelを本文前の見出しとして表示し、status・activity・thinkingを別の状態情報として保持する
- **AND** 本文のstable IDとsource、copy文字列、左右alignment、paddingを保持し、追加した見出しの実高さを行測定へ含める
- **AND** 本文のhit領域は左右の会話lane内に収まり、余白を本文の入力受付へ広げない

#### Scenario: 新しい画面構成を受け入れる
- **WHEN** header・余白・設定・出力の構成を変更する
- **THEN** 対応するgeometry・入力・payloadの回帰を検査し、旧原画と新原画の差を理由ごとに確認してから画像基準を更新する
- **AND** 画像比較条件、全体coverage100%・未到達0、既存の完全品質ゲートを維持する
- **AND** 未実装の設定面・details開閉・追加keyboard navigationを実装済みとは報告しない

#### Scenario: 長い入力のカーソルを表示する
- **WHEN** 通常高または短高の入力欄で長文の入力・選択置換・IME編集を行う
- **THEN** paddingを除いた実際の本文viewportへcaretとglyphを追従させ、global layoutと描画のscroll量を一致させる
- **AND** 短高では内側の入力scrollを反映した後に外側の表示位置を合わせ、commitは一回・送信はゼロ・cancel後はmarked falseを保持する
- **AND** 手動wheelだけの操作ではcaretへ勝手に戻さない

#### Scenario: 短高で長い承認内容を読む
- **WHEN** 外側frameをscrollした状態で承認内容の可視領域にwheelを入力する
- **THEN** viewport座標の可視hitから承認内容だけをscrollし、末尾まで到達できる
- **AND** 外側frameのcontent高は実際のfooter下端と余白で終わり、内側documentの不可視全文を余分な空白へ加算しない

#### Scenario: 古い承認画面から操作する
- **WHEN** 現在の承認requestが変更・終了した後で古いframeの許可またはcancelを押す
- **THEN** 現request IDとoption IDを照合し、古いRespondPermission actionを発行しない

#### Scenario: 複数の添付を操作する
- **WHEN** 複数の添付を持つcomposerを通常高または短高で表示する
- **THEN** 添付の全文と既存の削除作用・index・stable ID・保存payloadを保持し、削除と送信または停止を実際に44px高の共有KUC操作として表示する
- **AND** 公開rendererの実測からcomposer高を求め、入力欄と操作の描画・hit・clipに同じgeometryを使用する
- **AND** 短高では入力欄を表示し、最後の削除と主操作へscrollで到達でき、viewport外の入力受付や意図しない送信を発生させない

#### Scenario: 長文を切り取る
- **WHEN** 内側をscrollした長文を全選択して切り取る
- **THEN** 元の選択文字列を一回だけcopyし、空draftへの変更を一回だけ返して送信せず、caretとplaceholderを入力欄内へ追従させる
- **AND** 通常高・短高とscale 1/2で同じ契約を満たす

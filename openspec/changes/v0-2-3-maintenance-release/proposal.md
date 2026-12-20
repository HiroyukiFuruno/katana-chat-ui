# Why

公開0.2.2以後のKAL互換修正とACP観測部品を公開版へ届け、KUC0.8.5・ACP5.9を含む最新安定依存へ移行する。SDK専用接続口とMarkdownの解釈変更を含むため、公開版を0.3.0とする。Issue #22では画像取得処理がtargetを先行作成するとCargo所有タグが欠落する。初期化だけではcleanupとの競合も残るため、producerの全期間を共通lockで保護する。

# What Changes

- 新規または空のtargetを、Git境界とsymlinkを検査してから初期化する。所有不明な既存targetを自動修復しない。
- 通常Cargo実行と画像取得の全期間をshared leaseで保護し、cleanupのexclusive leaseと協調する。
- 直接依存は最新安定版へ移行し、推移依存を制約内で最新化して7 lockとActionsを照合する。完全品質ゲートを維持し、公開API/意味の変更は影響を明示して確定する。旧版専用互換層で据置しない。
- 0.3.0を既存GitHub Actionsから公開し、公開consumerと同公開版app・Storybookを専用background環境で確認する。

# Impact

対象はIssues #22/#25/#26/#27。2026-11-28の人間指示により、こちらで公開を制御できない外部ライブラリの修正・PR提出・merge・公開をKCUの公開条件にしない。既知IME #7/#11は本家対応後に取り込む後続IssueとしてOpenを維持し、この2件のCloseを今回の完了条件に含めない。KUCはこの外部ライブラリ劣後方針と区別する。公開されていない依存override、品質基準の緩和、共有desktop操作、追加provider CLIやモデルDLは含めない。

初回Ctrl通知に関する本家修正の互換公開版取込みも、後続#28へ分離する。現行KCU側の限定paste分類・入力回帰と#27の空貼り付け処理の検証は維持し、外部SDK自体の修正公開とは区別する。

# DoD

最新の人間指示により、workspace/all-featuresのline coverage100%・未到達0は必須条件である。86.72%は受入に使わず、除外や閾値overrideで通過させない。

## 同一window内のfocus移動（#26）

実IBus/Mozcで、SDKのFocusLost listenerが動いた後もKCUの未確定状態が残ることを固定742 sourceで再現した。KCUはSDKのlistener配送から既存FocusLost処理へ接続し、IME解除・draft保持・再focusを検証する。FocusLostの処理所有者を一つにし、外部observerと別windowへのfocus移動を維持する。

同じ専用環境と30秒条件で、callback後の新しいframe、未確定解除、送信0、draft保持、再focus、原画と実quit自然終了を検証する。OS内部IME allowed boolのgetter不在は独立したunknown情報であり、新しい受入阻害条件にしない。#7/#11の表示不具合の後続承認は本件へ拡張しない。

実Cargoの初期化・build・cleanup・再cleanupと実lock競合を検査し、完全品質ゲートを維持する。Draft最終HEADのreview2回、指摘対応、Ready、required CI、通常merge、Actions公開、全5crateと独立consumer、公開版appと対話Storybookの起動・操作・描画・終了、Issue/OpenSpecと担当branch整理まで実施する。

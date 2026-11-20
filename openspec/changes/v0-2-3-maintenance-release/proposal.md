# Why

公開0.2.2以後のKAL互換修正とACP観測部品を公開版へ届け、KUC 0.6.1を含む最新互換依存を採用する。Issue #22では画像取得処理がtargetを先行作成するとCargo所有タグが欠落する。初期化だけではcleanupとの競合も残るため、producerの全期間を共通lockで保護する。

# What Changes

- 新規または空のtargetを、Git境界とsymlinkを検査してから初期化する。所有不明な既存targetを自動修復しない。
- 通常Cargo実行と画像取得の全期間をshared leaseで保護し、cleanupのexclusive leaseと協調する。
- 直接・推移依存、7 lock、Actionsを評価し、既存APIと完全品質ゲートを満たす最新互換版を採用する。
- patch版0.2.3を既存GitHub Actionsから公開し、公開consumerと同公開版app・Storybookを専用background環境で確認する。

# Impact

対象はIssues #22/#25/#26。既知IME #7/#11は人間の限定承認に従う後続範囲であり、解決済みとは扱わない。公開されていない依存override、品質基準の緩和、共有desktop操作、追加provider CLIやモデルDLは含めない。

# DoD

最新の人間指示により、workspace/all-featuresのline coverage100%・未到達0は必須条件である。86.72%は受入に使わず、除外や閾値overrideで通過させない。

## 同一window内のfocus移動（#26）

実IBus/Mozcで、SDKのFocusLost listenerが動いた後もKCUの未確定状態が残ることを固定742 sourceで再現した。KCUはSDKのlistener配送から既存FocusLost処理へ接続し、IME解除・draft保持・再focusを検証する。FocusLostの処理所有者を一つにし、外部observerと別windowへのfocus移動を維持する。

同じ専用環境と30秒条件で、callback後の新しいframe、未確定解除、送信0、draft保持、再focus、原画と実quit自然終了を検証する。OS内部IME allowed boolのgetter不在は独立したunknown情報であり、新しい受入阻害条件にしない。#7/#11の表示不具合の後続承認は本件へ拡張しない。

実Cargoの初期化・build・cleanup・再cleanupと実lock競合を検査し、完全品質ゲートを維持する。Draft最終HEADのreview2回、指摘対応、Ready、required CI、通常merge、Actions公開、全5crateと独立consumer、公開版appと対話Storybookの起動・操作・描画・終了、Issue/OpenSpecと担当branch整理まで実施する。

# Why

公開0.2.2以後のKAL互換修正とACP観測部品を公開版へ届け、KUC 0.6.1を含む最新互換依存を採用する。Issue #22では画像取得処理がtargetを先行作成するとCargo所有タグが欠落する。初期化だけではcleanupとの競合も残るため、producerの全期間を共通lockで保護する。

# What Changes

- 新規または空のtargetを、Git境界とsymlinkを検査してから初期化する。所有不明な既存targetを自動修復しない。
- 通常Cargo実行と画像取得の全期間をshared leaseで保護し、cleanupのexclusive leaseと協調する。
- 直接・推移依存、7 lock、Actionsを評価し、既存APIと完全品質ゲートを満たす最新互換版を採用する。
- patch版0.2.3を既存GitHub Actionsから公開し、公開consumerと同公開版app・Storybookを専用background環境で確認する。

# Impact

対象はIssues #22/#25。既知IME #7/#11は人間の限定承認に従う後続範囲であり、解決済みとは扱わない。公開されていない依存override、品質基準の緩和、共有desktop操作、追加provider CLIやモデルDLは含めない。

# DoD

実Cargoの初期化・build・cleanup・再cleanupと実lock競合を検査し、完全品質ゲートを維持する。Draft最終HEADのreview2回、指摘対応、Ready、required CI、通常merge、Actions公開、全5crateと独立consumer、公開版appと対話Storybookの起動・操作・描画・終了、Issue/OpenSpecと担当branch整理まで実施する。

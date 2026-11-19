# 実装と受入

- [x] 最新人間指示、Issue、OpenSpec、既存差分と公開状態を確認する。
- [x] #22の初期化処理と実Cargo回帰を実装し、共通lease欠落を再現して修正する。
- [ ] 安全性・競合・実Cargo回帰と完全品質ゲートを最終sourceで確認する。
- [x] 7 manifest/lockとActions、major ACP移行の具体的API互換性を評価する。
- [ ] 採用する最新互換依存と7 lock、公開source/checksumを照合する。
- [ ] 0.2.3へ更新し、通常commit/pushとDraft PRを作成する。
- [ ] 最終HEAD review2回・各指摘reply/resolve・Ready・required CI・通常mergeを回収する。
- [ ] 既存Actions公開と全5crate、独立consumerを確認する。
- [ ] 同公開版appと対話Storybookをbackgroundで起動・操作・描画・終了し、原画を確認する。
- [ ] #22の実target保護・cleanupを記録し、公開後Issue/OpenSpecと担当branchを整理する。

証跡: `tmp/verification/release-resume-20261119/`。未検証を完了扱いしない。IME #7/#11と歴史的Claude180秒因果は既存の未解決境界を維持する。

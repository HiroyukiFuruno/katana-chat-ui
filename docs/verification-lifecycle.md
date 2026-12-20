# 全量検証の一時出力

`just release-verify`、OS別のrelease-verify、release-checkは、
`scripts.verification.run` を外側の入口にする。
内側は一つのJust依存グラフとして実行し、既存の品質検査・native preflightの
重複排除と処理順を維持する。coverageは引き続き100%・未到達0が必須である。

通常は実行固有の `tmp/cargo-targets/verify-*` を作り、7 manifestで共有する。
明示した `CARGO_TARGET_DIR` は借用先として扱い、自動削除しない。
同じcheckoutの全量入口は非待機leaseで重複起動を拒否する。
Cargoの既存shared leaseとcleanupのexclusive leaseは置き換えない。

`tmp/verification/managed-runs/<run>/` に、source HEAD・7 manifest/lockのSHA、
実コマンド・終了コード・signal・ログ・artifact保存先を記録する。
profile、計測object、画像、crateをtarget外へ保存し、元と保存先のSHAを照合する。
保存receiptをflush/fsyncしてから所有targetを回収する。
保存から回収までは既存maintenance lockを排他的に保持する。

成功・非0終了・中断に同じfinalize処理を使う。
生きた子process、open file、container参照、所有やinodeの不一致、
保存失敗・検査不能があればtargetを保持し、成功扱いしない。
外部のtargetをforce削除したり、他のcontainerを停止したりしない。

開始前・coverage・package・native matrixの各段階で空き容量を確認する。
`KCU_VERIFY_FREE_FLOOR_GIB` の既定は25 GiB。
容量不足で検査範囲や合格条件を変更しない。

## Linux native cohort

正式4-role producerは、cohort固有のtarget/cargo volumeを新規作成する。
既存名との衝突は再利用せず拒否し、作成時のランダムowner labelを照合する。
明示的なiteration/reuseや共有registry cacheはこの回収対象に含めない。

正常時はexport完了後、失敗時は読み取り専用recoveryで部分的な計測出力を
artifact側へ保存した後に、保存内容をflush・SHA照合する。
`native-volume-result.json` と `native-artifacts-saved.json` に結果を残す。
container参照とownerを再確認し、最後の使用後に非forceで削除する。
保存不能・参照中・所有不明なら保持する。元の失敗をcleanup失敗で隠さない。

これらのUNIT成功は、完全coverage、実Dockerの全量検査、
公開版アプリやStorybookの受入を代替しない。

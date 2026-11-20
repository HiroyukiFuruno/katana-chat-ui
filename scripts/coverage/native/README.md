# 隔離native profile回収

新しいartifact directoryを指定して実行する。run.pyは既存init-cargo-target.pyのshared leaseでsource bindの全期間を保護する。

```sh
rtk proxy docker build --platform linux/arm64 --cpu-period 100000 --cpu-quota 200000 --file scripts/coverage/native/Dockerfile --tag kcu-native-coverage-rust1971:local scripts/coverage/native
rtk proxy python3 scripts/coverage/native/run.py tmp/verification/release-resume-20261119/native-coverage/new-attempt
```

Rust1.97.1/LLVM22.1.6とcargo-llvm-cov0.9.1を公式配布から準備する。既存base imageを使い、cargo-llvm-cov配布物のSHA-256を検査する。専用target/cargo volumes、CPU2/jobs2、incremental無効、repo readonly bindのみを用いる。probeはnetwork noneで既存private Xvfb/WM driver内に限定する。共有display/keyboard/clipboard/socketをmountしない。

Storybookは既存--smokeで自己終了する。Floemはprovider-free --kcu-surface fixtureを使い、最初のpaint、focus後paint、selection後paintを観測してprivate入力を送る。最初のcopyは既知fixture文字列を検査する。続くcut/paste/drag/scrollは実入力のprofile通過を調べるためで、全UI契約や実IMEの受入合格とは呼ばない。通常WM closeでexit0とfresh非空profrawを検査する。失敗caseのcleanup signalは明記し、成功に数えない。

別workspace host entryは公式--dep-coverage manual-host-floemでinstrument対象に追加する。cargo rustcの公開-C instrument-coverageもentryへ明示し、古い非instrumented entry cacheの再利用を避ける。compile時RUSTFLAGSで /workspace を元Mac repoの絶対pathへremapする。表示後の行番号unionは行わない。

実binaryと同SHAのobjectsをartifactへ保存し、公式llvm-profdata merge/llvm-cov exportの明示-objectへ渡す。rootの既存Mac100% gateへの達成証拠とはしない。全source/7lock、build argv/metadata、compiler/image、exit/profile/object SHAを保存する。

純粋なcollector検査は次で行う（OS windowなし）。

```sh
rtk proxy env PYTHONDONTWRITEBYTECODE=1 python3 scripts/coverage/native/test_probe.py
```


新しいsource cohortでは、rootレビュー済みv3 anchorと、そのanchorが固定するsource snapshotを外部SHAで明示する。snapshotから承認や期待件数を生成しない。

```sh
rtk proxy python3 scripts/coverage/native/run.py tmp/verification/release-resume-20261119/native-coverage/FRESH_NAME --source-snapshot /ABS/REVIEWED_SOURCE.json --source-snapshot-sha256 EXTERNAL_SOURCE_SHA --reviewed-anchor /ABS/ROOT_REVIEWED_ANCHOR.json --reviewed-anchor-sha256 EXTERNAL_ANCHOR_SHA
```

4引数の一部だけを指定すると失敗する。全snapshot source SHA、全7lockのpath/SHA、全workspace memberの全Rust候補を検査し、source/infra/anchorのbefore/after同一性を要求する。`--reprobe-from` は同じsnapshot・source・lock・infra・anchorを持つcohortだけに使用できる。異sourceの旧object/profileを新cohortへ混ぜない。

正式pathのpure検査（UNIT fixtureであり実coverage達成証拠ではない）は次で実行する。

```sh
rtk proxy env PYTHONDONTWRITEBYTECODE=1 python3 scripts/coverage/native/test_source_identity.py
rtk proxy env PYTHONDONTWRITEBYTECODE=1 python3 scripts/coverage/native/test_probe.py
rtk proxy env PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s scripts/coverage/matrix -p 'test_*.py'
```

# 依存関係更新の判断記録

## 2026-12-20 KCU 0.3.0 公開候補

公開版 KUC 0.8.5、ACP 5.9 と schema 1.25、egui 0.38.1、GPUI 0.3、Comrak 1.4 に移行した。旧候補で据え置いた SDK 専用の公開型と Markdown 9 件の変更を [移行ガイド](../openspec/changes/v0-2-3-maintenance-release/migration-0.3.md) に記載した。以下の 0.2.3 に関する記述は当時の判断を残したもの。

直接依存と推移依存の差分、13 件のマニフェストと 7 件の lockfile の SHA-256 は [Issue 25 の依存更新記録](../issues/25/dependency-update-evidence.json) に記載する。公開の判定には別途、正式な全量検査と GitHub Actions の結果を使う。

## 2026-11-27 update-safe 再実行（lockのみ、品質検査前）

事前commit `285c95c44137b3359901a5d7833ce52aaf665b18`、stash 0、通常source/manifestは変更なしで、既存Justfileの `update-safe` を7構成へ実行した。環境の `/usr/bin/python3`（3.9.6）ではjust wrapperが `tomllib` import errorでexit1となったため、同じJustfileを `python3.14 /Users/hiroyuki_furuno/.local/bin/just update-safe` で再実行した。7個の `cargo update` は全てexit0。build/test/coverage/native/CIは起動していない。

更新は7 lockのみで、anyhow 1.0.104→1.0.105、ignore 0.4.34→0.4.35、sha2 0.11.1→0.11.2、toml 1.2.1→1.2.3、clap 4.6.9→4.6.10、その他の推移依存（zcheapstr 1.3.0→1.4.0等）を含む。Comrak 0.59.0、ACP 3.6.0、KUC 0.6.1、Floem/GPUI系列は据置。GPUIのLinux依存 `libc = "=0.2.189"` はroot/manual-gpui lockで維持し、未公開path/git依存は追加していない。

更新後の7 `cargo metadata --locked --no-deps --format-version 1` は全てexit0。追加38版をregistry APIで照合し、全checksum一致・yanked0を確認した。MSRV metadataは35版が1.95以下で、pathfinder_simd 0.5.7・walkdir 2.5.1・zerocopy-derive 0.8.66の3版は未宣言のため不明と区別する。`--no-deps`のmetadata成功を推移MSRVや全互換性の証明にしない。詳細と前後7 lock SHA、全argv/exitを `tmp/verification/resume-20261127/dependency-adoption/` に保存した。これはlock更新の実結果であり、正式品質合格・公開採用を意味しない。rootの修正後fullcheck、coverage、native、review、公開受入が必要である。

### 最新majorとActionsの採否

ACP 5.6.1の公開manifestはschema `=1.22.0`、現行3.6.0は `=1.13.0` を要求する。KCUの公開encoder/eventに露出するschema型と既存ACP3.6 consumerの契約が変わるため、patch 0.2.3での暗黙移行は行わず3.6.0を維持する。前回5.4.0への評価を最新版の実検証成功と読み替えない。

Comrak 1.2.0の安全性修正 [GHSA-7f8r-4rh5-vr5h](https://github.com/kivikakk/comrak/security/advisories/GHSA-7f8r-4rh5-vr5h) は、公開advisory上 `>=1.0.0-rc.1, <=1.1.0` が影響範囲であり、現在の0.59.0は範囲外である。KCUはtable/autolinkを有効にしているため条件そのものを無関係とはしない。前回の1.1.0実移行評価では公開モデルの16入力中9入力に意味差があり、1.2.0の変更履歴にもその互換性回復は記載されていない。1.2.0との実比較・移行は未実施であり、このpatchでは公開source/copy契約を変更しない既存の互換版0.59.0を維持する。新しい意味へ期待値を書き換えて合格させない。

Actionsは公式公開情報で現majorとの整合を確認し、checkout/upload-artifact/rust-cacheのmajor追従とinstall-actionの既存tool別rolling参照を維持した。install-actionの公式latestはv2.90.11で前回v2.90.6以後の更新があるが、同じ追従参照に含まれる。setup-buildxの固定SHAは公式v4.4.1と一致した。参照の調査成功をCI実行の合格とは扱わない。

一次情報と採否の詳細: `tmp/verification/resume-20261127/upstream-inventory/{DEPENDENCIES.md,dependencies.json}`。この節は再開時の実施状況を示し、以下の過去記録はその時点の評価として保持する。


## 2026-11-20 Comrak 1.1の実移行評価（互換版0.59.0を維持）

公式最新版Comrak 1.1.0（非yanked、MSRV1.89）を実際にコンパイルし、KCU公開`MarkdownSubset`と`plain_text`を旧0.59.0で採取した16入力と比較した。新しいpayloadを受ける4箇所のAPI修正でコンパイルは可能だが、9入力で利用者が観測する意味が変わった。CRLF/bare CRのfenced code、inline code、HTML本文がLFへ正規化され、task marker、escaped table pipe、entityを含むautolink、不一致strikethroughの解釈も変わる。Comrak私有ASTの型やDebug表現の違いを失敗理由にしたものではない。

patch 0.2.3では既存の公開文書モデル・元コード文字列・コピー元情報を暗黙に変更せず、独自parserや大規模な互換層も追加しないため、今回1.1.0は採用しない。現宣言範囲の最新互換0.59.0を全7lockで保持し、新ASTへ期待値を書き換えず、旧版で得た16入力の公開意味回帰を追加する。新規extensionを有効化せず、将来の移行は改行と4拡張の契約を明示した独立変更で再評価する。

公式の変更根拠: [1.0 RC1](https://github.com/kivikakk/comrak/releases/tag/v1.0.0-rc.1)、[RC2](https://github.com/kivikakk/comrak/releases/tag/v1.0.0-rc.2)、[1.0](https://github.com/kivikakk/comrak/releases/tag/v1.0.0)、[1.1](https://github.com/kivikakk/comrak/releases/tag/v1.1.0)。失敗した候補patch/generated lock、旧公開意味golden、実argv/exitは `tmp/verification/release-resume-20261119/dependency-comrak-adoption-20261120/` に保存する。全体coverage・画像matrix・正式公開の合格はこのfocused検査では主張しない。

## 2026-11-20 追加の最新互換更新

再調査で新たに公開されたserde_with/serde_with_macros 3.25.0を全7 lockへ、zcheapstr 1.3.0を使用するroot・manual-egui・manual-gpui・screenshotの4 lockへ採用した。serde_with由来のJiff 1.x系列も正規registryで解決し、追加8版のchecksum・非yanked・MSRVを公式metadataと照合した。最大MSRVは1.88でworkspaceの1.95以下である。libc・KUC・ACPのpackage全項目は更新前と同一で、既存の互換据置を維持する。

targeted更新11件とlocked metadata 7件、ACPのfocused compileはすべて成功した。全hostの完全品質・100%/未到達0・公開受入は、この更新後の最終sourceで別途確認する。更新前のUI改修cohortで得た98.11%を新lockの合格として流用しない。

全7構成のoutdated再調査はhost-supportだけ既存のACP schema exact競合で失敗し、他6構成は正常終了した。この失敗を「候補なし」と扱わず、3.6/5.4の公開consumer互換性に基づく下記判断を維持する。Actionsはcheckout v7.0.1、upload-artifact v7.0.2、rust-cache v2.9.3、install-action v2.90.6の公式公開を照合し、現在のmajor/tool別rolling参照を維持した。

証跡: `tmp/verification/release-resume-20261119/ui-final-dependency-audit/`、`ui-final-dependency-adoption/`。初回のguard引数不足による失敗も保存し、正規入口での再実行結果と区別している。

## 2026-11-19 KCU 0.2.3の互換更新候補

公開KUC 0.6.1（checksum `36b19032cc2dddae8dd71901a1d196f1a69a8073d43cb899b0deac7cab5b9be5`、MSRV 1.95.0）を全7 lockで選択し、workspaceと独立E2E hostの下限を0.6.1へ揃えた。既存`just update-safe`で直接・推移依存を更新し、公開元source/checksumと最終品質ゲートを照合する。packageと内部依存の次期版は0.2.3であり、公開完了とはまだ扱わない。詳細な全scope差分は`issues/25/dependency-update-evidence.json`に記録する。

ACPの最新互換は3.6.0。最新版5.4.0は具体的な17ファイルの未適用移行案まで評価したが、公開`AcpContentEncoder::encode`と`AcpTransportEvent::SessionUpdate`に露出する上流schema型が1.13から1.19へ変わる。ACP3.6を直接利用するconsumerと新SDKのexact schema要求が競合することを依存解決で確認したため、このpatch版では3.6.0を維持する。majorという理由だけの見送りではなく、公開API・consumer互換性に基づく判断である。候補のcompile・通信合格は主張しない。

Actionsはcheckout@v7、upload-artifact@v7、rust-cache@v2の現行major参照を維持する。共通coverage chainの計測はcargo-llvm-cov 0.9.1を明示固定し、native CIはBuildx 0.39.1・BuildKit 0.35.1・setup-buildx-action 4.4.1（exact commit）を固定する。同builderのdefault-load・driver資源上限・最小read権限を保持する。保存証拠を検証するconsumerの既存stable toolchainと、上記以外のrolling参照は維持する。これらの候補pinや設定を実CI合格とは扱わない。既存のlibc互換pinも維持する。ctext 0.5.0の正規archiveは未修正baseline sourceで、PR61の修正を含まない。zed-xim/GPUIとwinit/Floemの正常公開graphは未成立であり、IME #7/#11を更新済み・解決済みとは扱わない。

証跡は`tmp/verification/release-resume-20261119/`。最終sourceで完全build/test/lint/AST/coverage/画像基準を満たし、通常review/CI/Actions公開と同公開版consumer/app/Storybook受入後に完了を記録する。

## 2026-10-26 KUC 0.5とACPの候補更新

公開KUC0.5.0（checksum `6c911d99b3a2df380ca3c78d0b4f7aa2ca26f2c27a14f36be684e84719e76154`、MSRV1.95）を全7lockで選択した。ACPは既存lockと直接manifest下限を3.5.0へ一致させ、Claude ACP起動profileとrecorderを公開0.95.0へ揃えた。`ChatUiTree::tree()`が返すKUC型のcrate identity変更に合わせ、公開5crateの次期versionは0.2.0とする。これは未公開候補である。

既存`just update-safe`と全7構成のlocked metadataは成功した。残る旧indexmap/hashbrown/schemarsはall-target/all-featuresのoffline逆引きで有効な経路がなく、optional/lock-only系列と区別した。raw-window-handleの0.5/0.6はFloem/NDKと他rendererの相反要求、libc0.2.189は以下のGPUI/xattr制約である。推移依存を直接指定やpatchで強制統一しない。

第7回完全release-checkは実exit0、source309件のSHA前後不変、行coverage86.67%を維持し、既存headless5枚/native15枚とStorybook smoke/package検査を通過した。既存Cargo future-incompatibility通知のblock0.1.6/proc-macro-error2 2.0.1は残り、通常のstrict Clippy成功と区別する。その後の検証専用bin追加とClaude capability診断文言の整理を含む第8回完全gateも実exit0、source311件のSHA前後不変、行coverage86.67%を維持した。

公開GPUI0.2.2/zed-xim0.4.0-zed/ctext0.3.0のLinux日本語重複は未解決である。ctext0.4.1にもASCII欠落があり候補を撤回した。corrected decoder→zed-xim→GPUIの正式公開版をregistryから取得してからKCUを公開する。未公開path/git/fork依存は最終版に残さない。新公開consumer/app/Storybook受入も未完了で、過去の成功を代用しない。

## 2026-10-24 最終review後の再確認

全7構成の既存 `just update-safe outdated` は実child exit0。追加の互換patch `smallvec 1.16.3 → 1.16.4` を全7 lockへ採用し、rootがTOML package全項目を比較して、このpackage/version/checksum以外が不変であることを確認した（`pr4-review4-dependency-root-accepted.json`）。公開registry KUC0.4.4と、GPUIを含む2 lockのlibc0.2.189・他5 lockの0.2.191は維持する。直接依存のmajor候補はなく、上流が要求する旧系列とLinux xattrの非互換制約は以下の判断を維持する。更新後の完全release-checkも実child exit0、502 source SHA不変、行coverage85.27%、native15/headless5画像一致をrootが確認した（`pr4-review4-deps-final-root-accepted.json`）。基準を下げず採用した。

## 2026-10-23 GPUI Linux の xattr 互換制約

GPUI 0.2.2 の公開依存は `gpui_http_client 0.2.2`、`zed-async-tar 0.5.0-zed`、`xattr 0.2.3` で固定されている。crates.io の最新公開版はそれぞれこの系列で、xattr 1.x対応を含む新しい公開版は確認できない。`xattr 0.2.3` は Linux/aarch64 で `libc::ENOATTR` を参照するが、libc 0.2.190 でこの alias が削除されたため、fresh resolveでも libc 0.2.191 なら失敗する。

そこでGPUI adapterのLinux targetだけに `libc = "=0.2.189"` を追加した。Androidは今回のサポート対象へ追加していない。公式libc sourceでは0.2.189がLinux `ENOATTR = ENODATA` aliasを持つ最後の公開patchであり、0.2.190以降は持たない。[0.2.189 source](https://raw.githubusercontent.com/rust-lang/libc/0.2.189/src/unix/linux_like/linux/mod.rs)、[0.2.190 source](https://raw.githubusercontent.com/rust-lang/libc/0.2.190/src/unix/linux_like/linux/mod.rs)。Cargo lockは全targetを解決するため、rootと`tools/manual-host-gpui`のmacOS側にも同じlibc 0.2.189が記録される。xattrを含まない他5 lockはlibc 0.2.191を維持する。

公式upstreamの現行async-tarは既に `xattr = "1.6"` を採用しているが、対応する新しい`zed-async-tar`公開版は存在しない。[公式async-tar manifest](https://github.com/zed-industries/async-tar/blob/master/Cargo.toml#L334-L346)、[xattr 1.6.1](https://docs.rs/crate/xattr/latest)。このpinは、GPUI/async-tarの公開更新版がxattr 1.xへ移行した時点で解除する。

## 2026-10-23 KUC 0.4.4の公開版採用

KUCのPR #106は最終54c1782の5回目cloud review・required checks成功後にmergeした。Release run [39930491269](https://github.com/HiroyukiFuruno/katana-ui-core/actions/runs/39930491269)はsuccessで、[v0.4.4](https://github.com/HiroyukiFuruno/katana-ui-core/releases/tag/v0.4.4)と独立workspaceでのcrates.io実downloadを確認した。KCUの直接manifest2箇所・全7lockfileはregistry版0.4.4であり、未公開path/git/fork依存は採用していない（`tmp/verification/kuc044-seven-locks-root.json`）。

全7構成の`just update-safe`と`just outdated`がexit0となり、cc 1.10.0、clipboard-win 5.4.3、uuid 1.29.0、webpki-root-certs 1.0.11を含む最新互換版へ更新した（`tmp/verification/{update-safe,outdated}-final-kuc044.log`）。残るindexmap/hashbrown/schemarsの旧系列は上流の互換featureが要求し、raw-window-handleはFloem/NDKが異なる系列を要求する。直接依存のmajor更新候補はなく、推移依存の系列を強制置換しない。

更新後のcoreは162/162、focused geometry/copyは5/5、strict lint・AST19・fmtは成功した。最初に検出した2失敗は、色付きglyph inkと下線の測定対象の混同、隣接行と共有する選択境界入力の誤りを数値診断し、既存のcontainment・actual hit内部pixel・厳密copyを維持して修正した。Linux GPUIの互換制約追加後、完全`just check`もexit0で既存5画像・native15画像・Storybook実window smokeが成功した（`kuc044-full-just-check-libc189.log`）。旧source整理後の最終release-check・coverage・公開後consumer受入はまだ未完了である。

## 2026-10-23 公開registry再照合

開発用OpenSpec launcherは、公式npm registryのlatestを照合して `@fission-ai/openspec` を1.3.1から1.14.3へ更新した。package指定と実CLIのversion出力が一致し、最新版による全6項目のstrict validationが成功した（`tmp/verification/openspec-latest-version.log`、`openspec-1-14-3-validate-final.log`）。最新版が検出した500文字超の要件文は、行高と空Cardの扱いを独立した要件へ分け、既存の動作・検査範囲を維持した。launcherの既存override経路は変更しない。根拠: [公式npm package](https://www.npmjs.com/package/@fission-ai/openspec)、[公式repository](https://github.com/Fission-AI/OpenSpec)。

CI Actionsも公式release/refを再照合した。checkout v7.0.1、upload-artifact v7.0.2、rust-cache v2.9.3、install-action v2.87.30が現行参照の互換系列にあり、toolchainはstableを追従する。既存のmajor/tool別参照方針を維持し、未使用のdownload actionやOIDC認証を追加しない。uploadはdirectoryを既存のZIP artifactとして保存し、release認証は既存のregistry token経路を維持する。公式根拠: [checkout](https://github.com/actions/checkout/releases/tag/v7.0.1)、[upload-artifact](https://github.com/actions/upload-artifact/releases/tag/v7.0.2)、[rust-cache](https://github.com/Swatinem/rust-cache/releases/tag/v2.9.3)、[install-action](https://github.com/taiki-e/install-action/releases/tag/v2.87.30)。mutable refのSHA固定は依存の旧版残存とは区別する。最終HEADのCI成功確認はリリースgateで行う。

`just outdated` を全7構成で実行し、`just update-safe` で互換範囲のlockfileを更新した（両方exit 0）。ACPは3.5.0、Tokioは1.54.1へ更新され、ICU 2.4系列などの推移依存も更新された。詳細は `tmp/verification/outdated-current.log` と `tmp/verification/dependency-update-current.log` に記録した。

更新後のACP clientは17テスト、host-supportは厳格lintと75テストが成功した（`tmp/verification/acp-client-updated-tests.log`、`tmp/verification/host-support-updated-check.log`）。全体の採否にはKUC互換版を取り込んだ後の完全release gateと既存画像matrixが必要であり、現時点ではリリース完了を意味しない。

KUC release run 39854764311の成功、GitHub Release v0.4.3、`cargo info`による公開registry取得を確認し、直接manifest2箇所と全7lockfileを0.4.3へ更新した。最終の全7構成 `just outdated` も成功し、新しい直接依存の更新候補はない（`tmp/verification/outdated-final-kuc043.log`）。残るindexmap/hashbrown/schemarsは上流が要求する旧系列、raw-window-handleはFloem/NDKの相反する系列であり、互換範囲外を強制しない。code rasterは本文System設定と分離し、macOSのLatin baselineに対応するSFNS.ttfをcodeの候補に指定した。既存5画像は基準を変えず個別に一致を確認した。最終release-checkによる採否確認は継続中である。

2026-10-23公開前の記録: KUC 0.4.3採用後の実consumer検査で#104/#105が再現したため、上流の公開修正版v0.4.4を待って採用する。上流の修正後1059テストは成功したが、上流の完全gate・公開とKCUでの最終再検証は未完了である。詳細はactive changeとrelease台帳を優先する。

## 2026-10-18 KUC 0.4.1 / ACP 3.4.0 再評価（上流互換性待ち）

作業ツリーでは `katana-ui-core 0.4.1` と `agent-client-protocol 3.4.0` を公開registry依存として更新し、ACPの直接機能は `process` featureだけを明示して既定機能へ依存しない構成にした。KUC 0.4.1 / ACP 3.4.0でstrict lint、workspace test、host support、adapter gate、Storybook smoke、E2Eまでは通過したが、`release-check`の既存スクリーンショットmatrixで停止した。

原因はKUC 0.4.1の公開 `Card` が非layout childへ固定16pxの子インデントを適用し、その無効化APIを提供していないことである。既存のwide本文560px契約と5画面の画像基準を同時に守るには、KUC上流が描画・scroll measure・hit testに一貫して適用する公開設定を提供する必要がある。上流Issueは [katana-ui-core#83](https://github.com/HiroyukiFuruno/katana-ui-core/issues/83) として記録した。未公開のpath/git/fork依存、baseline更新、品質基準の緩和はいずれも採用しない。

`eframe`、`egui`、`egui_kittest` は公開registryの0.37.0へ採用済みである。Egui adapter 13件、manual Egui host 7件、Storybook 6件、screenshot executor 12件、workspace 210件、Storybook native smoke、format、strict lint、依存treeを確認した。KUC互換版が公開された後、既存画像基準を含む同一release gateを再実行する。したがって、v0.1.0はまだPR・公開・リリース完了ではない。

## 純KUC移行後の再検証状況

以下は2026-09-07の `katana-ui-core 0.3.7` 採用時の検証証跡である。現在の依存採否とリリース状態は前節およびOpenSpec `kuc-0-4-1-card-compatibility` を優先する。rootの依存は `default-features = false` のregistry dependencyだけであり、path/git依存はリリース構成に含めない。

`just update-safe` 後、Crossbeam 0.8.5系、ipnet 2.12.2、libgit2-sys 0.18.8+1.9.7、lyon_tessellation 1.0.22、redox_syscall 0.9.4を含む互換範囲の推移依存を更新した。更新済みlockfileで `just lint`、`just unit-test`（185件）、`just ast-lint`（19件）、`just host-support-check`（75件）、`just host-e2e`（9件）、manual host gates（Egui 7、Floem 53、GPUI 6）、headless/native screenshot matrix、`just coverage`（82.86%、基準77%）を再実行した。

2026-10-18の全7構成の `just outdated` 再走査では、新しい直接依存の更新候補はない。`hashbrown`、`indexmap`、`schemars` の表示は上流依存が要求する旧系列、`raw-window-handle` の表示はFloem/NDKの0.5系と0.6系の相反要求である。`autocfg` のRemoved表示も更新候補ではない。互換性と検証基準を下げてまで統一しない。

2026-10-18に公式GitHub Releasesを再確認した。`actions/checkout`はv7.0.1、`actions/upload-artifact`はv7.0.2が最新である。workflowは両者を`@v7`で参照するため、互換性を保ったままv7系の最新patchを取得する。

## 2026-09-07

公開KUCを `0.3.6` から `0.3.7` へ更新し、root、screenshot、E2E host、3 manual host、host-support の全7 lockfileを同期した。E2E hostが直接宣言するKUCも `0.3.7` に更新した。KUCのscroll bounds/content bounds APIは新設ではなく0.3.6から公開済みであるため、KCU側のcomposer rendererで測定済みcontent boundsを同期し、KUCのscroll offsetをRGBA source cropへ反映した。`kuc::runtime::tests` は42件PASSし、composerの複数行入力と長文Markdown本文のscrollを実ピクセル差分で検証する。全workspace品質gateと依存再評価は上記のとおり更新済みである。

全7構成の `just outdated` 再確認52488（`tmp/thinking-width-outdated.log`）では新たな直接依存の更新候補はない。残存indexmap/hashbrown/schemarsは上流由来、raw-window-handleは0.5/0.6の相反要求、その他は条件付きtargetの上流依存である。調査成功を全推移依存が最新版である証拠とは扱わない。

下記の旧native画像hashに基づくegui採否と79.09% coverage、および過去の未検証記述は当時の証拠であり、最新の状態は上記とrelease-tasks.mdを優先する。

GPUI hostの新しい共有host依存をlockへ反映し、strict clippy/check/3 testsは通過した。
`block 0.1.6`と`proc-macro-error2 2.0.1`にはRustのfuture-incompatibility警告が残る。
`cargo tree --locked -i`で前者はGPUIのmacOS依存群、後者は
`gpui → stacksafe → stacksafe-macro`由来と確認した。警告の詳細は
`tmp/dependency-future-compatibility.log`に記録し、依存採否の未解決事項として扱う。

## 2026-09-05

全7構成の`just outdated`再実行後、ACPの直接依存base64を0.23.1へ更新し、全lockの参照を検証した。既存STANDARD.decode APIは互換で、ACPの17テストが通過（`tmp/acp-base64-update-test.log`）。他依存が要求するbase640.22系列は残る。e2e-host、manual-egui、manual-floem、screenshotのlockでredox_syscallを0.9.3から0.9.4へ更新した。最終全体gateは未完了。

GitHub Actionsも公式Releases APIで再評価した。`actions/checkout`と`actions/upload-artifact`はともに最新`v7.0.1`を確認し、既存major参照の規約に合わせて3workflowの9箇所を`@v7`へ更新した。Node24対応のGitHub-hosted runnerを使用し、checkoutのref/fetch-depthとartifactのname/path/失敗時保存を維持する。`Swatinem/rust-cache@v2`は最新v2.9.2系列、toolchainの`@stable`とinstall-actionのtool別参照は既存の追従契約を維持した。3 YAMLの構文と差分は検証済み。CIでの実行は未確認。
一次情報: [checkout v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1)、[upload-artifact v7.0.1](https://github.com/actions/upload-artifact/releases/tag/v7.0.1)。

`just update` で workspace と各 host の依存関係を更新した。主な直接依存の更新は `comrak 0.52` から `0.54`、`syn 2` から `3`、`tokio 1.52.3` から `1.53.1` である。KUCは当時の公開版`0.3.6`へ依存する。

egui/eframe/egui_kittestは`0.36.1`へ宣言を更新した。前回のAPI互換調査は`ImeEvent`と`RawInput.modifiers`について誤りで、0.36.1ではdeprecated `Enabled`/`Disabled`を使わず、`Preedit { text, active_range_chars }`へ移行し、`RawInput`からmodifiersを除去する修正が必要だった。Cmd+EnterはKey event自身のmodifiersを使い、IME caretは文字indexのactive range終端をUTF-8 byte offsetへ変換して使う。egui 0.36の`IMEOutput`必須fieldに対応したが、root/manual-egui/screenshotのlock再解決は完了した。compileと全workspace unit170/E2E9 testsは通過した。3 manual hostとpure KUC screenshot quality gateは更新後の全検証が未完了である。旧native画像hashで0.36を不採用とした記録は移行前の証拠であり、新baselineの採否は現在の純KUC経路の品質gateで決める。更新対象lockはroot、`tools/manual-host-egui`、`scripts/screenshot`である。

現在のFloemは公開registry `0.2.0`、GPUIは公開registry `0.2.2`を使用する。以下のgit pinとnaga明示依存の説明は旧native構成の経緯であり、現manifestには残っていない。

### 移行前の更新履歴

Floem の git pin は `f2ce49556606db6d8f025443f834f04b7a6b4796` を維持した。upstream 最新 `778bb5f2aa08429e579ee2e6ac97e84fbf18b618` と、最初に wgpu 27 へ移行した `de743f4e7b3926f5f576585c1e749a6b11a78543` を read-only で評価したが、いずれも `taffy ^0.9.1` 以上を要求する。GPUI crates.io 最新 `0.2.2` は `taffy =0.9.0` を固定しており、workspace の依存解決が成立しないため採用しなかった。

旧Floem pinでは `wgpu 26` が `naga 26.0.0` を使用する。GPUI由来の `codespan-reporting 0.12` の `termcolor` feature と naga 26 の診断 writer feature が分離していたため、`String: WriteColor` エラーが発生した。`katana-chat-ui-floem` に `naga = "=26.0.0"` の `termcolor` feature を明示し、同じ lock graph の feature を統一する。cargo-upgrade による naga 30 への置換を防ぐため、Floem の wgpu 26 と同じ版を exact pin する。これは診断出力の互換修正であり、検査や品質基準の緩和ではない。

`just update`はexit 0。その後、画像基準を満たさないegui系列更新を戻し、関連lockを`cargo update`で再解決した。更新時の6つのmanifestの`cargo metadata --locked`では、依存先が宣言する`rust_version`はすべてworkspaceのMSRV 1.95以下だった。実際のコンパイル・テスト結果はOpenSpecのタスク台帳で管理する。

互換修正としてsyn 3のtrait impl構造へ対応した。Rust 1.97が検出するFloem・eguiの数値型推論警告は、値を変えず`f32`を明示して解消した。

screenshot runnerは`cargo run --release --locked`を使い、`CARGO_TARGET_DIR`指定時にも今回のbuildを実行する。matrixは最初の失敗で非zero終了する。画像基準と検証対象は変更していない。

最終構成で`just check`はexit 0、`just ast-lint`は19件PASS、`just coverage`はline coverage 79.09%で既存77%基準を満たした。これは既存提供経路と追加した共通treeの検証であり、純KUCへのnative接続完了を意味しない。

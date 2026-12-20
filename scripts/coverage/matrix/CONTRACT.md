# Matrix collector input contract v2（実装前固定）

CLIはPython標準ライブラリと固定した公式LLVM toolsのみを使用する。商用Rust/既存gateには未統合。

- `python3 scripts/coverage/matrix/matrix.py prepare-mac --capture <保存manifest.json> --baseline-json <元JSON> --source-snapshot <628SHA JSON> --workspace <元workspace絶対path> --workspace-metadata <正式cargo metadata JSON> --output <新plan.json>`: 元24objects/25raw/mergedprofdataと元export ignore規則を読み、SHA付きplanを作る。新planはreview対象であり自己認証ではない。
- `... matrix.py collect --manifest <plan.json> --manifest-sha256 <review済みSHA> --output <存在しない成果物directory>`: 全artifact/source/tool SHA、expected producers、directory closureを検査し、producerごとの公式merge/empty-profile/real export、matrix公式merge/export、元Mac再現、mapping保持を検査する。元data/objects/profilesは上書きしない。
- exit0は全ガード成功かつ同一最終JSONの`lines.count == lines.covered`・未到達0のみ。coverage未達はexit1、manifest/由来/LLVM/構造異常はexit2。threshold変更用flagは提供しない。

plan JSONは`schema=coverage-matrix-plan-v2`、`workspace`、`workspace_metadata`(正式cargo metadata path/sha256)、`source_snapshot`(path/sha256)、`baseline`(capture/jsonのpath/sha256)、`tools`(llvm_cov/llvm_profdataのpath/sha256)、`tool_versions`(各実version出力)、`compiler`(release/commit/llvm)、`ignore_filename_regex`(元captureと完全一致)、`expected_producers`、`producers`を持つ。producerは`id`、`kind`(baseline/native)、`objects`と`profiles`(各path/sha256)、`profile_roots`(専用directory)、`source_snapshot_sha256`、`compiler`、`evidence`を持つ（baselineはpath/sha256一つ、nativeはrun-manifestのpath/sha256一つを含むlist）。baselineは元captureの全objects/rawを正確に保持する。native evidenceはcollectorの実argv/正常終了/compiled remap/toolchain/source/object/profile hashを含むreview済み実run manifestであり、未知producer/profileの由来を推測しない。

native追加時は同compiler/sourceを固定し、Linux compile時remapで元workspace source pathを使う。`profile_roots`配下の全profraw/profdataを列挙済み集合と照合する。Macのprofile rootには元mergedprofdataも存在するため、producerの`auxiliary_profiles`へSHA付きで宣言する（merge対象ではなく監査対象）。対象workspaceの新cfg filesを捨てるfilterは追加しない。native hostが別workspaceでも元Mac universeを置換しない。

実profilesのfunction名/hash/counter inventoryは公式`llvm-profdata show --all-functions --counts --text`で得る。元Macは保存capture bundleを一つのbaseline producerとして扱う。旧個別runのPID/exit由来が欠ける制約は残し、baseline以外の新producerに同じ省略を許さない。plan SHAの固定はこの不足を後から実行証明へ変えるものではない。

独自コードは公式JSONの構造・由来・整数thresholdの検査だけを行い、行counterのmax/union・LCOV結合・JSON count書換えはしない。`percent`だけは原cargo JSONと公式exportの既知float表示差を比較から除く。全整数counts/segments/function/regionは比較対象。


## 既存native collectorの実nested evidence形式

native producerの`evidence`は`[{"path":".../run-manifest.json","sha256":"..."}]`。run-manifestは`source_snapshot`(元physical SHA付きartifact)、`compiler`、`objects`、`profiles`、`evidence`(全下記ファイルのartifact list)、`normal_exit:true`を持つ。元証拠をflatな申告値へ置換しない。

必須linked証拠はbuild-results.json（各binaryの実argv/exit0/binary SHA）、build-environment.json（RUSTFLAGSのcompile-time workspace remap、encoded flags非上書き）、source-before/after.json（元628項目の全SHA一致）、rustc-linux.txt、LLVM両version txt、container build/probe実command結果、各kind-probe-result.json（実argv/PID/normal_close:true/exit0/正常終了時刻/実binary・object・raw SHA）。全linked SHAを検証し、`/artifacts`から保存先へのpath対応も固定する。新しい形式や不足はexit2。

全実行のstdout/stderr/argv/exit/SHAを残す。`--debuginfod=false`と空のbuild-ID search directoryを指定し、明示objects以外の自動取得に依存しない。`--dump`はLLVM22でJSON stdoutの前にInstantiationGroup診断を出すため最終JSON exportには使わない。stderrはwarningを含め全て失敗とする。

元cargo JSONの`cargo_llvm_cov`付加metadata(version0.9.1/manifest_path)とpercent表示差だけは公式再現比較から分ける。ここでの0.9.1/LLVM22は保存済みv2履歴入力の記述であり、現在の実行toolchainはRust1.100.1/LLVM23.1.5/cargo-llvm-cov0.9.4を使う。全整数値・mappingを維持する。非空MCDC/expansion等の現validatorが解釈できない形式は省略せずexit2（対応実装と回帰が必要）。

このCLIの入力plan SHAはreview対象を固定するものであり、自己申告manifestを実行証明へ昇格する署名ではない。元Macには旧個別PID/exitの完全な実行manifestがないという制約を残す。新nativeでは実nested証拠全体を検査する。


## Root workspace metric（v2）

SHA固定した実`cargo metadata --locked --all-features --no-deps`のworkspace_members全7件を各manifest/source snapshotへ照合し、全member配下の全Rust候補を自動列挙する。元628source中の候補と実treeの全Rust filesが一致しなければ失敗。OS cfg/実行有無を理由に候補を省略しない。

各producerとmatrixについて、ignore無し・source指定無しのfull mapping empty/real exportを保存する。別workspace harness等はこの監査から除去しない。metric exportには元ignore regexと公式`--sources <全候補>`を同時適用する。final JSONはLLVMの原出力であり、JSON countsやLCOVを加工しない。

unfiltered内の全member候補（元ignoreに該当する従来tests等を除く）がscoped JSONのfilesへ正確に残り、各fileの全整数値/segments/summaryが同じであることを検査する。functions/regionsは公式exporterが全mappingを保持するため、unfilteredとscopedの全function mapping/countを双方向照合する。新Linux cfg file omissionも非0。

別workspace harnessは元DoDのmetric外であり、新たな必須100%対象へ拡張しない。profile/object/provenanceとfull mappingは保持する。原Mac scoped exportは元146files/5860functions/regions/segments/整数counts完全再現が必須。原Mac baselineを保持し、表示/gateは同一最終scoped JSONだけから固定100/0を判定する。


profile名に複数hashがある場合、JSONにhashがないため余剰未消費recordの対応を証明できない。このv2では同name/異hashを保守的にexit2とする（公式LLVMが合法な複数hashを保持できることとは別の受入ガード）。Mac5153/native1924/matrix7077実recordsに複数hash名は0件。単独wrong hashはLLVM warning、正しいhashに未知hashを混ぜた場合は独自の由来検査で拒否する。

`#[path]`由来の`..`はownership/source SHA照合時だけlexical canonical pathと実path解決一致を検査する。実source SHAが一致しなければ拒否する。公式JSON filename/function/regionを改名したりcountsを変更したりしない。scope内の曖昧な複数file aliasも非0とする。


## LLVM 23 の raw レコード

単一の profraw 内で同名・同 hash のカウンターが複数出現した場合、当該ファイル単体を公式 llvm-profdata で indexed 化する。全出現を含むカウンターの整数和と公式結果の完全一致を要求する。異なる長さ、桁あふれ、欠落、indexed 内の重複は拒否する。入力ファイルは変更せず、producer 全体と matrix の照合も別途行う。

## 同shape function重複の拒否（独立review P2修正）

function hashを持たないexport JSONの同shape重複は、このv2では両入力とも明示的に拒否する。mapping-only比較でもcounter比較でも同じであり、同counterの重複にも対応済みとは主張しない。unique shapeだけを一つのcandidateへ対応させるため、`[0,1,1]`→`[0,0,1]`で一つのnonzero候補を再利用できない。将来合法な重複mappingを扱う場合は、別review付きの一対一対応仕様と回帰を必要とする。

この修正後はpure unitと保管JSONへのstatic適用だけを実行した。旧84未到達の実LLVM測定は修正前コードの履歴結果として保持し、修正後の実export済みという表現へ変更しない。新sourceの正式計測とanchor更新はroot担当。

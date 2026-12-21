# 0.3.1

- [x] #7 は 0.3.0 の公開版で Linux 実 IME の状態と原画を確認し Close。
- [x] #44 は egui と Floem の入力順序を単体テストで再現し、改行・送信とフォーカス離脱を検査。
- [x] #44 [専用 macOS ランナー](https://github.com/HiroyukiFuruno/katana-chat-ui/actions/runs/50771101028/job/156673734551) で 18 件の未確定、確定、取消と表示を照合。
- [x] #42 実 Docker で異なるイメージ、空の target、設定変更、排他、中断後の再利用を測定。
- [x] #31 保存済み証跡の再利用、改変・リンク拒否と、専用 target 2 回の回収後の LLVM 再集計を検査。
- [x] 0.3.1 の版、直接依存、7 構成の lock、Actions の参照を確認。
- [x] eb8d7af の全量検証は 3,467.76 秒、12,415 / 12,415 行、未到達 0、画像 15 枚一致。
- [x] 同じ 7 構成で画像検査の上限を 2 GiB にした e85972f は 2,691.52 秒。保存処理を追加改善した e10c622 は 2,820.78 秒。どちらも同じ品質条件を満たした。
- [x] [#46](https://github.com/HiroyukiFuruno/katana-chat-ui/pull/46) で最終 HEAD のレビュー 2 回、指摘 0、Ready、必須 CI、マージ、[Actions 公開](https://github.com/HiroyukiFuruno/katana-chat-ui/actions/runs/50799301596)。
- [x] 公開 5 crate、独立 consumer、[3 ホスト実 IME](https://github.com/HiroyukiFuruno/katana-chat-ui/actions/runs/50838037796)、アプリと対話 Storybook を専用環境で確認。#42、#44 を閉じ、マージ済みのローカルブランチを整理。
- [ ] #31 は [回収と再集計の確認結果](https://github.com/HiroyukiFuruno/katana-chat-ui/issues/31#issuecomment-7919231236) を記録済み。Issue の終了処理が残る。

#11 と #28 は本家の互換版公開後に取り込む。今回の公開を止めない。

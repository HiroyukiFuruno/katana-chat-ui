---
name: kcu-workflow-guide
description: katana-chat-ui の開発で、仕様管理（OpenSpec）、自己レビュー、静的検査（lint）、抽象構文木検査（AST lint）、コミット、PR 作成を組み合わせる入口スキル。
---

# kcu Workflow Guide

このスキルは、katana-chat-ui（kcu）で作業するときの入口です。
kcu は vendor 非依存の LLM chat UI と ACP client を提供する Rust library として扱い、親リポジトリの実装詳細を前提にしません。

## 基本方針

- [OpenSpec の方針](../../../openspec/project.md) に従い、`openspec/changes/` から対象の変更を特定する。新規なら仕様と検証条件を明記する。
- 対象の `proposal.md`、`design.md`、`specs/*/spec.md`、`tasks.md` から要件と作業順序を確認する。完了した変更だけをアーカイブする。
- 実装後は `$self-review` と `$lint-and-ast-lint` を使い、仕様ごとにテスト結果と差分を照合する。
- コミットと push は、ユーザーの明示指示があるときだけ `$kcu-commit-and-push` で行う。
- PR 作成は [kcu-create-pull-request](../create_pull_request/SKILL.md) に従い、base branch を照合して Draft で開始する。

## kcu の境界

- public API に UI framework 型や vendor SDK 型を漏らさない。
- ACP client、chat state、UI 実装を混ぜない。
- vendor 固有差分は UI 分岐ではなく capability や adapter 境界で表す。
- React、TypeScript、WebView 前提の設計を持ち込まない。
- 親リポジトリ固有の配布、翻訳、アイコン、変更履歴、画面 shell 前提を持ち込まない。

## 実装前チェック

1. `rtk proxy git status --short --branch` で作業ブランチと他者の変更を把握する。
2. `just --list --unsorted` または `Justfile` を読み、既存の入口を優先する。
3. バグ修正では先に回帰テストを置く。
4. 複数ファイルへ一括変更する場合は、変更前に `$kcu-bulk-modification-protocol` を使う。

## 完了前チェック

- `just check` と `just ast-lint` が必要な範囲で通っている。
- `allow`、exclude、検査条件の緩和で逃げていない。
- OpenSpec の tasks.md が実装状況と一致している。
- コミット前に結果を報告し、本人が承認した範囲だけを確定する。

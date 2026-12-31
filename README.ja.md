<!-- SPDX-License-Identifier: MPL-2.0 -->

[한국어](README.md)　·　[English](README.en.md)　·　**日本語**　·　[简体中文](README.zh-CN.md)

![V-Model Skill · 目標から検証可能な設計へ](docs/images/banner.ja.svg)

[1.6.0 のレビュー](vmodel-skill/references/review.md) では分野別の質問、文書出力、CI 検査、Cobertura の照合を選べます。

**実現したいことを伝えると、AI が重要な判断を一緒に整理し、実装の順序と各段階の確かめ方を 1 つの `design.md` にまとめます。**

[使い始める](#使い始める) · [インストール](#インストール) · [設計例](examples/handover.ja.md) · [チェックツール](#検証)　|　[v1.6.0](https://github.com/GIY0201/V-model-skill/releases/tag/v1.6.0) · [MPL-2.0](LICENSE)

アプリ単体でも、センサー・ファームウェア・ソフトウェアを組み合わせたシステムでも、同じスキルを使えます。GitHub Spec Kit をインストールせずに、普段のチャットで始められます。

**インストール後の呼び出し方**　Codex では `$vmodel-skill`、Claude Code では `/vmodel-skill` に続けて目標を入力します。

[韓国語の実例](vmodel-skill/examples/lesson.ko.md)で新しい試験と保存記録の照合を区別します。`"exact": true` を指定すると、余分な動作や重複も検出します。

**v1.6.0**　自動更新を登録済みの 1.5.1、1.5.2、1.5.4、1.5.5 は次の定期確認で更新されます。自動更新版は動作検証計画のない記録の従来の判定と終了コードを維持し、動作未確認と表示します。完了報告前に `--require-assurance` で確認してください。完全版 ZIP と Python パッケージでは `--run` が使え、最終確認時に動作検証が必須です。 [検証手順](vmodel-skill/references/assurance.md) · [自動更新](README.updates.md)

**承認された範囲での継続実行**　全体の実装を依頼すると、各段階で検証し、承認済みの範囲で修正と再テストを続けます。進捗報告のたびに再承認を求めず、指定した確認地点で停止します。特定の受け入れ判断だけを保留した場合は、独立した作業を続けます。[進め方の例（韓国語）](vmodel-skill/references/execution-modes.md)

**v1.5.1**　構成図のボックスと接続に、わかりやすい名前と一文の説明、用語の補足が付きます。スキルが呼び出される条件を設計記録に関わる作業に絞りました。参考文書を[自動記録](vmodel-skill/references/progress.md)、[元データと管理形式](vmodel-skill/references/evidence.md)、[実行制御](vmodel-skill/references/execution-control.md)に分け、管理形式 4 の[完成例](vmodel-skill/examples/locker.form4.ko.md)を追加しました。

**1.4.0 以降の変更**　記録の改訂番号を上げただけで過去の試験結果が失われることはなくなりました。[管理形式 4](vmodel-skill/references/evidence.md) では検証ごとの判定基準を一度だけ固定し、その基準が依存する要求やインターフェースの内容も併せて残します。単位や失敗時の動作が実際に変わった場合のみ、その判定を保留します。元の観測と現在の判断を 2 行に分けて示し、いま資料を読めない状態と設計が変わった状態を区別します。

**v1.4.0**　韓国語のダッシュボードで構成図、動作の流れ、検証の根拠を確認できます。プロジェクトごとに[自動記録を設定](vmodel-skill/references/progress.md)すると、別の AI に作業を引き継げます。

[自動更新版 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-v1.6.0.zip) · [完全版 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-full-v1.6.0.zip) · [PyPI](https://pypi.org/project/vmodel-skill/1.6.0/) · [Python wheel](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel_skill-1.6.0-py3-none-any.whl)

Python パッケージは任意です。新しい仮想環境で PyPI からインストールし、`vmodel-skill path` で場所を確認します。AI ツールの登録とプロジェクトの接続は別に行います。

```sh
python -m pip install vmodel-skill==1.6.0
vmodel-skill path
```

**オフラインで例を確認する**　ソースまたはインストール用 ZIP を展開し、親フォルダーで最初のコマンドを実行します。wheel の場合は、2 番目のコマンドの SKILL_PATH を上の出力に置き換えます。Windows では python3 の代わりに py -3 を使います。

```sh
python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md -o locker.html
```

```sh
vmodel-skill dashboard "SKILL_PATH/examples/locker.ko.md" -o locker.html
```

locker.html で **동작 흐름 → 문 열림 확인 → 응답 유실**（動作の流れ → 扉の開放確認 → 応答の消失）を選びます。**검증 근거**（検証の根拠）で V-missing が保留された理由を、**오픈소스 및 글꼴 고지** でライセンスを確認します。

## 使い始める

[SKILL.md](vmodel-skill/SKILL.md) をチャットに添付するか、全文を貼り付けます。コーディングエージェントに[インストール済み](#インストール)なら、そのまま次のように依頼できます。

```text
シフト交代の後、変更前の注文を見て
ドリンクを作るミスを減らしたいです。
まずは設計だけお願いします。
重要な判断は私に相談してください。
実装順序と各段階の合格基準を
日本語で提案してください。
```

**設計を左右する質問**　「お客様はいつまで注文を変更できますか？」

ドリンクを作り始める直前まで変更できるお店では、画面を開いた時点で一度確認するだけだと、その後の変更を見落とします。そこで、**調理を始める時点で注文のバージョンを再確認する**設計を提案します。

![カフェの引き継ぎ例。G-01 は実際のドリンク、R-01 は旧版の拒否、I-01 は変更の再確認、D-01 はバージョン不一致時に注文状態が変わらないことを確認します。](docs/images/v-model.ja.svg)

各行を左から右にたどってください。Vモデルでは設計を決める段階で、その結果をどう確かめるかも決めます。

| 設計記録 | この例で決めたこと |
| --- | --- |
| **目標** · `G-01` | 交代したスタッフが最終注文どおりにドリンクを作る。 |
| **実装順序** · `M-01 → M-02` | まずサーバーでバージョンを照合し、次に画面で変更を再確認できるようにする。 |
| **利用場面での確認** · `V-01` | 交代前にホットからアイスに変更し、次のスタッフが実際にアイスを作るかを確かめる。 |

[設計記録の全体と 5 件のテストを見る →](examples/handover.ja.md)

<details>
<summary><strong>ハードウェアが関わると何が変わりますか？</strong></summary>

自動給水システムを例にすると、画面の色は目視で確認できます。ポンプの不具合で水があふれる恐れがある場合は、故障原因と影響まで詳しく調べます。

- **制御装置** — センサー信号の途絶を模擬し、運転要求が解除されるかを確認します。
- **実機** — 停止命令を出した後に、水が本当に止まったかを測定します。ポンプがなければ実機テストは保留します。
- **変更の影響** — センサーの単位が変わったら、換算式、しきい値、関連するテストを見直します。独立した画面の書式は維持します。

[設計の詳しさと故障分析の例（韓国語）](vmodel-skill/references/design-workflow.md)

</details>

## インストール

**自動更新（任意）**　Python 3.9 以上で [更新ツール](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/skill-updater.pyz)をダウンロードし、保存先で `python3 -I skill-updater.pyz enable` を一度実行すると、ユーザー用のスキルをインストールまたは登録し、互換性のある安定版を毎日確認します。Windows では `py -3` を使います。プロジェクト用のコピーは変更しません。[移行と復元（韓国語）](README.updates.md)

**通常のチャット**では[使い始める](#使い始める)の手順だけで十分です。Python は不要です。新しいチャットで再開するときは、指示書と最新の設計記録を渡します。

**コーディングエージェント**ではプロジェクト内に配置します。

1. インストール用の [vmodel-skill-v1.6.0.zip](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-v1.6.0.zip) をダウンロードして展開します。サンプルとテストも必要な場合は、[このバージョンのソースコード](https://github.com/GIY0201/V-model-skill/archive/refs/tags/v1.6.0.zip)を入手してください。
2. `vmodel-skill/` フォルダー全体を次のいずれかの場所にコピーします。

**旧バージョンからの更新**　ローカルの変更をバックアップし、プロジェクトとユーザーのスキル検索先から旧フォルダーまたはリンクを移動してください。新しい ZIP の `vmodel-skill/` だけをインストールし、新しいセッションを開きます。既存の `design.md` は引き続き使えます。

[最新リリース](https://github.com/GIY0201/V-model-skill/releases/latest) · [リリース履歴](https://github.com/GIY0201/V-model-skill/releases)

| ツール | プロジェクトのルートから見た配置先 |
| --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/vmodel-skill/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/vmodel-skill/` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.gemini/skills/vmodel-skill/` |

新しいセッションで「`vmodel-skill` を使って、カフェの引き継ぎ手順を設計してください」と依頼します。認識されないときは、配置先の直下に `SKILL.md` があるか、プロジェクトの信頼設定が適切かを確認してください。

スキルの指示書とチェックツールの既定のメッセージは韓国語です。AI の回答言語は指定できます。チェック結果は `--json` で構造化データとして取得できます。

## 進め方

Claude Code で検証のたびに報告を受け取るには、プロジェクトのルートで `python3 -I vmodel-skill/scripts/stage_reports.py` を実行し、新しいセッションで実装を依頼します。[使い方と制限（韓国語）](vmodel-skill/references/execution-modes.md)。通常の会話では途中報告が遅れることがあります。

| 目的 | 依頼の例 |
| --- | --- |
| 一段階ずつ確認 | 「最初の段階だけ実装し、テスト結果を見せてから止まってください。」 |
| 目標まで進める | 「合意した設計とテスト方法に従ってすべて実装し、各段階の検証結果を報告してください。デプロイは保留してください。」 |
| 変更の影響を確認 | 「注文の変更期限が変わりました。見直すべき設計とテストを教えてください。」 |

ファイルに書き込めない場合は Markdown で記録を受け取ります。別の AI に引き継ぐときは、未解決の質問、承認された作業範囲、実行できなかったテストも残します。

## プロジェクトダッシュボード

[ロッカーの例](vmodel-skill/examples/locker.ko.md)を開き、**동작 흐름** を選びます。機能とシナリオに応じてシーケンス図、アクティビティ図、状態図と関連する検証を表示します。[記録と起動ファイルの作成方法](vmodel-skill/references/dashboard.md)（韓国語）。

```sh
python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md --serve
```

## 検証

**設計にテストが対応しているか**と、**そのテストに合格したか**を分けて確認します。Python 3.9 以上の標準ライブラリだけで実行できます。

[カフェの例](examples/handover.ja.md)が入った**リポジトリのルート**で次のコマンドを 1 つずつ実行します。スキル ZIP にはロッカーの例のみが含まれます。Windows の Python ランチャーを使う場合は `python3` を `py -3` に置き換えてください。

```sh
python3 vmodel-skill/scripts/check_design.py examples/handover.ja.md
python3 vmodel-skill/scripts/check_design.py examples/handover.ja.md --final
```

| チェック | この例の結果 | 理由 |
| --- | --- | --- |
| 既定 | **合格** `0` | 設計にテストが対応しています。 |
| `--final` | **保留** `1` | 必須テスト 5 件とも実行記録がありません。 |

<details>
<summary><strong>変更の影響と JUnit のテスト結果を確認する</strong></summary>

`R-01` が変わったと仮定し、見直しが必要な設計とテストを確認します。

```sh
python3 vmodel-skill/scripts/check_design.py examples/handover.ja.md --changed R-01
```

`--previous` で 2 つの記録を比較し、`--junit` でプロジェクト、ビルド、環境、基準の版が合うテスト結果を照合します。自動処理には `--json` が使えます。入力形式のエラーは終了コード `2` です。

ツールが読み取るのは `vmodel` ブロックです。元の依頼と照らし合わせ、要求の抜け、テストで目的を確かめられるか、必要な利用者の受け入れが済んでいるかを別途確認してください。

韓国語の資料 · [チェック形式](vmodel-skill/references/checks.md) · [記録のひな型](vmodel-skill/assets/design-record.md) · [実行と引き継ぎ](vmodel-skill/references/execution-modes.md)

</details>

## 貢献者

[@GIY0201](https://github.com/GIY0201) · [貢献者一覧](https://github.com/GIY0201/V-model-skill/graphs/contributors)

## ライセンス

`GIY0201/V-model-skill` のスキル、チェックツール、テスト、ドキュメント、サンプル、図には [Mozilla Public License 2.0](LICENSE)（MPL-2.0）が適用されます。[インストール用パッケージ](vmodel-skill/LICENSE)にもライセンスの全文を同梱しています。

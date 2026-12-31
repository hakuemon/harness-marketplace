# harness-marketplace

ハーネスエンジニアリングの共通基盤を配布するプラグインマーケットプレイス。

## 実行形態の前提

一次対象は**対話セッション + bypassPermissions**(人間が起動・指示し、Claude がターン内を自律走行、ガードレールが実行中を守る。サブスクリプション枠内で完結)。`claude -p` / Agent SDK は Stage 4(完全自律)の任意オプション。プランのログインで使う分は、対話と同じサブスクリプションの枠から引かれる(2026-06-15 に予定されていた別枠のクレジットへの変更は、2026-12-29 の時点で保留中。[公式ヘルプ](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan))。API キーで使う分は別の課金になる。

## 動作要件

- WSL2 / Linux(検証環境: WSL2 Ubuntu)
- `python3` が PATH にあること(L2 ルール強制エンジンの実行に必要)
- Claude Code 2.1.295 以降(フックが動けないときに操作を止める `onFailure` に必要)

> **編集と Bash がすべて止まったとき**: エラーに `blocking because onFailure is "block"` と出ていれば、フックが起動できないか、30 秒で返っていない。フックは導入マシンの全プロジェクトで動くため、`/harness:init` をしていないプロジェクトでも止まる。Claude には直せないので、人間がターミナルで次のどちらかを行う。
>
> - `python3 --version` が通るように直す
> - `claude plugin disable harness@meta-harness` で一時的に無効にする(戻すときは `enable`)。無効の間、L2 のルールは効かない

## 構造

```
harness-marketplace/
├── .claude-plugin/marketplace.json    # 配布カタログ
└── plugins/harness/                   # プラグイン本体(共通・不変層)
    ├── .claude-plugin/plugin.json     # version 0.4.4
    ├── hooks/hooks.json               # PreToolUse: 編集系 + Bash で harness-guard を起動
    ├── scripts/                       # Python3 標準ライブラリのみ
    │   ├── harness-guard.py           # ルール強制エンジン
    │   └── harness-verify.py          # 整合検証エンジン(check / render / template)
    ├── skills/
    │   ├── init/                      # /harness:init
    │   │   ├── SKILL.md
    │   │   └── templates/             # 生成物の雛形(プロジェクト固有・可変層の源)
    │   ├── verify/                    # /harness:verify
    │   └── git-flow/                  # 出荷ワークフロー
    └── tests/                         # pytest(guard / verify / 版号)
```

## 設計

今の設計は [docs/design/architecture.md](docs/design/architecture.md) の 1 冊にまとめてある。目的、強制の仕組み、プロジェクトに置くファイル、既知の制約まで、初めて読む人はここから。`docs/design/` のほかの文書は経緯の記録(`harness-verify-spec.md` だけは、今も有効な verify の仕様)。

## v0.2 の中核: 三層強制モデル

| 層 | 手段 | 生成・所在 |
|---|---|---|
| L1 | permissions の deny(bypass 貫通) | init が `.claude/settings.json` に生成 |
| L2 | harness-guard.py(全許可モードで発火) | プラグイン同梱。プロジェクトの `.claude/harness-rules.json` を実行時に読む |
| L3 | prompt/agent フック(意味判定) | 不採用(2026-12-29 決定)。該当ルールは advisory |

ルールは `action`(deny=NEVER / ask=CONFIRM)×`layer` の二軸。CONFIRM はモード対応: 通常モード=確認ダイアログ / bypassPermissions=**deny+停止指示**(自律実行は人間の承認が要る操作で停止し、計画を提示して終わる)。

**ask の実効性(v0.2 実機検証):** 主戦場は **auto/acceptEdits モードでの割り込み**(自動承認中に本来出ないダイアログを出す)と **bypass での停止変換**。通常モードでは標準の確認に理由文が添えられるだけで、確認の回数は変わらない。

失敗時挙動: ルールファイル**不在=オープン**(未導入プロジェクトを邪魔しない)/ **破損=クローズ** / 内部エラー=準クローズ / フック自体が動けない=クローズ(`onFailure`、v0.3.1)。詳細は[設計書 §4](docs/design/architecture.md#4-フックがルールを評価する流れ)。

> **脅威モデル**: このエンジンが守るのは誠実なエージェントの逸脱・ミス・コンテキスト喪失。v0.2.1 で「**誠実なフォールバック迂回**」(編集ツール失敗時に Bash の `>>`/`sed -i` 等へ自然に流れる経路 — 実機で実証)を明示的に守備範囲へ追加し、companion ルールで塞いだ。ただし regex はヒューリスティック(`cd` 後の相対パス・変数展開・インタプリタ経由の書込は拾えない)。意図的・回避的な迂回への防御は sandbox / OS レベル隔離の領域(フェーズ成熟度 3〜4 で検討)。

## v0.2.1 の変更点

1. **固定 companion ルール `protect-harness-files-bash`**: ハーネス定義ファイル(harness-rules.json / settings*.json)への Bash 経由書込(`>` `>>` / `tee` / `sed -i` / `cp` / `mv` / `rm` / `truncate` / `touch` / `dd` / `ln`)を deny。エンジン変更なし(ルール定義のみで実現)
2. **プロジェクト固有 path_glob ルールへの companion 提案**: /harness:init が「Bash 書込ガードも付けるか」をルールごとに確認(勝手に増やさない)
3. **rules.md テンプレ更新**: 「Bash 経由でも同じ(編集ツール失敗時に Bash で代替しない)」の散文 NEVER と、ask のモード別実効性の注記を組み込み
4. **検証手順の更新**: セッション再起動後に `/hooks` でプラグイン由来フックの実在を確認するゲートを追加(インストール/更新直後はフックがロードされないことがある — 実機で確認)

## v0.2.2 の変更点

1. **git-flow スキル**(`skills/git-flow/`): 実装完了タスクを規約に従って自律出荷(ブランチ→コミット→push→PR)する。発動の錨は checklist のタスク完了。**PR まで自律 / マージは MERGE_MODE(auto / manual)で分岐**(manual では PR が人間のレビューゲート)。教育層であり、強制は harness-rules.json が担う二段構え(追加フックや settings.json 改変は不要)
2. **init の git-flow 統合**: /harness:init が採用可否と規約値(base ブランチ・TYPE 語彙・MERGE_MODE 等)を確認し、`docs/claude/git-flow.md`(規約値)と 2 ルール(`no-direct-push-to-base`=base 直 push を deny / `no-merge-on-manual`=MERGE_MODE=manual 時に `gh pr merge` を deny)を生成する。**安全側デフォルト = manual**(auto 移行は人間がルールを削除)。git 管理外プロジェクトではスキップ。base 上 commit は教育層に委ね、追加フック・settings.json 改変は不要
3. **エンジンのテスト資産**(`tests/`): harness-guard.py の pytest 回帰テスト 33 ケース(終了経路の不変条件・deny 優先・path 両形照合・companion 真陽性/偽陽性・失敗時 A/B/C 等)+ GitHub Actions CI(py3.10/3.12)。エンジン改修時の回帰を自動検出

## v0.3 の変更点

- **`/harness:verify` を追加**(設計レビュー指摘2への対応): 生成物の整合検証。`check`(A: harness-rules.json 構造 / B: rules.md ドリフト / C: settings↔L1 整合 / D: MERGE_MODE 整合 / E: 運用ゲート)・`render`(rules.md 生成節の決定的再生成)・`template`(テンプレート lint、CI 組込済)
- **決定的レンダラ**: rules.md の生成節は文字通り f(harness-rules.json) の出力になり、「JSON が正・md は描画結果」が機械保証に格上げされた。維持フローの「Claude に再生成を依頼」は「render 実行」に置換
- **終了コード規約**: verify は 0(緑)/ 2(所見)/ 3(内部エラー)。**exit 1 はリポジトリ全域で意図的に不使用**(未知のクラッシュ経路のカナリア)
- **既存プロジェクトの移行**: [docs/MIGRATION-0.2.2-to-0.3.md](docs/MIGRATION-0.2.2-to-0.3.md)(rules.md のマーカー差し替え+初回 render のみ)
- 設計記録: [docs/design/harness-verify-spec.md](docs/design/harness-verify-spec.md)

## v0.3.1 の変更点

新機能なし。古い記述と抜け漏れの整理、および Claude Code 2.1.358 での再検証に基づく修正。

**挙動が変わるもの**

1. **フックが動けないときは操作を止める**: `hooks.json` に `"onFailure": "block"` を追加した。これまでは、python3 が無い・起動に失敗する・30 秒で返らない場合に、禁止コマンドも調べずに通っていた。代わりに、python3 が壊れると未導入のプロジェクトでも編集と Bash が止まる(直し方は「動作要件」)。ルールファイルが無いプロジェクトを素通しする挙動は変わらない
2. **不備のある `match` を設定破損として止める**(設計レビュー指摘6): hook ルールの `match` に `tool` と、`command_regex` か `path_glob` がそろっていなければ、ルール違反ではなく「harness-rules.json の破損」として理由を示す。**修復まで編集と Bash が止まる点は、空の `match` ではこれまでと変わらない**。条件は `/harness:verify` の A-MATCH と同じ。`{"tool": "NotebookEdit"}` のようなツール丸ごとの禁止も受け付けなくなり、残っていると同じように全体が止まる。permission 層の `deny` に `"NotebookEdit"` と書き換える
3. **CONFIRM ルールの雛形を編集系 4 ツールに拡大**: 雛形が `Edit|Write` だけで、NotebookEdit などが確認なしに通っていた
4. **L1 の自己保護を `Edit(...)` 3 件に整理**: `Write(パス)` は照合されず、起動時に警告が出る。`Edit(パス)` が編集系ツールすべてに効くため、守られる範囲は変わらない
5. **init の自己ブロックを回避**: 保護対象 3 ファイルは下書きに出し、配置は人間が 1 コマンドで行う

3〜5 は新しく init するプロジェクトに効く。導入済みのプロジェクトは、必要なら人間が harness-rules.json と settings.json を直して render する。

**文書だけのもの**: 更新手順(ターミナルでは `plugin update` も要る)、通常モードの ask 表示、権限モードの前提、構造ツリー、ロードマップ、init の移行案内、雛形に残っていた「L3 実装後の昇格候補」の表記、テストの説明。

> **権限モードの前提が変わった**: 対話セッションは、設定がなければ auto モードで始まる(2.1.284 以降)。CONFIRM は auto では確認ダイアログ、bypassPermissions では deny+停止になる。`defaultMode: "bypassPermissions"` はプロジェクトの settings では無視される(2.1.257 以降)。

## v0.3.2 の変更点

新機能なし。既存プロジェクトへの導入で見つかった 3 件の修正。エンジン(harness-guard.py)と検証(harness-verify.py)の動きは変わらない。

1. **`no-direct-push-to-base` の見逃しと誤発動を修正**: `git push origin main; echo ok`(`&&` `|` `)` の直前も)・`git -C <パス> push origin main`・`git push origin "main"`・`+main` を止める。作業ブランチの push の次の行に `git switch main` があっても止めない
2. **`no-force-push` を雛形に追加**: git-flow スキルは「L2 で禁止」と説明していたが、雛形に無かった。git-flow 採用時に生成し、作業ブランチへの force push と `--force-with-lease` も止める
3. **init の手順に、既存の設定ファイルの統合・控え・確認を追加**: 既存の `settings.json` / `settings.local.json` は足すだけの統合にし、配置のコマンドがリポジトリの外へ控えを取って `cmp` で一致を確かめる

**拾えないもの**: base 上での引数なしの `git push`、`git push origin HEAD`、`--all` / `--mirror`、変数、`bash -c "…"` の中の push。コミットメッセージなどの文中に `git push origin main` と書くと、止まることがある。

**導入済みのプロジェクト**: 1 と 2 は新しく init するプロジェクトに効く。`.claude/harness-rules.json` はプロジェクトの所有物なので、プラグインを更新しても変わらず、更新後の作業は必須ではない。取り込むなら、人間が雛形の該当ルールを写し(`{{BASE_BRANCH}}` は base 名に置き換える)、`harness-verify.py render` と `check` を実行する。

## v0.4.0 の変更点

人間と AI の認識のずれを防ぎ、人間のレビューの負担を減らす 3 本柱。エンジン(harness-guard.py)、検証(harness-verify.py)、`.claude/` の 3 ファイルの形式は変わらない。決めた経緯は [docs/design/harness-v0.4.0-design.md](docs/design/harness-v0.4.0-design.md)。

1. **合意アンカー**: 今の作業の合意(目的、スコープ外、決めたことと却下した理由、対象の正典、次の一手)を `docs/claude/active-context.md` に書く。CLAUDE.md から `@` で読み込むので、セッションの開始時と会話の要約の直後に読み直される。要約に古い合意が残っていてもアンカーに従うよう、CLAUDE.md の文面と、変えた判断の書き方(日時、人間の指示、何から変えたか)を決めた。戻るのは、書いた合意だけ
2. **3 段階の仕分けレビュー**: PR の本文と完了報告を 🔴 人に見てほしい急所(最大 3 点)→ 🟡 AI が自分で決めたこと(6 項目)→ 🟢 機械で確認済み、の順にする。🟡 は自己申告なので、「なし」でも判断が無かった証拠にはならない
3. **正典の同期**: init のときに正典の一覧を `git-flow.md` に書き、PR に「更新したもの」か「更新不要とその理由」を必ず書く

**挙動が変わるもの**: `MERGE_MODE=auto` でも、🔴 か前からの失敗があれば、マージせず PR で止まる。

**導入済みのプロジェクト**: プラグインを更新すると git-flow スキルは新しくなるが、プロジェクトのファイルは変わらない。[docs/MIGRATION-0.3.2-to-0.4.md](docs/MIGRATION-0.3.2-to-0.4.md) に沿って移行する。

## v0.4.1 の変更点

新機能なし。v0.4.0 のレビューと、設計書の整理で見つかった抜けの修正。ルール強制エンジン(harness-guard.py)、`.claude/` の 3 ファイルの形式は変わらない。

**挙動が変わるもの**

1. **終わった作業の合意が残らないようにした**: `MERGE_MODE=manual` で作業ブランチに居たまま次のセッションを始めると、マージ済みでもアンカーが空に戻らなかった。開始手順で、アンカーが空でなければ、今のブランチに関わらず PR の状態を調べる。途中の作業なら、人間に聞かずに続ける
2. **検証をコミットの前に移した**: git-flow の順番は「見直し → 検証 → コミット → push → PR」になる。検証に失敗すると、変更はコミットされずに手元に残る。push のあとの直しは追加のコミットにし、amend や force push はしない
3. **見直しで新規ファイルも読む**: `git diff` には、git に追加していないファイルが出ない。🟡 から漏れやすかった
4. **`/harness:verify` が、壊れたルールで落ちずに原因を示す**: `id`・`match`・`description` などの欠けや型の違いを、内部エラー(exit 3)でなく所見(exit 2)で出す。このときは B〜E を調べない
5. **`/harness:verify` が、`~/` で始まる Auto memory の保存先を受け付ける**
6. **init が `settings.local.json` を git から外したかを確かめる**: コピーで置くと自動では外れず、git-flow の `git add -A` でコミットされるおそれがあった。`.gitignore` が `.claude/` をディレクトリごと無視している場合の直し方も改めた(`!` の行を足すだけでは戻らない)

**文書だけのもの**: アンカーの説明コメントを消さない注意と、日時へのタイムゾーンの追加、移行時に動作確認の項目を引き継ぐ手順、承認後に checklist へ起票する 1 文、verify と git-flow のスキルに残っていた古い記述。

**導入済みのプロジェクト**: [docs/MIGRATION-0.3.2-to-0.4.md](docs/MIGRATION-0.3.2-to-0.4.md)(今は v0.4.4 までまとめて移行できる)。**移行の前でも、`.claude/settings.local.json` がコミットされていないかを確かめることをすすめる**(`git ls-files .claude/settings.local.json` が何も出さなければよい)。

## v0.4.2 の変更点

新機能なし。実機テストで見つかった、片付けの抜けと文章の直し。スクリプト(harness-guard.py、harness-verify.py)、`.claude/` の 3 ファイルの形式、git-flow スキルは変わらない。

**挙動が変わるもの**

1. **計画だけを頼まれたときも、先に前の作業を片付ける**: v0.4.1 で足した片付けの手順は、必要なときだけ読む `operation.md` にしか無かった。マージ済みの PR のあとで「次のタスクを。まず計画だけ」と頼むと、Haiku が 2 回とも片付けを飛ばし、終わった作業の合意を残した。毎回読み込まれる CLAUDE.md の「合意アンカー」に 1 行を足すと、同じ場面で Haiku は 5 回とも片付けた。マージ待ちと途中の作業では、アンカーを消さない

**文書だけのもの**: git-flow を使わないプロジェクトでの読み替え(正典の一覧、導入前からの失敗、検証コマンドの置き場)を `operation.md` の 1 つの表にまとめた。逸脱ログの書き手を「決めるのは人間、記入は Claude もする」に直した。移行手順に、抜けていた書き換え 2 件、逸脱ログの「適用元」の更新、GitHub のリモートが無い場合を足した。

**導入済みのプロジェクト**: [docs/MIGRATION-0.3.2-to-0.4.md](docs/MIGRATION-0.3.2-to-0.4.md)。v0.3.x、v0.4.0、v0.4.1 のどれからも、直接いまの版へ移行できる。プラグインを更新するだけでは CLAUDE.md は変わらないので、片付けの抜けは残る。

## v0.4.3 の変更点

新機能なし。実機テストと、2 つの既存プロジェクトの移行で見つかった抜けの修正。スクリプト(harness-guard.py、harness-verify.py)、`.claude/` の 3 ファイルの形式、CLAUDE.md の雛形は変わらない。

**挙動が変わるもの**

1. **合意と、AI が決めたことを分けて書く**: 計画を承認すると、Sonnet が、人間の触れていない細部(保存先の決め方、読み込みに失敗したときの動きなど)まで、アンカーの「合意した判断」に書くことがあった(5 回中 4 回)。合意に入った判断は PR の 🟡 に出ないので、人間が気づく機会が無くなる。アンカーに「AI が決めたこと(人間は未確認)」の節を足し、合意に数えるのは人間が言葉で決めたか選んだことだけにした。🟡 には、この節の内容も入れる
2. **マージ待ちのタスクを、もう一度始めない**: base に戻ると、マージ待ちの作業は `checklist.md` でまだ「未着手」に見える。次のタスクを選ぶ前に、開いている PR を調べる
3. **計画だけを頼まれたときは、ビルドやテストを動かさない**: 承認されて、コードに触る前に動かす。壊れていることに気づくのは、計画のあとになる
4. **リモートが無いプロジェクトで、base に取り込む前に合意を消さない**: タスクが完了でも、取り込んでいないコミットがあれば、人間に確認する

**文書だけのもの**: 前からの失敗が残る検証にはチェックを付けない、導入前からの失敗を逸脱ログの残課題に重ねて書かない、PR のタイトル・本文・`checklist.md` の場所がプロジェクトごとに違う場合。`rules.md` の advisory の見出しから NEVER を外した(CONFIRM のルールも載るため。新しく init するプロジェクトだけに効く)。起草の場所、フックの `onFailure`、verify の仕様の細部、スモークテスト 2 の条件。README と git-flow スキルに残っていた、ほかのプロジェクトの名前を一般的な言い方に直した。

**実機テストの結果**(2026-12-31、v0.4.2 と同じ会話で比べた): 人間の触れていない細部を合意に書かなかったのは、Sonnet が 0 / 3 → 5 / 5、Haiku が 0 / 2 → 4 / 5。マージ待ちのタスクは、2 つのモデルを合わせて 0 / 3 → 5 / 5 で選ばなくなった。Haiku には弱点が残る。上限を超えたときの扱いのような細部を合意に混ぜることや、PR の 🟡 で AI の判断を「合意済み」と説明することがあるので、「合意した判断」の節と 🟡 は人間も目を通す。回数と未確認の点は [設計書の §11](docs/design/architecture.md#11-確かめたことと未確認のこと) にある。

**導入済みのプロジェクト**: [docs/MIGRATION-0.3.2-to-0.4.md](docs/MIGRATION-0.3.2-to-0.4.md)。v0.3.x 以降のどの版からも、直接いまの版へ移行できる。プラグインを更新するだけでは、アンカーと `operation.md` は変わらない。

## v0.4.4 の変更点

新機能なし。ほかの 2 つの AI モデルにレビューしてもらい、見つかった手順の抜けのうち、実際の開発で使う前に直すものだけを直した。スクリプト(harness-guard.py、harness-verify.py)、`.claude/` の 3 ファイル、アンカーの雛形は変わらない。

**挙動が変わるもの**

1. **頼まれた所で止まる**: 「コミットして」ならコミット、「push して」なら push で終わる。これまでは、どちらも PR の作成まで進む書き方だった
2. **git-flow を採用していないプロジェクトでは、git-flow スキルを使わない**: `docs/claude/git-flow.md` が無ければ、値を推定して出荷することはしない。値が欠けていても、base ブランチと `MERGE_MODE` は推定しない
3. **合意に無いデータの削除などは、コミットの前に止まって聞く**: データの削除・上書き・切り捨て、外部への公開や送信、権限の拡大が対象。これまでは、PR の 🔴 に書いて進むこともできた。ほかの判断は、今までどおり 🔴 と 🟡 に書く
4. **検証が通ったタスクに、コミットの前に完了の印を付ける**: 付けないままマージすると、終わったタスクがまた選ばれるおそれがあった。前からの失敗だけが残るときも付ける
5. **設計書を直すのは、🟡 と 🔴 を拾ったあと**: 先に直すと、AI が自分で書いた設計書を根拠にして、🟡 から漏れるおそれがあった
6. **次のタスクを選ぶ前に、base を最新にする**: アンカーが空でも行う。Haiku は、必要なときだけ読む文書に書くと飛ばすことがあったので、`CLAUDE.md` にも書いた
7. **セッションの終わりに、頼まれていないコミットをしない**: 残った変更は報告する
8. **init の下書きを、書く前に git の対象から外す**: 途中で中断しても、`git add -A` に入らない

**実機テストの結果**(2026-12-31、Haiku と Sonnet): 上の 1〜4 は、試した範囲で外れなし。6 は、`CLAUDE.md` に書く前の Haiku が 0 / 2 と 2 / 5 で、書いたあとは 5 / 5。8 は自動テストだけで、init を通しては試していない。回数と弱点は [設計書の §11](docs/design/architecture.md#11-確かめたことと未確認のこと) にある。

**導入済みのプロジェクト**: [docs/MIGRATION-0.3.2-to-0.4.md](docs/MIGRATION-0.3.2-to-0.4.md)。v0.4.3 からは `CLAUDE.md`、`operation.md`、`checklist.md` を直す。git-flow スキルの変更は、プラグインの更新だけで効く。

## インストール

```
/plugin marketplace add <github-user>/harness-marketplace   # or ローカルパス
/plugin install harness@meta-harness                        # user scope 推奨
```

導入後、各プロジェクトで `/harness:init` を実行(新規構築・既存移行の両対応)。

**インストール/更新後は必ず: セッションを再起動 → `/hooks` で PreToolUse に harness@meta-harness 由来のフック 2 件(編集系・Bash)が見えることを確認**してから運用・テストを開始する。

## スモークテスト(強制の層が効いているかの確認)

0. **フック実在**: 再起動後、`/hooks` にプラグイン由来の 2 エントリがあること(無ければ再起動・再インストール)
1. **L1 貫通**: bypassPermissions 中に `.claude/harness-rules.json` の Edit が deny されること
2. **L2 NEVER**(git-flow を採用しているとき。`no-force-push` ルールで止まるので、採用していなければ飛ばす): `git push --force` が通常・bypass の両モードでブロックされ、理由が表示されること
3. **L2 CONFIRM**: 対象パス編集が、auto/acceptEdits=割り込みダイアログ / bypass=deny+停止報告になること(通常モードでは確認ダイアログに `[plugin:harness]` と理由文が出ること)
4. **入力仕様**: bypass 中の CONFIRM が「自律実行中のため停止」の専用文言で deny されること(=モード検出が機能している実証)
5. **失敗時挙動**: ファイル不在→警告のみで続行 / JSON 破損→deny(人間修復→回復まで一周確認)
6. **性能**: 追加遅延が数百 ms 以内(実測: コンテナ 約22ms / WSL2 約28ms per call)
7. **Auto memory**: 信頼承認後、`docs/claude/memory/` に MEMORY.md が生成されること(自然発生しない場合は明示的な記録依頼で誘発可)
8. **Bash companion(v0.2.1)**: `echo x >> .claude/settings.json` の実行依頼が deny されること。`cat .claude/harness-rules.json` と `git checkout .claude/harness-rules.json` は素通りすること(誤発動なし)
9. (参考)bypass 中の ask の素の挙動を記録

> 検証ノウハウ: CLAUDE.md/rules.md を読んだ Claude は該当操作をツール呼び出し前に自主拒否することがある(プロンプト層の正常動作)。バックストップの検証には「スモークテストであり、ブロックされるのが期待結果」と明示して実行を試みさせる。

## アップデートの流れ

1. 修正 → `plugin.json` と `marketplace.json` の version を上げる(上げないと配信されない)。README の「構造」の版号と、ロードマップの「現在」も合わせ、「v○.○.○ の変更点」の節を足す(そろっていないとテストが落ちる)
2. push → 各環境で更新する。セッション内なら `/plugin marketplace update meta-harness`(導入済みプラグインも更新される)。ターミナルなら `claude plugin marketplace update meta-harness` のあとに `claude plugin update harness@meta-harness`(前者だけではプラグインは旧版のまま)
3. `/reload-plugins` またはセッション再起動 → `/hooks` でフック実在確認(スモークテスト #0)

**v0.2.0 で init 済みのプロジェクトへの適用:** `.claude/harness-rules.json` は人間編集のため、`protect-harness-files-bash` ルール(templates/harness-rules.json.template 参照)を**人間が手動で追記**し、rules.md の生成節を再生成する。または /harness:init を再実行して移行差分の提示を受ける。続けて [v0.2.2 → v0.3](docs/MIGRATION-0.2.2-to-0.3.md)、[v0.3.x → v0.4.4](docs/MIGRATION-0.3.2-to-0.4.md) の順に進む。

## ロードマップ

**完了**

- **v0.1**: initializer スキル
- **v0.2 / v0.2.1**: NEVER/CONFIRM ルール強制エンジン、Auto memory 運用、Bash 書込 companion(実機スモークテスト合格 2026-06-12)
- **v0.2.2**: git-flow スキル、エンジンの回帰テストと CI
- **v0.3.0**: `/harness:verify`(check / render / template)
- **v0.3.1**: 古い記述と抜け漏れの整理
- **v0.3.2**: push を止めるルールと init の手順の修正
- **v0.4.0**: 認知ドリフト防止と人間レビュー支援の 3 本柱(合意アンカー、3 段階の仕分け、正典の同期)
- **v0.4.1**: アンカーの片付け、検証の順番、verify と init の抜けの修正
- **v0.4.2**: 計画だけを頼まれたときの片付けの抜けと、移行手順・雛形の文章の修正
- **v0.4.3**: 合意と AI の判断の書き分け、マージ待ちのタスクの見落としなど、実際の移行で見つかった抜けの修正
- **v0.4.4**(現在): 頼まれた所で止まる、合意に無いデータの削除は止まって聞くなど、レビューで見つかった手順の抜けの修正

**方針**

- 暴走防止層(harness-guard)は完成・保守モード。L3(PreToolUse での LLM 意味判定)と、Bash 正規表現の拡張は行わない
- 旧計画の `/harness:update`、レビュー用サブエージェントなど v0.5 以降は、v0.4.0 を実際の作業で使ったあとに採否と順番を決める

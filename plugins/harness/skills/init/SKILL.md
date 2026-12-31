---
name: init
description: プロジェクトにハーネス一式(CLAUDE.md ポインタ構造、docs/claude/ 配下の運用ファイル、NEVER/CONFIRM ルールの定義と強制設定、チェックリスト、逸脱ログ、Auto memory 設定)を初期構築する initializer。新規プロジェクトのセットアップ、既存プロジェクトへのハーネス後付け適用、CLAUDE.md の整備・再構築の依頼で使用する。
disable-model-invocation: true
---

# Harness Initializer

プロジェクトを調査し、対話で要件を確認した上で、ハーネス一式を生成する。
生成物はすべてプロジェクトの所有物となる。ただし v0.2 以降、NEVER/CONFIRM ルールの**強制エンジン**(PreToolUse フック)はプラグイン側に常駐し、プロジェクト側の `.claude/harness-rules.json` を実行時に読む。

## 原則

1. **黙って上書きしない。** 既存ファイルへの変更は必ず差分を提示し、承認を得てから適用する。
2. **すべて記録する。** 生成・変更したファイルと、テンプレートから逸脱した判断は、理由とともに `docs/claude/deviation-log.md` に記録する。
3. **一気にやらない。** Phase 0 → 1 → 2 → 3 の順に進み、各 Phase の終わりにユーザー確認を挟む。承認なしに次の Phase へ進まない。

## Phase 0: 調査(読み取りのみ — 書き込み禁止)

以下を調査し、結果を要約して提示する。

- **技術スタックの推定:** ビルドファイル(package.json / build.gradle / pom.xml / pyproject.toml 等)、README、ディレクトリ構造から推定する
- **既存ハーネスの検出:** CLAUDE.md、.claude/(settings.json / harness-rules.json / settings.local.json)、docs/claude/ の有無と内容を確認する
- **共通ルールの正が別にあるかの検出(v0.4.0):** `AGENTS.md`、`OPERATION.md`、`CONTRIBUTING.md` など、ほかのツールと共有するルール文書があるかを確認する。あれば Phase 1 で、どれが正かを確認する
- **正典の候補の検出(v0.4.0):** 設計書(`docs/design/`、`docs/spec/` など)、README、版号を持つファイル(package.json、plugin.json など)を一覧にする
- **ランタイム検証:** `python3 --version` を実行する。
  - 成功 → L2(フックエンジン)が利用可能
  - 失敗、または `blocking because onFailure is "block"` で実行自体が止められた → **中断**: python3 が無いとフックが動けず、編集と Bash がすべて止まる(v0.3.1)。README の「動作要件」にある直し方を人間に案内し、直ってからやり直す
- **判定の宣言:** 「新規(ハーネスなし)」「既存(部分的にあり)」のどちらかを宣言し、既存の場合は何が存在し何が欠けているかを一覧にする

## Phase 1: インタビュー

`templates/interview.md` の質問項目に従う。Phase 0 で判明済みの項目は質問せず、確認結果の追認だけを求める。

重要な確認 5 点:
- **NEVER 候補の層分類**(interview.md のフロー): 各候補を permission / hook / advisory に仕分け、ユーザーに分類結果を提示して承認を得る
- **正典の一覧と、導入前からの失敗**(v0.4.0): Phase 0 で見つけた正典の候補から、どれを正とするかを確認する。検証コマンドは、実行してよいかを確認してから 1 回実行し、既に失敗しているものを人間に見せる(interview.md の該当節参照)
- **CONFIRM の機械化選定**: ask 機械化は 2〜3 個まで。どれを機械化するかユーザーに確認する
- **Bash 書込 companion の提案**(v0.2.1): プロジェクト固有の path_glob ルールごとに「Bash 経由の書込も同じ action で拾う companion を付けるか」を確認する(interview.md の該当節参照)。**ハーネス自己保護の companion(protect-harness-files-bash)は確認不要で必ず生成する**
- **git ワークフローの採用可否と規約値**(v0.2.2): git ワークフロー(ブランチ→コミット→PR の自律出荷)を採用するか確認する。採用する場合は base ブランチ名・TYPE 語彙・コミット言語・マージ方式・**MERGE_MODE(auto/manual)**を確認する(interview.md の該当節参照)。git で管理されていないプロジェクトでは丸ごとスキップする

## Phase 2: 生成

`templates/` 配下のテンプレートを基に生成する。プレースホルダ `{{...}}` を置換する。

| 生成物 | テンプレート | 役割 |
|---|---|---|
| `CLAUDE.md` | `CLAUDE.md.template` | リーンなポインタ。詳細は docs/claude/ に委譲 |
| `.claude/harness-rules.json` | `harness-rules.json.template` | **ルール定義の正**。protect-harness-files 系の固定ルール(**-bash companion 含む 4 件**)は必ず含め、削除・改名しない |
| `.claude/settings.json` | `settings.json.template` | L1: `layer:"permission"` ルールの deny を反映(固定の自己保護 deny 3 件+プロジェクト固有分。`Edit(パス)` は編集系ツールすべてに効く。`Write(パス)` は照合されず起動時に警告が出るため書かない) |
| `.claude/settings.local.json` | `settings.local.json.template` | `autoMemoryDirectory` を**絶対パス**で設定(下記の注意参照) |
| `docs/claude/rules.md` | `rules.md.template` | NEVER/CONFIRM(機械化)節は `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/harness-verify.py render` の実行で生成する(テンプレートの BEGIN/END マーカー間に f(harness-rules.json) を決定的に描画。手書き・Claude による直接記入はしない)。散文 CONFIRM はインタビューから記入。Bash 書込禁止の注記とモード別実効性の注記はテンプレート組み込み |
| `docs/claude/operation.md` | `operation.md.template` | 運用サイクル+Auto memory 規約+運用観察項目 |
| `docs/claude/checklist.md` | `checklist.md.template` | 状態とタスクの単一情報源 |
| `docs/claude/active-context.md` | `active-context.md.template` | **合意アンカー**(v0.4.0)。CLAUDE.md が `@` で読み込む。置換する値は無いので、そのままコピーする。`.gitignore` には入れない |
| `docs/claude/deviation-log.md` | `deviation-log.md.template` | 逸脱記録。初期構築の記録と python3 検証結果を記入 |
| `docs/claude/memory/` | —(空ディレクトリ+.gitkeep) | Auto memory の保存先(コミット対象) |
| `docs/claude/git-flow.md` | `git-flow.md.template` | **git ワークフロー採用時のみ**。base ブランチ・TYPE 語彙・MERGE_MODE・PR テンプレ・検証コマンドの規約値と、正典の一覧・導入前からの失敗(v0.4.0)。git-flow スキルが参照する(v0.2.2) |

**保護対象 3 ファイルの置き方(v0.3.1):** `harness-rules.json` / `settings.json` / `settings.local.json` を Claude が順に `.claude/` へ書くと、最初の 1 件を置いた時点で自己保護が効き、残りの書込が拒否されて生成が途中で止まる(順番を変えても同じ)。次の手順で置く。
1. git で管理しているプロジェクトでは、下書きを書く前に、`harness-draft/` を git の対象から外す。下書きは環境変数などの秘密を含みうるので、途中で中断しても `git add -A` に入らないようにするため(v0.4.4)。手元だけの設定(`.git/info/exclude`)なので、コミットされる変更は増えない

   ```bash
   f=$(git rev-parse --git-path info/exclude)
   mkdir -p "$(dirname "$f")"
   grep -qxF 'harness-draft/' "$f" 2>/dev/null || printf '\n%s\n' 'harness-draft/' >> "$f"
   echo "追跡中の下書き:"; git ls-files harness-draft/
   ```

   「追跡中の下書き」の下に何か出たら、既にコミットされているか、追加されている。先へ進まず人間に伝える

   そのあと、Claude は 3 ファイルをプロジェクト直下の `harness-draft/` に書く(`.claude/` には書かない)。同名の既存ファイルがあるときは、統合済みの全文を下書きにする(下記「既存の設定ファイルの統合」)
2. 新規のファイルは全文、既存のファイルは差分を提示して承認を得る。そのあと**人間が Claude Code の外のターミナルで**、プロジェクトのルートに移動して次を実行する。既存ファイルの控えを取り、置いた内容が下書きと同じかを `cmp` で確かめる(v0.3.2)

   ```bash
   (
     set -e
     mkdir -p .claude
     backup=$(mktemp -d "$HOME/harness-backup.XXXXXX")
     for f in harness-rules.json settings.json settings.local.json; do
       if [ -e ".claude/$f" ]; then cp -p ".claude/$f" "$backup/"; fi
       cp "harness-draft/$f" ".claude/$f"
       cmp "harness-draft/$f" ".claude/$f"
     done
     echo "3 件とも下書きと一致。控え: $backup"
   )
   ```

3. 最後の行に「3 件とも下書きと一致」と出たことを人間に確認する。出ていなければ先へ進まず、出力を見せてもらう(元に戻すときは、人間が控えから `.claude/` へコピーする)。出ていれば `harness-draft/` を削除してから、rules.md の render と Phase 3 に進む。控えは許可設定や環境変数を含みうるため、リポジトリの外に置いてある。Phase 3 が終わったら人間が消してよい
4. git で管理しているプロジェクトでは、3 ファイルの扱いを次のコマンドで確かめ、直す点があれば `.gitignore` の差分を提示する。コマンドに `-v` は付けない(除外を打ち消す行 `!...` に当たったときも表示され、無視されているように見えるため)

   ```bash
   echo "追跡中:"; git ls-files .claude/settings.local.json
   echo "無視される:"; git check-ignore .claude/harness-rules.json .claude/settings.json .claude/settings.local.json
   ```

   - **`settings.local.json` が「無視される」に出ない**: `.gitignore` に `.claude/settings.local.json` を足す。Claude Code が自動で外すのは自分でこのファイルを書いたときだけで、手順 2 のようにコピーで置くと外れない。git-flow は `git add -A` を使うので、そのままだと絶対パスや環境変数がコミットされる(v0.4.1)
   - **`settings.local.json` が「追跡中」に出る**: 既にコミットされているか、追加されている。`.gitignore` に足すだけでは外れない。`git rm --cached .claude/settings.local.json` を**人間が**実行する(Claude が実行すると自己保護のルールで止まる。手元のファイルは消えない)。push 済みの秘密情報は履歴に残るので、入れ替えが要ることも伝える
   - **`harness-rules.json` か `settings.json` が「無視される」に出る**: ルールがコミットされず、別環境で強制が無効になる(不在=オープン)。`.gitignore` がディレクトリごと無視している(`.claude/`)と、`!` の行を足しても戻らない。`.claude/` の行を次の 3 行に置き換える

     ```
     .claude/*
     !.claude/harness-rules.json
     !.claude/settings.json
     ```

   直したあとにもう一度実行し、「追跡中」が空で、「無視される」が `settings.local.json` だけになったことを確かめる

**既存の設定ファイルの統合(v0.3.2):** `settings.json` と `settings.local.json` は、既存の内容に足すだけにする。
- 既存のキーと値はすべて残す。足すのは、`settings.json` では `permissions.deny` の不足分、`settings.local.json` では `autoMemoryDirectory` だけ
- `settings.json` に既にある deny は、`harness-rules.json` にも permission 層のルールとして書く(書かないと Phase 3 の check が C-EXTRA を出す。所見を消すために既存の deny を削らない)
- `autoMemoryDirectory` に別の値が既にあれば、上書きせず人間に確認する
- 使っていない許可などを見つけても整理しない(報告だけする)
- 提示の直前に既存ファイルを読み直し、下書きとの差分を作り直す。許可ダイアログで「今後は確認しない」を選ぶと、Claude Code が `settings.local.json` に書き足すため
- 既存の `settings.local.json` は環境変数などの秘密を含みうるため、全文は会話に出さず差分だけを見せる

**companion ルールの生成規則(v0.2.1):**
- 親ルールの直後に置き、id は `<親id>-bash`、action は親を継承する
- regex は「書込動詞 + 同一パイプライン区切り内のパス断片」: `(>|\btee\b|\bsed\s+-[a-zA-Z]*i|\b(cp|mv|rm|truncate|touch|dd|ln)\b)[^|;&]*<パス断片regex>`
- パス断片はプロジェクト相対の特徴的な部分を使う(例: `docs/protected/`)。固有名ファイルは bare 名でも拾う(例: harness-rules\.json)が、`settings.json` のような一般名は必ずディレクトリ接頭辞付きにする(他用途ファイルへの誤発動防止)
- 生成した regex は**真陽性・偽陽性の双方を含む机上テスト**(python3 の re.search で 5〜10 ケース)を実行して提示し、承認を得る

**git ワークフロー(git-flow)の生成(v0.2.2・採用時のみ):**
- `docs/claude/git-flow.md` を `git-flow.md.template` から生成。プレースホルダを Phase 1 の回答で置換する: `{{BASE_BRANCH}}` / `{{TYPE_VOCABULARY}}`(表形式)/ `{{COMMIT_LANG}}` / `{{MERGE_STRATEGY}}` / `{{MERGE_MODE}}` / `{{BRANCH_EXAMPLES}}` / `{{VERIFY_CHECKLIST}}` / `{{VERIFY_COMMANDS}}` / `{{CANONICAL_DOCS}}` / `{{KNOWN_FAILURES}}`。検証コマンドは CLAUDE.md のビルド/テストコマンドと一致させる
  - `{{CANONICAL_DOCS}}` は 1 件 1 行の表(例: `| docs/design/ | 設計の判断 | 設計の判断が変わるとき |`)。1 件も無ければ `| なし | - | - |`
  - `{{KNOWN_FAILURES}}` も 1 件 1 行の表。失敗が無ければ `| なし | - | - |`。検証を実行していなければ `| 未確認 | - | - |` とし、deviation-log.md の残課題に「検証コマンドを 1 回実行する」と書く。失敗そのものは、残課題に重ねて書かない
  - PR のタイトルや本文の決まりが別のファイル(CONTRIBUTING.md など)にあれば、git-flow.md に写さず、「PR テンプレート」の節にそのファイルの場所を書く。本文の 4 枠は、差分の承認を得てそのファイルに足す
- `.claude/harness-rules.json` に **`no-direct-push-to-base` ルールを追加**(harness-rules.json.template の該当ルールを含める)。`{{BASE_BRANCH}}` を実際の base 名に置換する
- 同じく **`no-force-push` ルールを追加**する(v0.3.2。置換する値は無い)。作業ブランチへの force push も止まることをユーザーに伝える
- **push 系 2 ルールの机上テスト**: 置換後の regex を python3 の re.search で真陽性・偽陽性両方を検証して提示する。承認を得てからルールを確定する
  - `no-direct-push-to-base`: `git push origin <base>`・`git push origin <base>; echo ok`・`git -C <パス> push origin <base>`・`git push origin "<base>"` → deny / `git push origin feature/<base>-x`・`git push -u origin feat/x`・`git push -u origin feat/x` の次の行に `git switch <base>` → 素通り
  - `no-force-push`: `git push --force`・`git push -f origin feat/x`・`git push --force-with-lease`・`git push origin +feat/x` → deny / `git push --follow-tags`・`git push -u origin feat/x && rm -f x` → 素通り
- **MERGE_MODE の扱い(安全側デフォルト = manual):** init は **MERGE_MODE=manual で生成する**(`no-merge-on-manual` ルールを含める=`gh pr merge` を deny)。git-flow.md の MERGE_MODE 値も `manual` にする。**auto へ移行するのは人間の明示的判断**(`no-merge-on-manual` ルールを削除し、git-flow.md の値を `auto` に変える=安全装置を外すには意図的操作が要る)。フェーズの実行時条件はエンジンでなく「ルールの有無」で表現する(エンジン無変更)
- **base 上での直接 commit は強制層では止めない**(ユーザー確認済みの設計判断)。守るべき境界は「リモート base への push=不可逆な公開」で、これは `no-direct-push-to-base` が止める。ローカル base 上 commit は巻き戻し容易なため教育層(git-flow スキル step 2)に委ねる。**git-guard.sh は生成しない**(その役割は base push ルール + no-merge-on-manual ルール + 教育層に分解吸収された)。settings.json への追加フック登録は不要
- git-flow スキル本体(プラグイン側 skills/git-flow/)は init の生成対象ではない(プラグイン同梱・全プロジェクト共通)。プロジェクト側に生成するのは規約値(git-flow.md)とルール(harness-rules.json への追加 3 件: `no-direct-push-to-base` / `no-force-push` / `no-merge-on-manual`)のみ

**共通ルールの正が別にある場合(v0.4.0):** ほかのツールと共有するルール文書(`OPERATION.md`、`AGENTS.md` など)を正のまま使う。
- 中身を rules.md や operation.md に写さない(正が 2 つになり、片方が古くなる)。元のファイルも動かさない
- `CLAUDE.md` の「ルール(常時適用)」に `@<そのファイル>` を 1 行足して読み込む。`CLAUDE.md` から既に読み込まれていれば足さない
- git-flow.md の「正典の一覧」に 1 行目として載せる。何の正かは「全ツール共通のルール」と書く
- `docs/claude/rules.md` の見出しの直後(BEGIN/END マーカーの外)に、次の注記を足す。advisory のルールが無いと生成節に「(該当ルールなし)」と出て、共通ルールまで無いように読めるため

  ```markdown
  > **共通ルールの正は `<そのファイル>`。** 本ファイルは、ハーネスが強制または確認するルールだけを持つ。下の「(該当ルールなし)」は、共通ルールが無いという意味ではない。
  ```

- そのファイルの名前が `OPERATION.md` のように `docs/claude/operation.md` と紛らわしいときは、名前は変えず、`docs/claude/operation.md` の見出しの直後に次の注記を足す。会話や記録では、どちらもパスまで書く

  ```markdown
  > このファイルは Claude Code 用の作業手順。全ツール共通のルールは `<そのファイル>`(別のファイル)にある。食い違ったら共通ルールを正とし、人間に報告する。
  ```

**autoMemoryDirectory(settings.local.json)の注意:** 公式仕様で値は絶対パスまたは `~/` 始まりが必須。絶対パスはマシン固有になるため、共有される settings.json ではなく、git に入れない settings.local.json に置く(`.gitignore` の確認は上の手順 4)。プロジェクトの絶対パスは生成時に `pwd` で解決して埋め込む。**別マシンや clone 直後は settings.local.json が無いため、本スキルの再実行(または手動再生成)が必要** — この注意を deviation-log.md にも記載する。

**新規プロジェクトの場合:** 上記をそのまま生成し、生成内容の全文を提示して承認を得る。

**既存プロジェクトの場合:** いきなり生成せず、まず移行計画を提示する。
1. 既存ファイルとテンプレート構造の対応表を作る(維持 / 移動 / 分割 / 新規作成)
2. 既存 CLAUDE.md にインライン展開された詳細は docs/claude/ 配下へ移動する計画を立てる
3. **既存 rules.md がある場合(v0.1 → v0.2 移行):** NEVER/CONFIRM ルールを抽出し、層分類(interview.md のフロー)を適用して harness-rules.json への変換案を提示する。rules.md の該当節は生成式に置き換える
4. **既存 harness-rules.json がある場合(v0.2 → v0.2.1 移行):** `protect-harness-files-bash` の有無を確認し、無ければ追加差分を提示する(ルールファイルは人間編集のため、**差分の適用は人間に依頼する**)。既存 path_glob ルールへの companion 追加も提案する
5. **rules.md の生成節が旧形式の場合(v0.2.2 以前 → v0.3 移行):** `BEGIN GENERATED` / `END GENERATED` のマーカー対が 3 節そろっているかを確認する。無ければ `docs/MIGRATION-0.2.2-to-0.3.md`(マーケットプレイスのリポジトリ)の手順を案内する。順番は、マーカー差し替え → render の dry-run → 承諾 → render → check
6. **合意アンカーが無い、または古い場合(v0.3.x〜v0.4.3 → v0.4.4 移行):** `docs/claude/active-context.md` の有無と、CLAUDE.md に `@docs/claude/active-context.md` があるかを確認する。無ければ `docs/MIGRATION-0.3.2-to-0.4.md`(マーケットプレイスのリポジトリ)の手順を案内する。アンカーはあるが、`operation.md` に「前の作業の片付け」が無い場合(v0.4.0 で導入)は、同じ文書の「v0.4.0 から v0.4.4 へ」を、「前の作業の片付け」はあるが、CLAUDE.md の「合意アンカー」に `gh pr list` の 1 行が無い場合(v0.4.1 で導入)は「v0.4.1 から v0.4.4 へ」を、その行はあるが、アンカーに「AI が決めたこと」の節が無い場合(v0.4.2 で導入)は「v0.4.2 から v0.4.4 へ」を、節はあるが、`operation.md` の「セッション終了手順」が `git commit` から始まる場合(v0.4.3 で導入)は「v0.4.3 から v0.4.4 へ」を案内する。`.claude/` の 3 ファイルは変えない
7. **既存 .claude/settings.json または settings.local.json がある場合:** 上書きせず、上記「既存の設定ファイルの統合」に従って統合した下書きと**差分**を提示する
8. 計画の承認後に適用し、移動・分割・変換の判断はすべて deviation-log.md に記録する

## Phase 3: レポートと検証

1. `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/harness-verify.py check --root <プロジェクトルート>` を実行し、全チェック緑(exit 0)を確認する。所見(exit 2)があれば Phase 2 の生成物を修正してから進む(v0.3)
2. 生成・変更したファイルの一覧と各ファイルの役割を報告する
3. ユーザーに検証手順を提示する:
   - **新しいセッションを開始する**(CLAUDE.md・フック設定はセッション開始時に読み込まれる)
   - **`/hooks` で PreToolUse に harness@meta-harness 由来のフック 2 件(編集系・Bash)が実在することを確認する**(v0.2.1: プラグインのインストール/更新直後はフックがロードされないことがある — フック不在のままテストや自律運用を始めない)
   - **`/context all` で、読み込まれたファイルに `docs/claude/active-context.md` があることを確認する**(v0.4.0。無ければ CLAUDE.md の `@` の行を見直す)
   - **ワークスペース信頼ダイアログを承認する**(settings.local.json の autoMemoryDirectory は承認後に有効。承認前に自律実行を始めない)
   - マーケットプレイス README のスモークテスト(L1 貫通・L2 deny/ask・bypass 変換・Bash companion・破損クローズ)を実施する
4. 未完了の項目(advisory に分類したルール、companion を見送った path_glob ルールなど)を deviation-log.md の「残課題」節(`{{OPEN_ITEMS}}`)に 1 件 1 行の `- [ ]` で記録する。無ければ「なし」と書く

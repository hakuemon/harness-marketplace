# テスト資産(guard / verify / 版号)

| ファイル | 対象 | 件数 | 目的 |
|---|---|---|---|
| `test_harness_guard.py` | `scripts/harness-guard.py` | 109 | ルール強制の判定と失敗時挙動(設計レビュー指摘1) |
| `test_harness_verify.py` | `scripts/harness-verify.py`・出荷テンプレート・init の配置コマンド | 136 | 整合検証・描画・lint(設計レビュー指摘2) |
| `test_release_version.py` | `plugin.json`・`marketplace.json`・`CHANGELOG.md`・`docs/DEVELOPMENT.md` | 1 | 配布する版号の一致(v0.4.0) |

件数は parametrize の展開後。増減したらこの表も更新する。

## 実行

```bash
cd plugins/harness
python3 -m pytest tests/ -v
python3 scripts/harness-verify.py template \
  skills/init/templates/harness-rules.json.template --expect-rules 11
```

2 行目はテンプレートの lint。どちらも CI(`.github/workflows/harness-tests.yml`)で実行される。

依存は pytest のみ(スクリプト本体は標準ライブラリのみ・pip 依存ゼロを維持)。

## 検証方針

**guard:** エンジンは `sys.exit` を多用しフックとして起動されるため、import せず
**サブプロセスとして実呼び出し**する。`CLAUDE_PROJECT_DIR` と stdin を制御して
PreToolUse フックの実呼び出しを再現し、**終了経路の不変条件(exit 1 を一切踏まない /
判定は stdout JSON)** まで含めて検証する。

**verify:** 判定関数は import して直接呼び、CLI と終了コード(0 / 2 / 3)は
サブプロセスで検証する。exit 1 を使っていないことは、ソース走査と実行の両方で確かめる。

## カバレッジ: guard

| 区分 | 検証内容 | 対応する設計判断 |
|---|---|---|
| 終了経路の不変条件 | deny も素通りも exit 0(判定は stdout) | rev.2 実装規約1 / checklist §7「exit 1 経路ゼロ」 |
| L2 NEVER | force push の deny・語順非依存・id が理由に乗る | スモークテスト #2 / rev.2.2 修正1(語順穴) |
| L2 CONFIRM モード対応 | 通常= ask / bypass = deny+停止 / キー名の揺れ | rev.2 CONFIRM のモード対応 |
| deny 優先(規約3) | JSON 上 ask が先でも deny が勝つ | rev.2.1「deny は ask に優先」 |
| path 両形照合 | 相対パス入力でも絶対 glob にマッチ | rev.2.1「path は絶対・相対両形」 |
| companion 真陽性 | `>>`・`sed -i`・`tee`・`cp/mv/rm` 等で保護パス書込を deny | v0.2.1 / rev.2.2 修正2 |
| companion 偽陽性 | `cat`・`grep`・`git checkout`・保護→他所書出は素通り | v0.2.1 companion regex の設計 |
| companion 既知偽陽性 | `grep '>' 保護ファイル` の deny を**現状固定** | レビュー指摘7(安全側の既知挙動) |
| 失敗時挙動 A/B/C | 不在=オープン / 破損・スキーマ不適合=クローズ / stdin 破損の両分岐 | rev.2 失敗時マトリクス |
| 不備のある match | 空・欠落・誤記・ツール丸ごとを設定破損として停止 | レビュー指摘6(v0.3.1) |
| hooks.json | 2 件とも `onFailure: "block"` を持つ | v0.3.1 |
| 出荷テンプレートの CONFIRM | 編集系 4 ツールすべてで ask | v0.3.1 |
| 出荷テンプレートの push 系ルール | `no-direct-push-to-base` / `no-force-push` の真陽性・偽陽性と、既知の見逃し・誤発動の現状固定 | v0.3.2 |
| cwd フォールバック | env 不在時に event.cwd から解決 | rev.2.1 動作フロー4 |

## カバレッジ: verify

| 区分 | 検証内容 |
|---|---|
| 描画 | 決定性・配列順の保存・空節・書込範囲がマーカー内だけであること |
| 壊れたルールの報告 | 必須項目の欠落と型の不正を、exit 3 でなく A-FIELD で報告すること。ほかの A の所見は B〜E を隠さないこと(v0.4.1) |
| check A〜E | JSON 構造 / rules.md ドリフト / settings 整合 / MERGE_MODE / 運用ゲートの各所見コード |
| template lint | id 重複・件数・実 regex の検査、プレースホルダの除外 |
| CLI | サブコマンドと終了コードの規約 |
| テンプレートとの同期 | マーカー文字列、L1 の deny(harness-rules と settings の一致) |
| guard との一致 | match の受理条件が verify と guard で同じであること(v0.3.1) |
| git-flow との同期 | git-flow スキルと init が挙げる git 系ルールが、テンプレートに在ること(v0.3.2) |
| git-flow の step 番号 | 順番(見直し → 検証 → コミット → push)と、ルールの理由文が指す番号が見出しと合うこと(v0.4.1)。頼まれた所で止まる表、止まって聞くもの、完了の印、終了手順の文があること(v0.4.4) |
| init の git の確認 | SKILL.md のコマンドを一時リポジトリで実行し、3 つの状態を見分けられること。フックに止められないこと(v0.4.1) |
| 合意アンカーの文面 | CLAUDE.md の雛形に片付けと、次のタスクの選び方の項目があり、指す見出しが operation.md に在ること。要約後の動きを確かめた 3 文が変わっていないこと。operation.md の手順が、git-flow を使わないプロジェクトに無いファイルを指さないこと(v0.4.2)。「合意した判断」と「AI が決めたこと」の節が分かれ、operation.md・git-flow の手順・PR の 🟡 が同じ分け方を指すこと(v0.4.3) |
| init の下書きの除外 | SKILL.md のコマンドを一時リポジトリで実行し、`git add -A` に下書きが入らないこと、追跡中なら知らせること(v0.4.4) |
| init の配置コマンド | SKILL.md のコードブロックをそのまま実行し、控え・一致確認・途中停止を検証(v0.3.2) |

## 既知の偽陽性テストの扱い

`TestCompanionKnownFalsePositive` は「直すべきバグ」ではなく**現状の振る舞いの記録**。
`grep '>' 保護ファイル` のような読み出しが安全側に倒れて deny される挙動を固定している。
将来 regex を改良してこの偽陽性を消した場合、このテストが落ちることで変更に気づける。
その時はテストを更新し、deviation-log に記録すること。

## テストの有効性(セルフチェック)

作成時にミューテーション検証を実施済み。エンジンの deny 優先ロジックを壊すと
`TestDenyWinsOverAsk` が、フェイルクローズを壊すと `TestFailureModes` が
それぞれ赤くなることを確認した(テストが回帰を捕まえる「歯」を持つ証拠)。

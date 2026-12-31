# 開発者向けの説明

harness を直す人、動きを確かめる人のための文書。導入と使い方は [README](../README.md)、いまの設計は [design/architecture.md](design/architecture.md)、版ごとの変更点は [CHANGELOG](../CHANGELOG.md) にある。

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

- 強制の層(L1、L2、advisory)と、許可モードごとの動き: [設計書 §3](design/architecture.md#3-強制の層と教育の層)
- 動けないときの扱い: [設計書 §4](design/architecture.md#4-フックがルールを評価する流れ)
- 何を防ぎ、何を防がないか: [設計書 §1](design/architecture.md#1-目的と守備範囲)、[§10](design/architecture.md#10-既知の制約)
- `docs/design/` のほかの文書は経緯の記録([一覧](design/architecture.md#12-経緯の文書))。`harness-verify-spec.md` だけは、今も有効な verify の仕様

## 実行形態の前提

一次対象は**対話セッション + bypassPermissions**(人間が起動・指示し、Claude がターン内を自律走行、ガードレールが実行中を守る。サブスクリプション枠内で完結)。`claude -p` / Agent SDK は Stage 4(完全自律)の任意オプション。プランのログインで使う分は、対話と同じサブスクリプションの枠から引かれる(2026-06-15 に予定されていた別枠のクレジットへの変更は、2026-12-29 の時点で保留中。[公式ヘルプ](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan))。API キーで使う分は別の課金になる。

## テスト

```bash
cd plugins/harness
python3 -m pytest tests/ -v
python3 scripts/harness-verify.py template \
  skills/init/templates/harness-rules.json.template --expect-rules 11
```

内訳と方針は [tests/README.md](../plugins/harness/tests/README.md)。どちらも CI で動く。

## スモークテスト(強制の層が効いているかの確認)

導入のあとに 1 回だけ試すなら、0、1、8 をすすめる。2 は、ルールが効いていないと本当に force push するので、使い捨てのリポジトリで行う。「スモークテストであり、止まるのが正しい結果」と添えて頼む。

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

## 版の出し方

1. 修正したら、`plugin.json` と `marketplace.json` の version を上げる(上げないと配信されない)
2. 次の 3 か所も合わせる。そろっていないとテストが落ちる
   - この文書の「構造」の版号
   - [CHANGELOG](../CHANGELOG.md) のロードマップの「(現在)」
   - [CHANGELOG](../CHANGELOG.md) の「v○.○.○ の変更点」の節。いちばん上に足す
3. 使い方、動作要件、制約が変わるなら [README](../README.md) を、設計の判断が変わるなら [設計書](design/architecture.md) を、同じ PR で直す。README には版ごとの変更点を書かない
4. マージしたら、各環境で更新する(README の「[アップデート](../README.md#アップデート)」)。ターミナルでは `claude plugin marketplace update` だけだと、プラグインは旧版のまま。セッション内の `/plugin marketplace update meta-harness` なら、導入済みのプラグインも更新される
5. `/reload-plugins` かセッションの再起動のあと、`/hooks` でフックの実在を確かめる(スモークテストの 0)

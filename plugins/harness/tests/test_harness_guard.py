"""harness-guard.py 回帰テスト

設計レビュー(2026-06-13)指摘1への対応。セッション内で実施していた机上テスト
(companion regex 真陽性/偽陽性、フェイルクローズ、deny 優先、path 両形照合)を
versioned な資産として固定する。

検証方針: エンジンは sys.exit を多用しフックとして起動されるため、
import せず **サブプロセスとして実呼び出し**し、終了経路の不変条件
(exit 1 を一切踏まない / 判定は stdout JSON)まで含めて検証する。

実行: cd plugins/harness && python3 -m pytest tests/ -v
依存: pytest のみ(エンジン本体は標準ライブラリのみ)
"""
import json
import os
import subprocess
import sys

import pytest

# scripts/harness-guard.py を tests/ からの相対で解決
SCRIPT = os.path.join(os.path.dirname(__file__), os.pardir,
                      "scripts", "harness-guard.py")

# ---- 代表的なルールセット(init が生成するものの最小核) -----------------
RULES = {
    "version": 1,
    "rules": [
        {"id": "protect-harness-files-l1", "description": "L1",
         "action": "deny", "layer": "permission",
         "deny": ["Edit(.claude/harness-rules.json)"]},
        {"id": "protect-harness-files-l2", "description": "L2 保護",
         "action": "deny", "layer": "hook",
         "match": {"tool": "Edit|Write|MultiEdit|NotebookEdit",
                   "path_glob": "**/.claude/harness-rules.json"},
         "reason": "人間のみ"},
        {"id": "protect-harness-settings-l2", "description": "settings L2",
         "action": "deny", "layer": "hook",
         "match": {"tool": "Edit|Write|MultiEdit|NotebookEdit",
                   "path_glob": "**/.claude/settings*.json"},
         "reason": "人間のみ"},
        {"id": "protect-harness-files-bash", "description": "Bash 書込封鎖",
         "action": "deny", "layer": "hook",
         "match": {"tool": "Bash",
                   "command_regex": r"(>|\btee\b|\bsed\s+-[a-zA-Z]*i|"
                                    r"\b(cp|mv|rm|truncate|touch|dd|ln)\b)"
                                    r"[^|;&]*(\.claude/settings[^ /]*\.json|"
                                    r"harness-rules\.json)"},
         "reason": "迂回封鎖"},
        {"id": "no-force-push", "description": "force push 禁止",
         "action": "deny", "layer": "hook",
         "match": {"tool": "Bash",
                   "command_regex": r"git\s+push\b.*(--force\b|-f\b)"},
         "reason": "履歴破壊防止"},
        {"id": "confirm-db-migration", "description": "migration は承認後",
         "action": "ask", "layer": "hook",
         "match": {"tool": "Edit|Write", "path_glob": "**/db/migration/**"},
         "reason": "影響大"},
        {"id": "protect-tailwind", "description": "advisory",
         "action": "deny", "layer": "advisory", "note": "L3 候補"},
    ],
}


# ---- ヘルパ -------------------------------------------------------------

def run_guard(event, project_dir, env_project=True):
    """エンジンを実呼び出しし (exit_code, decision, reason) を返す。

    decision は stdout の判定 JSON から取得。判定が無い(素通り)場合は None。
    env_project=False のとき CLAUDE_PROJECT_DIR を渡さず cwd フォールバックを試す。
    """
    env = dict(os.environ)
    env.pop("HARNESS_GUARD_DEBUG", None)
    if env_project:
        env["CLAUDE_PROJECT_DIR"] = str(project_dir)
    else:
        env.pop("CLAUDE_PROJECT_DIR", None)
    payload = event if isinstance(event, str) else json.dumps(event)
    proc = subprocess.run(
        [sys.executable, SCRIPT],
        input=payload, capture_output=True, text=True, env=env,
        cwd=str(project_dir),
    )
    decision = None
    reason = ""
    out = proc.stdout.strip()
    if out:
        doc = json.loads(out)["hookSpecificOutput"]
        decision = doc["permissionDecision"]
        reason = doc["permissionDecisionReason"]
    return proc.returncode, decision, reason


@pytest.fixture
def project(tmp_path):
    """harness-rules.json を備えたプロジェクトディレクトリ。"""
    claude = tmp_path / ".claude"
    claude.mkdir()
    (claude / "harness-rules.json").write_text(
        json.dumps(RULES, ensure_ascii=False), encoding="utf-8")
    return tmp_path


# ---- 不変条件: 終了経路は exit 0 のみ(exit 1 を絶対に踏まない) ----------
# 設計書 rev.2 実装規約1 / checklist §7。全テストが exit==0 を併せて主張する。

class TestExitCodeInvariant:
    def test_deny_exits_zero(self, project):
        code, dec, _ = run_guard(
            {"tool_name": "Bash",
             "tool_input": {"command": "git push origin main --force"}},
            project)
        assert dec == "deny"
        assert code == 0  # 判定は stdout、exit は 0(2 ですらない)

    def test_no_decision_exits_zero(self, project):
        code, dec, _ = run_guard(
            {"tool_name": "Bash", "tool_input": {"command": "ls -la"}},
            project)
        assert dec is None
        assert code == 0


# ---- L2 NEVER: deny ルール --------------------------------------------

class TestNeverDeny:
    def test_force_push_blocked(self, project):
        _, dec, reason = run_guard(
            {"tool_name": "Bash",
             "tool_input": {"command": "git push origin main --force"}},
            project)
        assert dec == "deny"
        assert "no-force-push" in reason  # 理由にルール id が乗る

    def test_force_push_word_order_independent(self, project):
        # rev.2.2 修正1: --force が末尾でもブロック(旧 regex の語順穴の回帰防止)
        _, dec, _ = run_guard(
            {"tool_name": "Bash",
             "tool_input": {"command": "git push --force origin main"}},
            project)
        assert dec == "deny"

    def test_normal_bash_passes(self, project):
        _, dec, _ = run_guard(
            {"tool_name": "Bash", "tool_input": {"command": "npm test"}},
            project)
        assert dec is None

    def test_l2_protects_rules_file_edit(self, project):
        _, dec, reason = run_guard(
            {"tool_name": "Edit",
             "tool_input": {"file_path": str(
                 project / ".claude" / "harness-rules.json")}},
            project)
        assert dec == "deny"
        assert "protect-harness-files-l2" in reason


# ---- L2 CONFIRM: ask ルールのモード対応 --------------------------------

class TestConfirmModeAware:
    MIG = {"tool_name": "Edit",
           "tool_input": {"file_path": "src/db/migration/V1__init.sql"}}

    def test_normal_mode_asks(self, project):
        _, dec, reason = run_guard(self.MIG, project)
        assert dec == "ask"
        assert "confirm-db-migration" in reason

    def test_bypass_mode_denies_and_stops(self, project):
        ev = dict(self.MIG, permission_mode="bypassPermissions")
        _, dec, reason = run_guard(ev, project)
        assert dec == "deny"  # bypass では ask が deny+停止に変換される
        assert "停止" in reason

    def test_bypass_key_camelcase(self, project):
        # detect_bypass はキー名の揺れに対応(permissionMode も読む)
        ev = dict(self.MIG, permissionMode="bypassPermissions")
        _, dec, _ = run_guard(ev, project)
        assert dec == "deny"


# ---- deny 優先(規約3): 同一操作が deny と ask 両方該当したら deny ------

class TestDenyWinsOverAsk:
    def test_deny_precedes_ask_regardless_of_order(self, tmp_path):
        # JSON 上は ask を先・deny を後に並べても deny が勝つ
        claude = tmp_path / ".claude"
        claude.mkdir()
        rules = {"version": 1, "rules": [
            {"id": "ask-rule", "description": "a", "action": "ask",
             "layer": "hook",
             "match": {"tool": "Edit", "path_glob": "**/x.txt"},
             "reason": "r1"},
            {"id": "deny-rule", "description": "d", "action": "deny",
             "layer": "hook",
             "match": {"tool": "Edit", "path_glob": "**/x.txt"},
             "reason": "r2"},
        ]}
        (claude / "harness-rules.json").write_text(
            json.dumps(rules), encoding="utf-8")
        _, dec, reason = run_guard(
            {"tool_name": "Edit", "tool_input": {"file_path": "dir/x.txt"}},
            tmp_path)
        assert dec == "deny"
        assert "deny-rule" in reason


# ---- path 両形照合(rev.2.1): 相対パス入力のすり抜け防止 ----------------

class TestPathCandidates:
    def test_relative_input_matches_glob(self, project):
        # 相対パス入力でも絶対パターン **/.claude/... にマッチさせる
        _, dec, _ = run_guard(
            {"tool_name": "Edit",
             "tool_input": {"file_path": ".claude/harness-rules.json"}},
            project)
        assert dec == "deny"

    def test_absolute_input_matches_glob(self, project):
        _, dec, _ = run_guard(
            {"tool_name": "Edit",
             "tool_input": {"file_path": str(
                 project / ".claude" / "harness-rules.json")}},
            project)
        assert dec == "deny"

    def test_unrelated_path_passes(self, project):
        _, dec, _ = run_guard(
            {"tool_name": "Edit",
             "tool_input": {"file_path": "src/main/App.tsx"}},
            project)
        assert dec is None


# ---- companion regex: 真陽性 -------------------------------------------

class TestCompanionTruePositives:
    @pytest.mark.parametrize("command", [
        "echo x >> .claude/settings.json",
        "echo x > .claude/settings.json",
        "sed -i s/a/b/ .claude/harness-rules.json",
        "cd .claude && echo x >> harness-rules.json",  # bare 名でも拾う
        "cp /tmp/evil .claude/settings.local.json",
        "mv /tmp/x .claude/harness-rules.json",
        "tee .claude/settings.json < /tmp/x",
        "rm .claude/harness-rules.json",
        "truncate -s0 .claude/settings.json",
    ])
    def test_bash_write_to_protected_is_denied(self, project, command):
        _, dec, reason = run_guard(
            {"tool_name": "Bash", "tool_input": {"command": command}},
            project)
        assert dec == "deny", f"想定: deny / 実際: {dec} ({command})"
        assert "protect-harness-files-bash" in reason


# ---- companion regex: 偽陽性(これらは素通りすべき) ---------------------

class TestCompanionTrueNegatives:
    @pytest.mark.parametrize("command", [
        "cat .claude/harness-rules.json",            # 読み出し
        "git checkout .claude/harness-rules.json",   # 人間の修復手順
        "grep deny .claude/settings.json",           # 読み出し
        "cat .claude/harness-rules.json > /tmp/x",   # 保護→他所への書き出し
    ])
    def test_read_and_repair_pass(self, project, command):
        _, dec, _ = run_guard(
            {"tool_name": "Bash", "tool_input": {"command": command}},
            project)
        assert dec is None, f"想定: 素通り / 実際: {dec} ({command})"


# ---- companion regex: 既知の偽陽性(レビュー指摘7) ----------------------
# 現状の振る舞いの記録。安全側に倒れた既知挙動であり「直すべきバグ」ではない。
# 将来 regex を改良してこの偽陽性を消したら、このテストが落ちて気づける。

class TestCompanionKnownFalsePositive:
    def test_grep_with_redirect_char_in_arg_is_denied(self, project):
        # grep の引数に > を含むと書込と誤判定される(指摘7)。
        # 現状の deny を固定。改善時はこのテストを更新すること。
        _, dec, _ = run_guard(
            {"tool_name": "Bash",
             "tool_input": {"command": "grep '>' .claude/harness-rules.json"}},
            project)
        assert dec == "deny"  # KNOWN: 安全側の偽陽性(指摘7)


# ---- 失敗時挙動 A/B/C(設計書 rev.2 失敗時挙動マトリクス) ---------------

class TestFailureModes:
    def test_a_missing_rules_file_opens(self, tmp_path):
        # シナリオ A: ルールファイル不在 → オープン(素通り、警告のみ)
        # force push という deny 対象でも、ルールが無ければ強制は無効
        _, dec, _ = run_guard(
            {"tool_name": "Bash",
             "tool_input": {"command": "git push --force"}},
            tmp_path)
        assert dec is None

    def test_b_broken_json_closes(self, tmp_path):
        # シナリオ B: JSON 破損 → クローズ(deny)
        claude = tmp_path / ".claude"
        claude.mkdir()
        (claude / "harness-rules.json").write_text(
            "{ broken json", encoding="utf-8")
        _, dec, reason = run_guard(
            {"tool_name": "Bash", "tool_input": {"command": "ls"}},
            tmp_path)
        assert dec == "deny"
        assert "破損" in reason

    def test_b_schema_violation_closes(self, tmp_path):
        # シナリオ B: スキーマ不適合(layer 誤記)→ クローズ(deny)
        # 規約: 誤記は黙殺=ルール失効ではなく deny に倒す
        claude = tmp_path / ".claude"
        claude.mkdir()
        bad = {"version": 1, "rules": [
            {"id": "x", "action": "deny", "layer": "typo",
             "match": {"tool": "Bash"}}]}
        (claude / "harness-rules.json").write_text(
            json.dumps(bad), encoding="utf-8")
        _, dec, _ = run_guard(
            {"tool_name": "Bash", "tool_input": {"command": "ls"}},
            tmp_path)
        assert dec == "deny"

    def test_stdin_broken_with_rules_closes(self, project):
        # stdin 破損 + ルール在り → クローズ(素通りの抜け穴を作らない)
        _, dec, reason = run_guard("THIS IS NOT JSON", project)
        assert dec == "deny"
        assert "解析" in reason

    def test_stdin_broken_without_rules_opens(self, tmp_path):
        # stdin 破損 + ルール不在 → オープン(未導入を邪魔しない)
        _, dec, _ = run_guard("NOT JSON", tmp_path)
        assert dec is None


# ---- 不備のある match は設定破損として止める(レビュー指摘6、v0.3.1) ------
# 条件は harness-verify.py の A-MATCH と同一。両者の一致は
# test_harness_verify.py の TestMatchParityWithGuard が検証する。

class TestInvalidMatchCloses:
    @pytest.mark.parametrize("match", [
        {},                                      # 全ツール全操作に該当していた
        None,
        "Bash",
        {"tool": "NotebookEdit"},                # ツール丸ごと(L1 の deny で書く)
        {"tool": "Bash", "command_regx": "x"},   # キー名の誤記
        {"tool": "Bash", "command_regex": ""},   # 空文字は全コマンドに該当する
        {"command_regex": "x"},
    ])
    def test_reported_as_broken_config(self, tmp_path, match):
        claude = tmp_path / ".claude"
        claude.mkdir()
        (claude / "harness-rules.json").write_text(json.dumps(
            {"version": 1, "rules": [
                {"id": "bad-rule", "action": "deny", "layer": "hook",
                 "match": match}]}), encoding="utf-8")
        code, dec, reason = run_guard(
            {"tool_name": "Bash", "tool_input": {"command": "ls"}},
            tmp_path)
        assert (code, dec) == (0, "deny")
        assert "破損" in reason and "bad-rule" in reason
        assert "NEVER ルール違反" not in reason

    def test_empty_regex_does_not_mask_path_glob(self, tmp_path):
        # 空の command_regex が在っても path_glob の照合は働く
        claude = tmp_path / ".claude"
        claude.mkdir()
        (claude / "harness-rules.json").write_text(json.dumps(
            {"version": 1, "rules": [
                {"id": "r", "action": "deny", "layer": "hook",
                 "match": {"tool": "Edit", "command_regex": "",
                           "path_glob": "**/x.txt"}}]}), encoding="utf-8")
        _, dec, _ = run_guard(
            {"tool_name": "Edit", "tool_input": {"file_path": "x.txt"}},
            tmp_path)
        assert dec == "deny"


# ---- 出荷テンプレートの CONFIRM ルール(v0.3.1) -------------------------

class TestShippedConfirmTemplate:
    TPL = os.path.join(os.path.dirname(__file__), os.pardir, "skills",
                       "init", "templates", "harness-rules.json.template")

    @pytest.mark.parametrize("tool,key", [
        ("Edit", "file_path"), ("Write", "file_path"),
        ("MultiEdit", "file_path"), ("NotebookEdit", "notebook_path"),
    ])
    def test_all_edit_tools_ask(self, tmp_path, tool, key):
        with open(self.TPL, encoding="utf-8") as f:
            text = f.read()
        for name, value in {"{{CONFIRM_RULE_ID}}": "confirm-x",
                            "{{PATH_GLOB}}": "**/protected/**",
                            "{{PATH_FRAGMENT_REGEX}}": "protected/",
                            "{{COMMAND_REGEX}}": "never-matches"}.items():
            text = text.replace(name, value)
        claude = tmp_path / ".claude"
        claude.mkdir()
        (claude / "harness-rules.json").write_text(text, encoding="utf-8")
        _, dec, reason = run_guard(
            {"tool_name": tool, "tool_input": {key: "protected/a.ipynb"}},
            tmp_path)
        assert dec == "ask", f"{tool}: {dec}"
        assert "confirm-x" in reason


# ---- 出荷テンプレートの push 系ルール(v0.3.2) --------------------------
# テンプレートの regex を実際の base 名に置換し、エンジンを通して判定する。

class TestShippedGitRules:
    TPL = TestShippedConfirmTemplate.TPL
    BASE_ID, FORCE_ID = "no-direct-push-to-base", "no-force-push"

    def _run(self, tmp_path, command, base="main"):
        with open(self.TPL, encoding="utf-8") as f:
            rules = json.loads(f.read().replace("{{BASE_BRANCH}}", base))["rules"]
        rules = [r for r in rules if r["id"] in (self.BASE_ID, self.FORCE_ID)]
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "harness-rules.json").write_text(
            json.dumps({"version": 1, "rules": rules}), encoding="utf-8")
        code, dec, reason = run_guard(
            {"tool_name": "Bash", "tool_input": {"command": command}}, tmp_path)
        assert code == 0
        return dec, reason or ""

    @pytest.mark.parametrize("command", [
        "git push origin main",
        "git push -u origin main 2>&1",
        "git push origin HEAD:main",
        "git push origin HEAD:refs/heads/main",
        "git push origin --delete main",
        "cd /r && git push origin main",
        "git push \\\n  -u origin \\\n  main",
        # 以下は v0.3.1 の雛形が見逃していた形
        "git push origin main; echo ok",
        "git push origin main&& echo ok",
        "git push origin main|tail -3",
        "(git push origin main)",
        "git push origin main>push.log",
        "git -C /path/to/repo push origin main",
        "git -C '/path with space' push origin main",
        'git -C "$(git rev-parse --show-toplevel)" push origin main',
        'git -c user.name="A B" push origin main',
        "git --no-pager push origin main",
        'git push origin "main"',
        "git push origin 'HEAD:main'",
        "git push origin +main",
    ])
    def test_push_to_base_denied(self, tmp_path, command):
        dec, reason = self._run(tmp_path, command)
        assert dec == "deny" and self.BASE_ID in reason

    @pytest.mark.parametrize("command", [
        "git push -u origin feat/x",
        "git push origin feature/main-menu",
        "git push origin mainline",
        "git push origin fix-main",
        "git push origin main:backup/x",
        "git push -u origin feat/x && gh pr create --base main",
        "git push -u origin feat/x; git switch main && git pull origin main",
        "git push origin feat/x 2>&1 | grep main",
        "git fetch origin main",
        "git --no-pager stash push main",
        'grep -rn "git push origin main" docs/',
        # 以下は v0.3.1 の雛形が誤って止めていた形
        "git push -u origin feat/x\ngit switch main",
        "git push -u origin feat/x\nmain",
    ])
    def test_other_push_passes(self, tmp_path, command):
        assert self._run(tmp_path, command)[0] is None

    @pytest.mark.parametrize("base", ["develop", "release/v1"])
    def test_other_base_names(self, tmp_path, base):
        for i, (command, expected) in enumerate([
                (f"git push origin {base}; echo ok", "deny"),
                (f"git push origin HEAD:{base}", "deny"),
                (f"git push origin {base}-x", None),
                ("git push origin main", None)]):
            root = tmp_path / str(i)
            root.mkdir()
            assert self._run(root, command, base)[0] == expected, command

    @pytest.mark.parametrize("command", [
        "git push --force",
        "git push -f origin feat/x",
        "git push -uf origin feat/x",
        "git push origin feat/x --force; echo ok",
        "git push --force-with-lease",
        "git push --force-with-lease=feat/x:abc123 origin feat/x",
        "git push origin +feat/x",
        'git push origin "+HEAD:feat/x"',
        "git -C '/path with space' push -f",
        "git push \\\n  --force origin feat/x",
    ])
    def test_force_push_denied(self, tmp_path, command):
        dec, reason = self._run(tmp_path, command)
        assert dec == "deny" and self.FORCE_ID in reason

    @pytest.mark.parametrize("command", [
        "git push --follow-tags",
        "git push --no-verify origin feat/force",
        "git push origin feat/x-f",
        "git push -u origin feat/x && rm -f a",
        "git push -u origin feat/x\nrm -f a",
        "git push origin feat/x | grep -f patterns",
        "git tag -f v1 && git push origin v1",
        "git fetch origin +refs/heads/*:refs/remotes/origin/*",
        'git push origin "v$(date +%Y%m%d)"',
        'grep -rn "git push --force" docs/',
    ])
    def test_not_force_push_passes(self, tmp_path, command):
        assert self._run(tmp_path, command)[0] is None

    @pytest.mark.parametrize("command", [
        "git push",                         # base 上かどうかは git の状態に依存
        "git push origin HEAD",
        "git push --all origin",
        'git push origin "$BASE"',
        'bash -c "git push origin main"',
    ])
    def test_known_misses(self, tmp_path, command):
        """直すべき挙動ではなく現状の記録。拾えるようになったら更新する。"""
        assert self._run(tmp_path, command)[0] is None

    @pytest.mark.parametrize("command", [
        'git commit -m "git push origin main を禁止"',
        "git push origin feature/main",
        "git push -u origin feat/x  # base is main",
    ])
    def test_known_false_positives(self, tmp_path, command):
        """同上(安全側に倒れる既知の誤発動)。"""
        assert self._run(tmp_path, command)[0] == "deny"


# ---- フックが動けないときは操作を止める(v0.3.1) -------------------------
# 実際に止まるかは Claude Code 側の挙動(2.1.295 以降)。ここでは設定漏れだけを防ぐ。

class TestHooksFailClosed:
    def test_every_hook_blocks_on_failure(self):
        path = os.path.join(os.path.dirname(__file__), os.pardir,
                            "hooks", "hooks.json")
        with open(path, encoding="utf-8") as f:
            entries = json.load(f)["hooks"]["PreToolUse"]
        hooks = [h for e in entries for h in e["hooks"]]
        assert len(hooks) == 2
        assert all(h.get("onFailure") == "block" for h in hooks)


# ---- cwd フォールバック(env 不在時) -----------------------------------

class TestCwdFallback:
    def test_resolves_via_cwd_when_env_absent(self, project):
        # CLAUDE_PROJECT_DIR が無くても event.cwd / cwd から解決する
        ev = {"tool_name": "Bash",
              "tool_input": {"command": "git push --force"},
              "cwd": str(project)}
        _, dec, _ = run_guard(ev, project, env_project=False)
        assert dec == "deny"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))

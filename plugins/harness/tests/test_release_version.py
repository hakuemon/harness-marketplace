"""配布する版号が 1 つにそろっているか(v0.4.0)。

plugin.json の版号を基準に、marketplace.json、docs/DEVELOPMENT.md の構造ツリー、
CHANGELOG.md の 2 か所(ロードマップの「(現在)」と、いちばん上の変更点)を比べる。
版号を上げるときの直し忘れを、PR の時点で赤にする。
"""

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def test_release_version_is_consistent():
    plugin = json.loads((REPO / "plugins/harness/.claude-plugin/plugin.json")
                        .read_text(encoding="utf-8"))
    market = json.loads((REPO / ".claude-plugin/marketplace.json")
                        .read_text(encoding="utf-8"))
    develop = (REPO / "docs/DEVELOPMENT.md").read_text(encoding="utf-8")
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    want = plugin["version"]

    found = {
        "marketplace.json": [p["version"] for p in market["plugins"]
                             if p["name"] == plugin["name"]],
        "DEVELOPMENT の構造ツリー": re.findall(r"plugin\.json\s+# version (\S+)", develop),
        "CHANGELOG のロードマップ(現在)": re.findall(r"\*\*v([^*\s]+)\*\*\(現在\)", changelog),
        # 新しい版が上。いちばん上の変更点が、いまの版のものであること
        "CHANGELOG のいちばん上の変更点": re.findall(
            r"^## v(\S+) の変更点$", changelog, re.M)[:1],
    }
    # 書式が変わって拾えなくなった場合([])も、2 か所に増えた場合も失敗させる
    assert found == {place: [want] for place in found}

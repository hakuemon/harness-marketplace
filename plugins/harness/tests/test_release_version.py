"""配布する版号が 1 つにそろっているか(v0.4.0)。

plugin.json の版号を基準に、marketplace.json と README の 3 か所を比べる。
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
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    want = plugin["version"]

    found = {
        "marketplace.json": [p["version"] for p in market["plugins"]
                             if p["name"] == plugin["name"]],
        "README の構造ツリー": re.findall(r"plugin\.json\s+# version (\S+)", readme),
        "README のロードマップ(現在)": re.findall(r"\*\*v([^*\s]+)\*\*\(現在\)", readme),
    }
    # 書式が変わって拾えなくなった場合([])も、2 か所に増えた場合も失敗させる
    assert found == {place: [want] for place in found}
    assert f"## v{want} の変更点" in readme

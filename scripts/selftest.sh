#!/usr/bin/env bash
# 自测：在临时目录里跑一遍 record / review / note / list，不碰真实学习数据。
# 用法：scripts/selftest.sh    退出码 0 表示通过。
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export XDG_DATA_HOME="$TMP"

command -v python3 >/dev/null || { echo "需要 python3"; exit 1; }

D="$TMP/learn-coach/demo"
mkdir -p "$D/artifacts" "$D/notes"
cat > "$D/state.json" <<'JSON'
{
  "slug": "demo",
  "home": "TMP_PLACEHOLDER",
  "updatedAt": "2026-01-01T00:00:00Z",
  "mode": "system",
  "mission": { "goal": "selftest", "targetSolo": "relational", "level": "novice", "outOfScope": [] },
  "chunks": [
    { "id": "c1", "title": "第一块", "status": "in_progress", "solo": null, "core": true },
    { "id": "c2", "title": "第二块", "status": "todo", "solo": null, "core": false }
  ],
  "progress": { "gateCount": 0 },
  "misconceptions": [],
  "reviewQueue": [],
  "capabilities": [],
  "log": []
}
JSON
python3 - "$D/state.json" "$D" <<'PY'
import json, sys
p, home = sys.argv[1], sys.argv[2]
s = json.load(open(p)); s["home"] = home
json.dump(s, open(p, "w"), ensure_ascii=False, indent=2)
PY

fail() { echo "✗ $1"; exit 1; }
ok()   { echo "✓ $1"; }

out1="$(python3 "$HERE/record.py" demo --chunk c1 --level multistructural --evidence "selftest: 未达标")"
echo "$out1" | grep -q "未达标" || fail "首个层级应判为未达标：$out1"
ok "未达标也记录（层级粒度）"

out2="$(python3 "$HERE/record.py" demo --chunk c1 --level relational --evidence "selftest: 达标")"
echo "$out2" | grep -q "达标" || fail "达到目标层级应判为达标：$out2"
echo "$out2" | grep -q "gate#2" || fail "gate 计数应为 2：$out2"
ok "达到 targetSolo 即通过，且 gate 自增"

out3="$(python3 "$HERE/record.py" demo --chunk c1 --level relational --result fail --evidence "selftest: 复习未过")"
echo "$out3" | grep -q "未达标" || fail "--result fail 应覆盖层级判定：$out3"
ok "--result 覆盖判定（复习场景）"

python3 "$HERE/review.py" demo --n 2 | grep -q "上次未过" || fail "review 应优先给出 fail 项"
ok "review 优先级（fail 项排最前）"

"$HERE/list.sh" | grep -q "demo" || fail "list.sh 应列出主题"
ok "list.sh 能列出主题"

python3 - "$D/state.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
c1 = next(c for c in s["chunks"] if c["id"] == "c1")
assert s["progress"]["gateCount"] == 3, s["progress"]
assert len(c1["levels"]) == 3, c1["levels"]
assert c1["solo"] == "relational", c1
assert c1["status"] == "passed", c1
item = next(r for r in s["reviewQueue"] if r["chunk"] == "c1")
assert item["fails"] >= 1 and item["intervalGates"] == 1, item
PY
ok "state.json 结构符合 references/state.md"

R() { python3 "$HERE/record.py" demo "$@"; }
N() { python3 "$HERE/note.py" demo "$@"; }

R --chunk c2 --level relational --fragile --evidence "selftest: 心虚地对" >/dev/null   # gate#4
python3 "$HERE/review.py" demo --n 3 | grep -q "fragile" || fail "review 应列出 fragile 项"
ok "--fragile 通过但进入复习优先级"

N miscon --chunk c1 --claim "selftest 错误概念" --evidence "Q1" --probe "换情境" | grep -q "m1 open" \
  || fail "note miscon 应生成 m1"
python3 "$HERE/review.py" demo --n 1 | grep -q "错误概念 m1" || fail "open 错误概念应排第一"
N resolve m1 --evidence "selftest: 重考通过" >/dev/null
ok "note miscon / resolve，且错误概念优先复习"

R --chunk c1 --level relational --evidence "到期复习 1" >/dev/null   # gate#5，c1 到期
R --chunk c2 --level relational --evidence "c2 复习" >/dev/null      # gate#6
R --chunk c2 --level relational --evidence "c2 复习" >/dev/null      # gate#7
out4="$(R --chunk c1 --level relational --evidence "到期复习 2")"   # gate#8，c1 再次到期
echo "$out4" | grep -q "已退役" || fail "连续两次到期通过应退役：$out4"
ok "退役规则：事件到期连续两次通过即移出队列"

N pending --chunk c2 --task "任务 2-A" --question "Q1？" --question "Q2？" >/dev/null
"$HERE/list.sh" | grep -q "未完成：任务 2-A" || fail "list.sh 应显示 pending"
N pending --clear >/dev/null
N capability "能做 selftest" >/dev/null
N defer "之后再讲的问题" --after c2 | grep -q "d1" || fail "note defer 应生成 d1"
N answered d1 >/dev/null
N integrate --result pass --evidence "selftest" | grep -q "PASS" || fail "note integrate"
N pause >/dev/null
python3 - "$D/state.json" <<'PY2'
import json, sys
s = json.load(open(sys.argv[1]))
assert "pending" not in s, s.get("pending")
assert s["capabilities"] == ["能做 selftest"], s["capabilities"]
assert s["deferred"][0]["status"] == "answered", s["deferred"]
assert s["integrate"]["result"] == "pass", s["integrate"]
assert s["misconceptions"][0]["status"] == "resolved", s["misconceptions"]
assert not any(r["chunk"] == "c1" for r in s["reviewQueue"]), s["reviewQueue"]
assert s["log"][-1]["event"] == "pause", s["log"][-1]
PY2
ok "note.py 写入 pending / capability / deferred / integrate / pause"

echo "全部通过"

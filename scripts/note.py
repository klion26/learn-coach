#!/usr/bin/env python3
"""写入 record.py 之外的 state.json 字段，避免手改 JSON。

用法：
  note.py <slug> miscon --claim "认为复制指针就是复制数据" --evidence "GATE2 Q3：…" \
                        --probe "Vec 移动后原变量还能用吗？" [--chunk c3]
  note.py <slug> resolve m3 --evidence "换情境重考通过，并说明原来错在…"
  note.py <slug> pending --chunk c3 --task "任务 3-A · region 标注" \
                         --question "r 的 region 从哪行到哪行？" --question "L4 报错吗？" [--code "…"]
  note.py <slug> pending --clear
  note.py <slug> capability "能指出所有权转移发生在哪一行"
  note.py <slug> defer "为什么 trait object 需要 dyn？" --after c5
  note.py <slug> answered d1
  note.py <slug> integrate --result pass --evidence "跨块任务完成；teach-back 无因果错误"
  note.py <slug> pause

每次写入都会更新 updatedAt 并追加 log。只打印机械事实，供对话里引用。
"""
import argparse
import datetime
import json
import os
import sys


def learn_home():
    override = os.environ.get("LEARN_HOME")
    if override:
        return os.path.expanduser(override)
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "learn-coach")


def find_state(slug):
    for root in (learn_home(), "./learn-coach"):
        p = os.path.join(root, slug, "state.json")
        if os.path.exists(p):
            return p
    sys.exit(f"找不到 {slug} 的 state.json（查过 {learn_home()} 和 ./learn-coach）")


def next_id(items, prefix):
    nums = [int(i["id"][1:]) for i in items if str(i.get("id", "")).startswith(prefix)
            and str(i["id"][1:]).isdigit()]
    return f"{prefix}{max(nums, default=0) + 1}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("miscon", help="追加一条 open 错误概念")
    p.add_argument("--claim", required=True)
    p.add_argument("--evidence", required=True)
    p.add_argument("--probe", required=True)
    p.add_argument("--chunk", default=None)

    p = sub.add_parser("resolve", help="关闭错误概念（需换情境重考通过）")
    p.add_argument("id")
    p.add_argument("--evidence", required=True)

    p = sub.add_parser("pending", help="写入/清除未答完的任务")
    p.add_argument("--chunk")
    p.add_argument("--task")
    p.add_argument("--question", action="append", default=[])
    p.add_argument("--code", default=None)
    p.add_argument("--clear", action="store_true")

    p = sub.add_parser("capability", help="追加一条行为化能力声明")
    p.add_argument("text")

    p = sub.add_parser("defer", help="记下之后再讲的问题")
    p.add_argument("question")
    p.add_argument("--after", required=True, help="在哪个 chunk 之后讲")

    p = sub.add_parser("answered", help="标记 deferred 问题已讲")
    p.add_argument("id")

    p = sub.add_parser("integrate", help="记录 Phase 4 结果")
    p.add_argument("--result", required=True, choices=["pass", "fail"])
    p.add_argument("--evidence", required=True)

    sub.add_parser("pause", help="记录暂停事件")

    a = ap.parse_args()
    path = find_state(a.slug)
    s = json.load(open(path))
    now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = {"at": now, "event": a.cmd}

    if a.cmd == "miscon":
        ms = s.setdefault("misconceptions", [])
        mid = next_id(ms, "m")
        ms.append({"id": mid, "chunk": a.chunk, "claim": a.claim, "evidence": a.evidence,
                   "status": "open", "probe": a.probe, "resolvedAt": None})
        entry["id"] = mid
        msg = f"{mid} open：{a.claim}"
    elif a.cmd == "resolve":
        m = next((m for m in s.get("misconceptions", []) if m.get("id") == a.id), None)
        if m is None:
            sys.exit(f"没有错误概念 {a.id}")
        m.update(status="resolved", resolvedAt=now, resolveEvidence=a.evidence)
        entry["id"] = a.id
        msg = f"{a.id} resolved"
    elif a.cmd == "pending":
        if a.clear:
            s.pop("pending", None)
            msg = "pending 已清除"
        else:
            if not (a.chunk and a.task and a.question):
                sys.exit("pending 需要 --chunk、--task 和至少一个 --question（或用 --clear）")
            s["pending"] = {"chunk": a.chunk, "task": a.task, "code": a.code,
                            "questions": a.question, "note": "恢复时先重贴这组题，不要重讲"}
            msg = f"pending：{a.task}（{len(a.question)} 题）"
    elif a.cmd == "capability":
        caps = s.setdefault("capabilities", [])
        if a.text not in caps:
            caps.append(a.text)
        msg = f"能力 +1：{a.text}"
    elif a.cmd == "defer":
        ds = s.setdefault("deferred", [])
        did = next_id(ds, "d")
        ds.append({"id": did, "question": a.question, "answerAfter": a.after, "status": "open"})
        entry["id"] = did
        msg = f"{did} 记下，{a.after} 之后讲"
    elif a.cmd == "answered":
        d = next((d for d in s.get("deferred", []) if d.get("id") == a.id), None)
        if d is None:
            sys.exit(f"没有 deferred {a.id}")
        d["status"] = "answered"
        msg = f"{a.id} answered"
    elif a.cmd == "integrate":
        s["integrate"] = {"result": a.result, "at": now, "evidence": a.evidence}
        entry["result"] = a.result
        msg = f"INTEGRATE {'PASS' if a.result == 'pass' else '未通过'}"
    else:
        msg = "已记录暂停" + ("（有 pending）" if s.get("pending") else "（无 pending）")

    s["updatedAt"] = now
    s.setdefault("log", []).append(entry)
    json.dump(s, open(path, "w"), ensure_ascii=False, indent=2)
    print(msg)


if __name__ == "__main__":
    main()

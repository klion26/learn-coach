#!/usr/bin/env python3
"""用当前 templates/map.html 重新渲染已有地图：保留各主题的 MAP 数据，改写渲染层。

用法：
  scripts/upgrade-maps.py                # 升级全部主题
  scripts/upgrade-maps.py rust-ownership # 只升级指定主题

做的事：
  1. 从旧 map.html 里抠出 `const MAP = {...};` 原文（不动数据格式、不重排）
  2. 用 node 求值一次做校验（能求出 chunks 才算通过）
  3. 把新模板的 MAP 块替换成这段原文，其余（渲染、样式、箭头、id）全部用新版
  4. 旧文件备份为 map.html.bak
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

SKILL = pathlib.Path(__file__).resolve().parent.parent
TEMPLATE = (SKILL / "templates" / "map.html").read_text()


def learn_home() -> pathlib.Path:
    override = os.environ.get("LEARN_HOME")
    if override:
        return pathlib.Path(os.path.expanduser(override))
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return pathlib.Path(base) / "learn-coach"


def brace_span(text: str, start: int) -> tuple[int, int]:
    """从 start 处的 '{' 开始，返回配对 '}' 之后的结束下标。"""
    depth, i = 0, start
    while i < len(text):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return start, i + 1
        i += 1
    raise ValueError("大括号不配对")


def extract_map(text: str) -> str:
    i = text.find("const MAP")
    if i < 0:
        raise ValueError("找不到 const MAP")
    j = text.find("{", i)
    s, e = brace_span(text, j)
    # 带上后面的分号
    while e < len(text) and text[e] in " \t":
        e += 1
    if e < len(text) and text[e] == ";":
        e += 1
    return text[i:e]


def validate(block: str) -> dict:
    """用 node 求值，确保这段 MAP 能被 JS 解析。"""
    code = block + "\nconsole.log(JSON.stringify(MAP));"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(code)
        tmp = f.name
    try:
        out = subprocess.run(["node", tmp], capture_output=True, text=True)
        if out.returncode != 0:
            raise ValueError(out.stderr.strip()[:400])
        data = json.loads(out.stdout)
        if "chunks" not in data or not data["chunks"]:
            raise ValueError("MAP 里没有 chunks")
        for c in data["chunks"]:
            for k in ("id", "title", "deps"):
                if k not in c:
                    raise ValueError(f"chunk 缺字段 {k}: {c}")
        return data
    finally:
        os.unlink(tmp)


def main() -> None:
    home = learn_home()
    if not home.is_dir():
        sys.exit(f"找不到学习目录：{home}")

    targets = sys.argv[1:] or sorted(p.name for p in home.iterdir() if (p / "map.html").is_file())
    if not targets:
        sys.exit("没有找到 map.html")

    for slug in targets:
        f = home / slug / "map.html"
        if not f.is_file():
            print(f"跳过 {slug}：没有 map.html")
            continue

        old = f.read_text()
        try:
            block = extract_map(old)
            data = validate(block)
            # 新模板里换成旧的 MAP 数据
            new = TEMPLATE
            ni = new.find("const MAP")
            nj = new.find("{", ni)
            ns, ne = brace_span(new, nj)
            while ne < len(new) and new[ne] in " \t":
                ne += 1
            if ne < len(new) and new[ne] == ";":
                ne += 1
            new = new[:ni] + block + new[ne:]
        except Exception as e:  # noqa: BLE001
            print(f"✗ {slug}: {e}")
            continue

        bak = f.with_suffix(".html.bak")
        if bak.exists():
            n = 2
            while f.with_suffix(f".html.bak{n}").exists():
                n += 1
            bak = f.with_suffix(f".html.bak{n}")
        shutil.copy2(f, bak)
        f.write_text(new)
        ids = [c["id"] for c in data["chunks"]]
        print(f"✓ {slug}: {len(ids)} 个节点（{ids[0]}…{ids[-1]}），备份 {bak.name}")


if __name__ == "__main__":
    main()

"""检查账号是否被封禁或标记。

账号列表来自环境变量 USERS：用户名 JSON 数组。
日志只出现序号，不出现用户名：
  python scripts/check_account.py count      输出序号列表 [1, 2, ...]，供 matrix 使用
  python scripts/check_account.py check N    检查第 N 个账号（从 1 开始，即数组中的位置）

判断依据是匿名访问的公开视图：被封禁或被标记的账号对外返回 404。先查 REST API，
匿名额度用完时改查个人主页。
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote

USER_AGENT = "account-check"
ATTEMPTS = 3


def load_usernames(raw: str) -> list[str]:
    data = json.loads(raw)
    if not isinstance(data, list):
        raise RuntimeError("USERS 必须是 JSON 数组")
    names = []
    for item in data:
        if not isinstance(item, str) or not item.strip():
            raise RuntimeError("USERS 的每一项都必须是非空用户名")
        names.append(item.strip())
    if not names:
        raise RuntimeError("USERS 没有用户名")
    return names


def fetch_status(url: str, accept: str) -> tuple[int, dict[str, str]]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers or {})


def rate_limited(status: int, headers: dict[str, str]) -> bool:
    return status == 429 or (status == 403 and headers.get("X-RateLimit-Remaining") == "0")


def classify(status: int) -> str:
    """正常 ok；公开视图找不到账号 missing；其他情况无法判断 unknown。"""
    if status == 200:
        return "ok"
    if status == 404:
        return "missing"
    return "unknown"


def check(username: str, fetch=fetch_status, sleep=time.sleep) -> tuple[str, str]:
    name = quote(username, safe="")
    probes = [
        ("API", f"https://api.github.com/users/{name}", "application/vnd.github+json"),
        ("主页", f"https://github.com/{name}", "text/html"),
    ]
    last = ""
    for label, url, accept in probes:
        for attempt in range(ATTEMPTS):
            try:
                status, headers = fetch(url, accept)
            except OSError as error:
                last = f"{label} 请求失败：{type(error).__name__}"
                sleep(5 * (attempt + 1))
                continue
            if rate_limited(status, headers):
                last = f"{label} 匿名访问被限流（HTTP {status}）"
                break  # 换下一种探测方式
            result = classify(status)
            if result != "unknown":
                return result, f"{label} HTTP {status}"
            last = f"{label} HTTP {status}"
            sleep(5 * (attempt + 1))
    return "unknown", last


def main(argv: list[str]) -> int:
    names = load_usernames(os.environ.get("USERS", ""))
    if argv[:1] == ["count"] and len(argv) == 1:
        print(json.dumps(list(range(1, len(names) + 1))))
        return 0
    if argv[:1] != ["check"] or len(argv) != 2 or not argv[1].isdigit():
        print(__doc__, file=sys.stderr)
        return 2
    index = int(argv[1])
    if not 1 <= index <= len(names):
        print(f"序号 {index} 超出范围 1-{len(names)}", file=sys.stderr)
        return 2
    username = names[index - 1]
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::add-mask::{username}", flush=True)
    result, detail = check(username)
    if result == "ok":
        print(f"账号 {index} 正常（{detail}）")
        return 0
    if result == "missing":
        print(f"::error::账号 {index} 公开视图返回 404（{detail}）：已被封禁、标记、改名或删除")
        return 1
    print(f"::error::账号 {index} 无法判断：{detail}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

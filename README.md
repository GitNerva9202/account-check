# account-check

手动运行 **Actions → account-check → Run workflow**，检查账号是否被封禁或标记，每个账号一个 job。

- Secret `USERS`：用户名 JSON 数组，序号即数组中的位置（从 1 开始）。
- job 名和日志只显示序号（从 1 开始），用户名在日志里被屏蔽。
- 判断依据是匿名访问的公开视图：`/users/{name}` 或个人主页返回 404 即视为封禁、标记、改名或删除；限流或其他错误报“无法判断”。

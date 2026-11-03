# Current Goal

## User Input

<!-- Written by the goal-capture hook: every prompt invoking vibegame-build is appended here verbatim.
     Never edit or summarize it. When the user overrides an earlier request, say so in Done When. -->

好，搞一个可以看到的非常简单的demo即可，之后给我发10.10.114.3这个地址的链接

## Task Breakdown

| Task | Description | Dependencies |
|------|-------------|--------------|
| baseline | 以 `skeletons/2d-bounce-parkour` 为基线铺入项目（scripts/entities/stages/manifest/input-map/scene），得到可运行的弹跳平台原型 |  |
| runtime-verify | 用 Runtime API 驱动运行时，注入输入、断言状态、截图取证，确认原型可玩 | baseline |

## Done When

- [x] 游戏通过 `vibegame run` 启动后能在浏览器里看到画面（非空白 canvas），HUD 正常显示
- [x] 键盘输入能驱动主角移动与跳跃（状态断言 + 截图双重证据）
- [x] 运行时无 JS 报错（console / pageerror 为空）
- [x] 通过 http://10.10.114.3:8765/ 可从局域网访问
- [x] 改动已提交到 git

---

> Use the `language` value defined in `.vibegame/global.json` to write this file. Keep code identifiers, file paths, asset keys, and engine vocabulary in English.

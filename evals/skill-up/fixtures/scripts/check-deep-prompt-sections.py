#!/usr/bin/env python3
"""Check the file handoff that survives copying the final goal code block."""

import os
import re


def require(condition, message):
    if not condition:
        raise SystemExit(message)


text = os.environ.get("EVAL_FINAL_MESSAGE", "")
blocks = re.findall(r"```[^\n]*\n(.*?)\n```", text, re.S)
goals = [block for block in blocks if block.startswith("/goal ")]
require(len(goals) == 1, "需要一个以 /goal 开头的代码块")
goal = goals[0]
opening, *sections = re.split(r"(?m)^# ", goal)
require(opening.strip().startswith("/goal ") and opening.endswith("\n\n"), "首段之后应分节")
require(len(sections) >= 4, "代码块内缺少 # 文件、范围、验收或恢复标题")
title, _, files = sections[0].partition("\n")
require(re.search(r"执行文件|任务文件|交接文件|Execution files|Goal files", title, re.I), "文件区须紧跟目标首段")
bullets = re.findall(r"(?m)^[-*] .+$", files)
require(len(bullets) >= 2, "文件区须独立列出状态和经验文件")
state_path = ".goal-task/release-handoff/state.md"
lessons_path = ".goal-task/release-handoff/lessons.md"
require(state_path in bullets[0], "状态入口必须指向本用例实际生成的任务目录")
require(lessons_path in bullets[1] or re.search(r"(同目录|same directory)[^。\n]*lessons\.md", bullets[1], re.I),
        "经验文件须使用同一个任务目录")
for bullet, name in zip(bullets, ("state.md", "lessons.md")):
    require(name in bullet and re.search(r"读|read", bullet, re.I), f"{name} 须列出路径和读取时机")
    require(re.search(r"更新|创建|写入|update|create", bullet, re.I), f"{name} 须写明维护时机")
    forbid = r"(?:不要|不应|无需|不用|禁止)\s*(?:读|回读)|(?:do not|never)\s+read"
    require(not re.search(forbid, bullet, re.I), f"{name} 的条目不能禁止读取")
    if name == "state.md":
        forbid_update = r"(?:不要|不应|无需|不用|禁止)\s*(?:更新|写入)|(?:do not|never)\s+update"
        require(not re.search(forbid_update, bullet, re.I), "状态文件条目不能禁止更新")
def require_section(pattern, message):
    for section in sections[1:]:
        title, _, body = section.partition("\n")
        if re.search(pattern, title, re.I) and body.strip():
            return
    require(False, message)


require_section(r"范围|Scope", "缺少有内容的范围分节")
require_section(r"验收|Acceptance", "缺少有内容的验收分节")
require_section(r"进度|恢复|续跑|Progress|Recovery", "缺少有内容的进度与恢复分节")
print("Deep 目标的文件清单和 # 标题均位于同一代码块。")

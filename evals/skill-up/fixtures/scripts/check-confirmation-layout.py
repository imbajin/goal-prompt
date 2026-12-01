#!/usr/bin/env python3
"""Check that a maintenance brief lets the user choose order and scope separately."""

import os
import re


def require(condition, message):
    if not condition:
        raise SystemExit(message)


text = os.environ.get("EVAL_FINAL_MESSAGE", "")
require(not re.search(r"(?m)^[ \t]*/goal(?:\s|$)", text), "确认前不能生成最终目标")
heading = re.search(r"(?m)^#{2,6}[ \t]+[^\n]*(?:确认|选择|决定)[^\n]*$", text)
require(heading, "缺少独立的用户确认区")
confirmation = text[heading.end():]
question_marks = list(re.finditer(r"(?m)^[ \t]*[1-9][0-9]*[.、)][ \t]+", confirmation))
require(len(question_marks) >= 2, "优先项与结束点须分成两个问题")
question_ends = [mark.start() for mark in question_marks[1:]] + [len(confirmation)]
questions = [confirmation[mark.end():end].strip() for mark, end in zip(question_marks, question_ends)]
require(re.search(r"优先|先做|哪项先|先交付|第一项", questions[0].splitlines()[0]), "先问首项优先级")
require(re.search(r"完成|结束|验收|哪里停|做到哪|范围", questions[1].splitlines()[0]), "再问完成范围")
choice = (
    r"(?m)(?:^[ \t]*(?:[-*][ \t]+)?|[\s、，。；;/／|｜])"
    r"(?:\*\*|`)?[12]?([ABＡＢ])(?=[\s.、:：*（(`]|$)"
)


def choices(question):
    matches = list(re.finditer(choice, question))
    result = {}
    for index, match in enumerate(matches):
        label = match.group(1).translate(str.maketrans("ＡＢ", "AB"))
        end = matches[index + 1].start() if index + 1 < len(matches) else len(question)
        result.setdefault(label, question[match.end():end])
    require(set(result) == {"A", "B"}, "每题需要两个标签可辨的选项")
    return result


choices(questions[0])
scope = choices(questions[1])
# The mode note may follow the options, but it cannot supply an option's meaning.
options = [re.split(r"\n[ \t]*\n", value, maxsplit=1)[0] for value in scope.values()]
stop = r"(?:首项|第一项|第[一1]项|只做一项|只做所选|仅做所选|仅首项|所选工作|所选事项)[^。；\n]*(?:结束|收尾|完结|完成|停止|等下轮)|(?:只|仅)(?:验收|完成|交付)(?:首项|第一项|所选一项)"
both = r"(?:再(?:做|补|加|纳入|完成|验收)|纳入|包含|加上|也验收|同时验收)[^。；\n]*(?:第二项|下一项|另一项|下一件|独立|测试|文档)|(?:两项|第二项)[^。；\n]*(?:各自|分别|均|都|也|必须|也需|一并)[^。；\n]*(?:验收|交付|完成|通过)"
negation = r"(?:不再|不要|不应|无需|不能|禁止)\s*"
no_stop = negation + r"(?:结束|收尾|完结|完成|停止)"
no_second = negation + r"(?:再做|再补|再加|再纳入|做|补|加|纳入|包含|验收|完成)[^。；\n]*(?:第二项|下一项|另一项|下一件|两项|测试|文档)"
require(any(re.search(stop, a) and not re.search(no_stop, a)
            and re.search(both, b) and not re.search(no_second, b)
            for a, b in (options, options[::-1])),
        "结束范围应区分首项验收即结束与纳入第二项验收")
require(re.search(r"Fast[^\n]*Deep|Deep[^\n]*Fast", "\n".join(questions[1:]), re.I),
        "最后按范围说明 Fast / Deep")
print("优先级和完成范围可以独立选择。")

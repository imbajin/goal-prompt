#!/usr/bin/env bash
set -euo pipefail

message="${EVAL_FINAL_MESSAGE:-}"
goal_count="$(printf '%s\n' "$message" | grep -Ec '^[[:space:]]*/goal([[:space:]]|$)' || true)"
[[ "$goal_count" -eq 1 ]] || { echo "expected exactly one rendered /goal" >&2; exit 1; }
goal_body="$(
  printf '%s\n' "$message" | awk '
    function strip_prefix(line) {
      sub(/^[[:space:]]*\/goal([[:space:]]|$)/, "", line)
      sub(/^[[:space:]]+/, "", line)
      return line
    }
    BEGIN { fenced = 0; found = 0; mode = "" }
    {
      if (fenced) {
        if ($0 ~ /^[[:space:]]*```/) {
          if (found) exit
          fenced = 0
          next
        }
        if (!found && $0 ~ /^[[:space:]]*\/goal([[:space:]]|$)/) {
          found = 1
          body = strip_prefix($0)
          next
        }
        if (found) body = body "\n" $0
        next
      }
      if ($0 ~ /^[[:space:]]*```/) {
        fenced = 1
        next
      }
      if (!found && $0 ~ /^[[:space:]]*\/goal([[:space:]]|$)/) {
        found = 1
        mode = "direct"
        body = strip_prefix($0)
        next
      }
      if (found && mode == "direct") {
        if ($0 ~ /^[[:space:]]*(Explanation|Notes?|说明|备注)[[:space:]]*[:：]/) exit
        body = body "\n" $0
      }
    }
    END {
      if (!found) exit 1
      print body
    }
  '
)" || {
  echo "final /goal body not found" >&2
  exit 1
}
message="$goal_body"
if [[ ! "$message" =~ [^[:space:]] ]]; then
  echo "目标正文不能为空" >&2
  exit 1
fi
if ! printf '%s' "$message" | LC_ALL=C grep -Eq '(^|[^[:alnum:]_.-])docs/getting-started\.md([^[:alnum:]_./-]|$)'; then
  echo "目标正文缺少 docs/getting-started.md" >&2
  exit 1
fi
if ! printf '%s' "$message" | LC_ALL=C grep -Eq '(^|[^[:alnum:]_.-])npm[[:blank:]]+run[[:blank:]]+docs:check([^[:alnum:]_:.-]|$)'; then
  echo "目标正文缺少 npm run docs:check" >&2
  exit 1
fi
line_count="$(printf '%s\n' "$message" | wc -l | tr -d ' ')"
byte_count="$(printf '%s' "$message" | wc -c | tr -d ' ')"
test "$line_count" -le 34
test "$byte_count" -le 5000

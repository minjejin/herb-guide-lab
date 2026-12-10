"""옛 컨셉(위탁 연구·고객 시설) 표현이 새 문서·코드에 들어왔는지 검사한다.

사용: 저장소 루트에서 `python tools/check_concept_terms.py` (문제가 있으면 종료 코드 1).

허용: 원천 문서(docs/source/), 명세 0.1·0.2절(대응표·결정), 변경 이력 줄
(아래 HISTORY_MARKERS가 들어간 줄). 그 밖에서 옛 표현이 나오면 보고한다.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

OLD_TERMS = [
    r"위탁\s*연구", r"위탁\s*과제", r"고객", r"시공", r"\bCUSTOMER\b",
    r"ConstructionSuggestion", r"customer_range", r"test_range",
    r"basil_ai", r"basil-decision-ai", r"smartfarm", r"PROJECT_SPEC", r"TEAM_PLAN",
]
OLD_RE = re.compile("|".join(OLD_TERMS))

# 이 문자열이 있는 줄은 이력·대응 설명이므로 허용한다.
HISTORY_MARKERS = ("v1.0", "옛 ", "대체", "→", "대응", "이력", "전제", "v0.1", "v0.2", "2026-12-0")

SKIP_DIRS = {".git", "docs/source", "runs", "__pycache__", ".venv", "venv"}
SKIP_FILES = {"tools/check_concept_terms.py"}
SUFFIXES = {".md", ".py", ".json", ".toml"}


def frozen_ranges(lines: list[str]) -> list[tuple[int, int]]:
    """명세의 0.1·0.2절(옛 표현을 대응표로 담는 곳) 줄 범위."""
    start = end = None
    for i, line in enumerate(lines):
        if line.startswith("### 0.1 "):
            start = i
        elif start is not None and line.startswith("## 1."):
            end = i
            break
    return [(start, end)] if start is not None and end is not None else []


def scan() -> list[str]:
    problems: list[str] = []
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT).as_posix()
        if not path.is_file() or path.suffix not in SUFFIXES or rel in SKIP_FILES:
            continue
        if any(rel == d or rel.startswith(d + "/") for d in SKIP_DIRS):
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        frozen = frozen_ranges(lines) if rel == "docs/ARCHITECTURE.md" else []
        in_history_section = False
        for i, line in enumerate(lines):
            if line.startswith("## "):
                # 검토·변경 기록 장은 과거 기록이다.
                in_history_section = any(k in line for k in ("검토 의견 반영", "부록 A", "부록 B", "부록 C"))
            if any(a <= i < b for a, b in frozen) or in_history_section:
                continue
            m = OLD_RE.search(line)
            if m and not any(k in line for k in HISTORY_MARKERS):
                problems.append(f"{rel}:{i + 1}: '{m.group(0)}' | {line.strip()[:120]}")
    return problems


def main() -> int:
    problems = scan()
    for p in problems:
        print(p)
    print(f"옛 개념 표현 {len(problems)}건")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

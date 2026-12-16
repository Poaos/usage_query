#!/usr/bin/env python3
"""Argos-compatible CLI output for AI Quota Monitor."""

from ai_quota_core import collect_quota_snapshot


def main():
    snap = collect_quota_snapshot()
    print(snap["top_bar"])
    print("---")
    print(f"AI 配额与费率 ({snap['updated_at']} 更新) | refresh=true")
    for title, lines in snap["sections"]:
        print("---")
        print(title)
        for line in lines:
            print(line)


if __name__ == "__main__":
    main()

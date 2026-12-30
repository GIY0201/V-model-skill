# SPDX-License-Identifier: MPL-2.0
"""A tiny console lesson. Only the two printed interactions are in scope."""
import sys


def lesson(body):
    if not body.strip():
        print("본문이 없습니다.")
        return
    print("설명: " + body)
    print("질문: 물이 어는 온도는?")


if __name__ == "__main__":
    lesson(sys.argv[1])

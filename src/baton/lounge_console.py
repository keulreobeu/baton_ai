"""Run one program in its own console window and keep the window open when it fails.

Started as a script by :mod:`baton.lounge_work`, with the program and its arguments as argv.
It only uses the standard library, so that the window works whatever the project folder holds.
"""
import signal
import subprocess
import sys


def main(argv):
    # Ctrl+C is for the program in the window. A handler, unlike SIG_IGN, is not inherited by it.
    signal.signal(signal.SIGINT, lambda *_: None)
    try:
        code = subprocess.call(argv)
    except OSError:
        print("프로그램을 시작하지 못했습니다.", flush=True)
        code = 1
    if code:
        print(f"\n종료 코드 {code}로 끝났습니다. 창을 닫으려면 Enter를 누르세요.", flush=True)
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

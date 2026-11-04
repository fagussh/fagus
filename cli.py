"""터미널에서 챗봇과 대화하기: python cli.py"""

from fagus.bot import FarmChatbot


def main() -> None:
    bot = FarmChatbot()
    print("🌱 파구스 스마트팜 챗봇입니다. 종료: exit, 대화 초기화: reset\n")
    while True:
        try:
            text = input("나> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text.lower() in {"exit", "quit", "종료"}:
            break
        if text.lower() in {"reset", "초기화"}:
            bot.reset()
            print("(대화를 초기화했습니다)\n")
            continue
        print("파구스> ", end="", flush=True)
        for event in bot.chat(text):
            if event.kind == "text":
                print(event.data["text"], end="", flush=True)
            elif event.kind == "tool_call":
                print(f"\n  [도구] {event.data['name']} {event.data['input']}", flush=True)
            elif event.kind == "error":
                print(f"\n  [오류] {event.data['message']}", flush=True)
        print("\n")


if __name__ == "__main__":
    main()

"""Command line: python -m support_agent"""

from support_agent import data
from support_agent.agent import Agent

EXIT_COMMANDS = ("exit", "quit", "退出")


def main() -> None:
    agent = Agent(data.load())
    print("输入问题，或输入“退出”结束。/ Type a question, or \"exit\" to leave.")
    try:
        while (message := input("\n> ").strip()).lower() not in EXIT_COMMANDS:
            if message:
                print(agent.handle(message))
    except (EOFError, KeyboardInterrupt):
        print()


if __name__ == "__main__":
    main()

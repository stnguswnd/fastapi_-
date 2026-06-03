from __future__ import annotations

import argparse

from marketing_agent.agent.graph import run_agent
from marketing_agent.tracing import configure_logging


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", required=True)
    parser.add_argument("--session-id", default="local-session")
    parser.add_argument("--user-id", default="local-user")
    parser.add_argument("--project-id", default="oliveyoung-demo")
    args = parser.parse_args()

    result = run_agent(
        args.query,
        session_id=args.session_id,
        user_id=args.user_id,
        project_id=args.project_id,
    )
    print(result.get("final_answer") or result.get("draft_answer"))


if __name__ == "__main__":
    main()

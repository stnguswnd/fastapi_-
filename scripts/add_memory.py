from __future__ import annotations

import argparse

from marketing_agent.context import MemoryStore
from marketing_agent.db import create_all, get_session


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", default="local-user")
    parser.add_argument("--project-id", default="oliveyoung-demo")
    parser.add_argument("--type", default="preference")
    parser.add_argument("--content", required=True)
    parser.add_argument("--importance", type=int, default=1)
    args = parser.parse_args()
    create_all()
    with get_session() as session:
        item = MemoryStore(session).add_memory(
            user_id=args.user_id,
            project_id=args.project_id,
            memory_type=args.type,
            content=args.content,
            importance=args.importance,
            source="cli",
        )
        print({"id": item.id, "status": "created"})


if __name__ == "__main__":
    main()

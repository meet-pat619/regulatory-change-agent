"""The person's side: decide on the draft tickets of a paused run, then let it finish.

Run:  python review.py <run id>        (graph.py prints the run id when it pauses)

Nothing is filed until every ticket has a decision. Leaving early (Ctrl+C) decides
nothing, and the run stays paused.
"""

import sys

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

import graph
import mcp_server


def ask(ticket):
    print("\n" + "-" * 70)
    print(f"Ticket {ticket['id']}  [{ticket['status']}]")
    print(f"Question:  {ticket['question']}")
    print(f"Answer:    {ticket['answer']}")
    print(f"Relies on: {ticket['rule']}")
    print("Why it may be at risk:")
    for reason in ticket["reasons"]:
        print(f"  * {reason}")
    while True:
        reply = input("approve or reject? [a/r] ").strip().lower()
        if reply in ("a", "approve"):
            return "approve"
        if reply in ("r", "reject"):
            return "reject"


def main(run_id):
    with PostgresSaver.from_conn_string(graph.DATABASE_URL) as saver:
        saver.setup()
        app = graph.build_graph(client=None, checkpointer=saver)   # no model needed now
        config = graph.run_config(run_id)
        state = app.get_state(config)
        if "review" not in state.next:
            raise SystemExit(f"Nothing is waiting for review under {run_id}")

        tickets = state.values["tickets"]
        print(f"{len(tickets)} tickets to review for {state.values['name']}")
        decisions = {str(t["id"]): ask(t) for t in tickets}
        app.invoke(Command(resume=decisions), config, durability="sync")

    print("\nDone:")
    for t in tickets:
        print(f"  ticket {t['id']}: {mcp_server.read_ticket(t['id']).status}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python review.py <run id>")
    try:
        main(sys.argv[1])
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\nStopped. Nothing was decided, and the run is still paused.")
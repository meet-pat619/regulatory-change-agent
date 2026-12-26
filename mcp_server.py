"""MCP server: RBI rule search (from P1) and draft review tickets, for any MCP app.

Tools:     search_rules   read only, safe for a model to call freely
           draft_ticket   writes, but only ever a DRAFT
Resource:  ticket://{id}  read one ticket

Nothing here can approve or file a ticket. That is deliberate: whatever app connects,
the model inside it can only propose. Filing belongs to a person.

Needs P1 running:  uvicorn app.api:app        (in the compliance-copilot repo)
Try it:            python try_mcp.py
"""

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated, List

import requests
from dotenv import load_dotenv
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
P1_URL = os.environ.get("P1_URL", "http://127.0.0.1:8000")
DB = Path(os.environ.get("TICKETS_DB", ROOT / "tickets.db"))

mcp = MCPServer("regulatory-change", version="0.1.0")


# ------------------------------------------------------------------- search

class Passage(BaseModel):
    filename: str
    title: str
    page: int
    text: str


# The function's name, type hints and docstring become what the model sees. In
# agent_by_hand.py we wrote that JSON by hand.
@mcp.tool()
def search_rules(
    query: Annotated[str, Field(min_length=3, max_length=500,
                                description="One requirement, in plain words")],
    k: Annotated[int, Field(ge=1, le=20, description="How many passages")] = 5,
) -> List[Passage]:
    """Search existing RBI Directions. Use a short, specific query about one requirement."""
    try:
        r = requests.post(f"{P1_URL}/search", json={"question": query, "k": k}, timeout=60)
        r.raise_for_status()
    except requests.RequestException as e:
        # ToolError reaches the model as a readable message instead of a crash.
        raise ToolError(f"Rule search is unavailable: {type(e).__name__}") from e
    return [Passage(filename=p["filename"], title=p["title"], page=p["page"],
                    text=p["text"]) for p in r.json()["passages"]]


# ------------------------------------------------------------------ tickets

class Ticket(BaseModel):
    id: int
    status: str
    amendment: str
    rule: str
    quote: str
    reason: str
    created_at: str


def database():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS tickets (
                      id INTEGER PRIMARY KEY,
                      status TEXT NOT NULL DEFAULT 'draft',
                      amendment TEXT NOT NULL,
                      rule TEXT NOT NULL,
                      quote TEXT NOT NULL,
                      reason TEXT NOT NULL,
                      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    return db


def read_ticket(ticket_id):
    with closing(database()) as db:
        row = db.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return Ticket(**dict(row)) if row else None


@mcp.tool()
def draft_ticket(
    amendment: Annotated[str, Field(min_length=3, description="Name of the amendment")],
    rule: Annotated[str, Field(min_length=3, description="Document and page affected")],
    quote: Annotated[str, Field(min_length=15, description="The affected rule, verbatim")],
    reason: Annotated[str, Field(min_length=10, description="How the amendment affects it")],
) -> Ticket:
    """Save a DRAFT review ticket for a person to approve or reject. This does not file it."""
    with closing(database()) as db, db:
        new_id = db.execute(
            "INSERT INTO tickets (amendment, rule, quote, reason) VALUES (?, ?, ?, ?)",
            (amendment, rule, quote, reason)).lastrowid
    return read_ticket(new_id)


@mcp.resource("ticket://{ticket_id}", mime_type="application/json")
def ticket(ticket_id: int) -> str:
    """One review ticket."""
    found = read_ticket(ticket_id)
    if found is None:
        raise ResourceNotFoundError(f"No ticket {ticket_id}")
    return found.model_dump_json()


if __name__ == "__main__":
    # stdio: the host starts this file and talks to it over stdin and stdout, so a
    # print() here would corrupt the conversation.
    mcp.run()
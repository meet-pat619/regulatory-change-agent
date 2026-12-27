"""Record what the agent did, step by step, in Langfuse.

Optional: with no Langfuse keys in .env, step() does nothing and the agent runs as before.
With keys, every search and model call is sent to Langfuse, including the full RBI text the
model was shown. That is public text. Do not use this with private documents.

.env:   LANGFUSE_PUBLIC_KEY=...
        LANGFUSE_SECRET_KEY=...
        LANGFUSE_BASE_URL=https://us.cloud.langfuse.com   (only if your project is not in
                                                           the EU region)
"""

import os
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")
ON = bool(os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"))
if ON:
    from langfuse import get_client


class NotRecorded:
    def update(self, **details):
        pass


@contextmanager
def step(name, kind="span", **details):
    """One recorded step. Steps opened inside it appear underneath it.

    kind: "agent", "retriever" (a search), "generation" (a model call) or "span".
    """
    if not ON:
        yield NotRecorded()
        return
    with get_client().start_as_current_observation(name=name, as_type=kind,
                                                   **details) as recorded:
        yield recorded
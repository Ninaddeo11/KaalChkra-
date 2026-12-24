"""Replay CSV or JSONL files into Kaalchakra. Run from the repository root.

    python scripts/feed.py samples/cert_logon.csv --mapping cert_logon

See backend/feed.py for options and the mapping format.
"""

import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
if not Path("config/topology.yaml").exists():
    sys.exit(f"Run from the repository root: cd {root}")
sys.path.insert(0, str(root))

from backend.feed import main  # noqa: E402

sys.exit(main())

"""Compare two evaluation summaries (pooled metrics must be identical for a faithful reproduction)."""

from __future__ import annotations

import json
import sys

a, b = (json.load(open(p)) for p in sys.argv[1:3])
same = json.dumps(a["pooled"], sort_keys=True, default=float) == json.dumps(b["pooled"], sort_keys=True, default=float)
print("pooled held-out metrics:", "IDENTICAL to the saved results" if same else "DIFFERENT from the saved results")
raise SystemExit(0 if same else 1)

import sys
from pathlib import Path

# Ensure the project root (containing the `app` package) is importable
# regardless of how pytest is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parent))

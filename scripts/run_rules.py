"""Toplu çalıştırıcı kabuğu. Kullanım:

    python scripts/run_rules.py --split ayar
    python scripts/run_rules.py --split kontrol    # yazılı onay ister
    python scripts/run_rules.py --split test       # yazılı onay ister, bir kez çalışır

Asıl mantık eval/toplu.py içindedir.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eval.toplu import main  # noqa: E402

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

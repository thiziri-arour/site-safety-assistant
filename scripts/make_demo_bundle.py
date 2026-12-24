# copies the seeded demo data (database, pixelated snapshots, annotated videos) into demo/
# so the online version can start with it. Run after scripts/seed_demo.py.
import shutil
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT / "demo"

if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir()
src = sqlite3.connect(DATA / "safety.db")
dst = sqlite3.connect(OUT / "safety.db")
src.backup(dst)  # consistent copy even if the server is running
dst.execute("DELETE FROM audit_log")  # start the public demo with an empty audit log
dst.commit()
dst.execute("VACUUM")
dst.close()
src.close()
for folder in ("snapshots", "media"):
    shutil.copytree(DATA / folder, OUT / folder)
size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
print(f"demo bundle written to {OUT} ({size:.1f} MB)")

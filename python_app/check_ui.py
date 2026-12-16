import subprocess
import sys
from pathlib import Path
folder = Path(__file__).resolve().parent
subprocess.run([sys.executable,'-B','app.py','--check'],cwd=folder,check=True)

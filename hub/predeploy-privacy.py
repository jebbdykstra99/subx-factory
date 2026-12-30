#!/usr/bin/env python3
"""Firebase Hosting hook. Kept outside the public hub/site directory."""
import os
import subprocess
import sys
from pathlib import Path

hub = Path(__file__).resolve().parent
source = os.environ.get("SUBX_PRIVACY_SOURCE")
root = Path(source).resolve() if source else hub.parent
script = root / "scripts" / "predeploy-privacy-check"
if not script.is_file():
    sys.exit("FAIL privacy predeploy: cannot find %s. Deploy from the full repository, or for a "
             "staged hub set SUBX_PRIVACY_SOURCE to the reviewed repository checkout." % script)
site = os.environ.get("RESOURCE_DIR") or str(hub / "site")
sys.exit(subprocess.run([sys.executable, str(script), "--site", site]).returncode)

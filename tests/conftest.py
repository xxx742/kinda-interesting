"""Expose the application and its standalone acquisition modules to pytest."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from paths import PODCAST_ROOT, WECHAT_ROOT

sys.path[:0] = [str(PODCAST_ROOT), str(WECHAT_ROOT)]

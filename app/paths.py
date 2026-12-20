"""Filesystem locations shared by the application, development tools and tests."""
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
REPO_ROOT = APP_ROOT.parent
DATA_ROOT = REPO_ROOT / "private-data"
WEB_ROOT = REPO_ROOT / "web"
WEB_DIST = WEB_ROOT / "dist"
CONTRACTS_ROOT = APP_ROOT / "contracts"
FIXTURES_ROOT = APP_ROOT / "fixtures"
PODCAST_ROOT = APP_ROOT / "podcast-processing"
WECHAT_ROOT = APP_ROOT / "wechat-acquisition"
ARCHIVE_ROOT = REPO_ROOT / "docs" / "archive"
RESEARCH_ROOT = ARCHIVE_ROOT / "research"
SERVER_FILE = APP_ROOT / "server.py"

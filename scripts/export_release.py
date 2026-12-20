#!/usr/bin/env python3
"""Build a source-only, history-free release from the current working tree."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory

# Direct script execution starts with scripts/ on sys.path.
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from paths import REPO_ROOT as ROOT

MAX_BYTES = 5_000_000
ROOT_FILES = frozenset("""
LICENSE README.md THIRD_PARTY.md INSTALL.md install.sh start.sh doctor.sh requirements.txt
""".split())
EXACT_FILES = frozenset("""
app/paths.py tests/conftest.py
app/contracts/README.md
app/wechat-acquisition/README.release.md
app/wechat-acquisition/accounts.example.json
app/wechat-acquisition/reading-policy.example.json
scripts/export_release.py scripts/migrate_reader_profile.py scripts/deep_trial.py
web/index.html web/package.json web/package-lock.json web/README.md
web/public/licenses/ATTRIBUTIONS.txt web/public/licenses/react-family-MIT.txt
web/public/licenses/pdfjs-Apache-2.0.txt web/public/licenses/qcms-MIT.txt
web/public/licenses/pdfjs-qcms-MIT.txt
web/banned-ui-words.json web/checks/banned-words.mjs web/checks/syntax.mjs
app/fixtures/codex_cli_0164_events.json app/fixtures/rf-synthetic.json
app/fixtures/screen_batch_failures_20261031.json app/fixtures/wechat_item_synthetic.json
web/fixtures/net-layout-synthetic.json web/fixtures/net-v2-layout-synthetic.json
""".split())
# This internal browser check embeds identities from the maintainer's library.
# Development-only tests: they need scripts, fixtures or private README files that the release copy leaves out.
EXCLUDED_FILES = frozenset({Path('web/test_release_browser.cjs'), Path('tests/test_budget_trial.py'), Path('tests/test_export_release.py')})
APP_SOURCE = {
    'contracts': {'.json', '.txt'},
    'storage': {'.py', '.sql'},
    'podcast-processing': {'.py'},
    'wechat-acquisition': {'.py'},
}
WEB_SOURCE = {
    'src': {'.js', '.jsx', '.css'},
    'public': {'.svg'},
}
# README screenshots (taken in test mode from the maintainer's running instance, 12-19).
DOCS_SOURCE = {'screenshots': {'.jpg'}}
PLUGIN_README = Path('app/wechat-acquisition/README.release.md')
PLUGIN_DEST = PLUGIN_README.with_name('README.md')

# Match usable key-shaped strings and headers without embedding examples resembling credentials.
SENSITIVE = {
    'owner e-mail': re.compile(rb'\b[a-z0-9._%+-]*(?:yijia[._-]?mu|mu[._-]?yijia|yijia)[a-z0-9._%+-]*@[a-z0-9.-]+\.[a-z]{2,}\b', re.I),
    'API token': re.compile(rb'(?<![A-Za-z0-9_])(?:sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{30,}|gh[a-z]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})'),
    'private key header': re.compile(rb'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----'),
    'Anaconda machine path': re.compile(rb'/opt/' rb'anaconda3'),
}
USER_PATH = re.compile(rb'/Users' rb'/')
EXAMPLE_PATH = re.compile(rb'/Users' rb'/example(?=/|[\s\x22\x27]|$)')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def allowed_paths():
    paths = {Path(p) for p in ROOT_FILES | EXACT_FILES}
    tracked = git('ls-files', '-z').decode().split('\0')
    for path in map(Path, filter(None, tracked)):
        parts = path.parts
        if len(parts) == 2:
            folder, name = parts
            if (folder == 'app' and path.suffix == '.py'
                    or folder == 'tests' and name.startswith('test_') and path.suffix == '.py'
                    or folder == 'web' and (name.startswith('test_') and path.suffix in {'.mjs', '.cjs'}
                                           or name.startswith('vite.config.'))):
                paths.add(path)
        elif len(parts) == 3:
            kinds = APP_SOURCE if parts[0] == 'app' else WEB_SOURCE if parts[0] == 'web' else DOCS_SOURCE if parts[0] == 'docs' else {}
            if path.suffix in kinds.get(parts[1], ()):
                paths.add(path)
    return paths - EXCLUDED_FILES


def decisions(paths):
    print('| 路径 | 决定 |\n| --- | --- |')
    for parent in (Path('.'), Path('web')):
        selected = {path.relative_to(parent).parts[0] for path in paths if path.is_relative_to(parent)}
        for name in sorted(selected | {path.name for path in (ROOT / parent).iterdir()}):
            path = parent / name
            descendants = sum(p != path and p.is_relative_to(path) for p in paths)
            verdict = ('纳入（允许列表中的 %d 个文件）' % descendants if descendants
                       else '纳入' if name in selected else '排除')
            print(f'| `{path.as_posix()}` | {verdict} |')


def copy_allowed(stage, paths):
    for path in sorted(paths):
        source = ROOT / path
        if any((ROOT / part).is_symlink() for part in (path, *path.parents)):
            raise ValueError(f'允许列表包含符号链接 {path}')
        mode = source.lstat().st_mode
        if not stat.S_ISREG(mode):
            raise ValueError(f'允许列表包含非常规文件 {path}')
        destination = stage / (PLUGIN_DEST if path == PLUGIN_README else path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def scan(stage, owner_emails=()):
    hashes, violations = {}, []
    for path in sorted(stage.rglob('*')):
        relative = path.relative_to(stage)
        info = path.lstat()
        if path.is_symlink():
            violations.append(f'{relative} · 符号链接')
        elif path.is_dir():
            continue
        elif not stat.S_ISREG(info.st_mode):
            violations.append(f'{relative} · 非常规文件')
        elif info.st_size > MAX_BYTES:
            violations.append(f'{relative} · 超过 5 MB')
        else:
            data = path.read_bytes()
            # Scan all exported bytes, including text masquerading under a binary extension.
            only_paths = EXAMPLE_PATH.sub(b'', data) if path.name.startswith('test_') else data
            if USER_PATH.search(only_paths):
                violations.append(f'{relative} · macOS 用户绝对路径')
            if any(email.lower() in data.lower() for email in owner_emails):
                violations.append(f'{relative} · Git 身份中的邮件地址')
            violations.extend(f'{relative} · {name}' for name, expr in SENSITIVE.items() if expr.search(data))
            hashes[relative.as_posix()] = hashlib.sha256(data).hexdigest()
    if violations:
        raise ValueError('导出检查失败\n' + '\n'.join(violations))
    return hashes


def export(out):
    if out.is_symlink():
        raise ValueError('输出目录不能是符号链接')
    out = out.resolve()
    if {'private-data', '.git'}.intersection(out.parts):
        raise ValueError('输出目录不能位于数据目录或 Git 元数据内')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError('输出目录必须为空')
    paths = allowed_paths()
    decisions(paths)
    source_commit = git('rev-parse', 'HEAD').decode().strip()
    configured_email = subprocess.run(
        ['git', 'config', '--get', 'user.email'], cwd=ROOT, capture_output=True,
    ).stdout.strip()
    owner_emails = {email for email in (configured_email, git('show', '-s', '--format=%ae', source_commit).strip()) if b'@' in email}
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.release-stage-', dir=out.parent) as temp:
        stage = Path(temp) / 'tree'
        stage.mkdir(mode=0o755)
        copy_allowed(stage, paths)
        hashes = scan(stage, owner_emails)
        manifest = 'Source commit: ' + source_commit + '\n' + '\n'.join(
            f'{digest}  {path}' for path, digest in hashes.items()
        ) + '\n'
        (stage / 'scripts' / 'RELEASE_MANIFEST.txt').write_text(manifest, encoding='utf-8')
        stage.rename(out)  # Atomic, and refuses a non-empty destination created during copying.
    print(f'导出检查通过，共 {len(hashes) + 1} 个文件（含清单）。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    try:
        export(parser.parse_args().out)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'导出失败：{exc}\n')


if __name__ == '__main__':
    main()

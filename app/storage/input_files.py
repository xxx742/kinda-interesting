"""Read approved source paths without following directory or file symlinks."""

import fnmatch
import hashlib
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path

SECRET_TERMS = ("credential", "token", "auth", "secret")
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


@contextmanager
def directory(path):
    fd = os.open("/", DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def absolute(path):
    # Reject parent traversal before opening anything, including output paths.
    path = Path(path).absolute()
    if ".." in path.parts:
        raise ValueError("Parent traversal in paths is refused")
    return path


def secret_name(name):
    name = name.casefold()
    return (any(word in name for word in SECRET_TERMS)
            or name in {".env", ".netrc", ".npmrc", ".pypirc", "id_ed25519", "id_rsa"}
            or name.startswith(".env.") or name.endswith((".key", ".pem", ".p12", ".pfx")))


def matches(path, pattern):
    actual, expected = Path(path).parts, Path(pattern).parts
    return len(actual) == len(expected) and all(fnmatch.fnmatchcase(a, e) for a, e in zip(actual, expected))


class Inputs:
    def __init__(self, root):
        self.root = root
        self.files = set()
        self.secrets = set()
        self.symlinks = set()
        self.reads = {}
        self.file_errors = {}
        with directory(root) as fd:
            self.inventory(fd, Path())

    def inventory(self, fd, parent):
        with os.scandir(fd) as entries:
            for entry in entries:
                path = parent / entry.name
                if secret_name(entry.name):
                    self.secrets.add(str(path))
                elif entry.is_symlink():
                    self.symlinks.add(str(path))
                elif entry.is_dir(follow_symlinks=False):
                    try:
                        child = os.open(entry.name, DIRECTORY, dir_fd=fd)
                    except OSError:
                        self.file_errors[str(path)] = "unreadable_directory"
                        continue
                    try:
                        self.inventory(child, path)
                    finally:
                        os.close(child)
                elif entry.is_file(follow_symlinks=False):
                    self.files.add(str(path))

    def paths(self, pattern):
        return sorted(name for name in self.files if matches(name, pattern))

    def read(self, name):
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("unsafe_reference")
        if any(secret_name(part) for part in path.parts):
            raise ValueError("secret_name")
        if any(str(parent) in self.symlinks for parent in (path, *path.parents)):
            raise ValueError("symlink")
        if str(path) not in self.files:
            raise ValueError("missing_file")
        with directory(self.root / path.parent) as parent:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, "rb") as stream:
                before = os.fstat(stream.fileno())
                if not stat.S_ISREG(before.st_mode):
                    raise ValueError("not_regular_file")
                data = stream.read()
                after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_size, after.st_mtime_ns, after.st_ctime_ns
        ):
            raise ValueError("source_changed")
        signature = (len(data), digest(data))
        if self.reads.setdefault(name, signature) != signature:
            raise ValueError("source_changed")
        return data


def write_outputs(out, image, render_report):
    """Use only the two requested files, with no SQLite journal or scratch file."""
    import fcntl

    report_name = out.name + ".report.json"
    with directory(out.parent) as parent:
        files = []
        try:
            for name in (out.name, report_name):
                try:
                    current = os.stat(name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(current.st_mode) or current.st_nlink != 1:
                    raise ValueError("Output must be a regular, singly linked file")
            for name in (out.name, report_name):
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                             0o600, dir_fd=parent)
                files.append(os.fdopen(fd, "wb"))
                result = os.fstat(fd)
                if not stat.S_ISREG(result.st_mode) or result.st_nlink != 1:
                    raise ValueError("Output must be a regular, singly linked file")
            fcntl.flock(files[0], fcntl.LOCK_EX)
            database, report_file = files
            database.write(image)
            database.truncate()
            database.flush()
            os.fsync(database.fileno())

            report = render_report()
            report_file.write(report.encode())
            report_file.truncate()
            report_file.flush()
            os.fsync(report_file.fileno())
            return report
        finally:
            for stream in reversed(files):
                stream.close()

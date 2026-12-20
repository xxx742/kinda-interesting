"""A Mac vnode change fence for the files in the live mirror.

Directory events detect renames, additions and removals. File events also detect
in-place writes, including edits that preserve the directory timestamp. When a
watch cannot be installed, callers must take a fresh inventory on every check.
"""

import os
import select
import threading

from .input_files import directory


class Inventory:
    def __init__(self):
        self.lock = threading.Lock()
        self.root = None
        self.queue = None
        self.fds = []
        self.value = None

    def close(self):
        if self.queue is not None:
            self.queue.close()
        for fd in self.fds:
            os.close(fd)
        self.queue, self.fds, self.value = None, [], None

    def changed(self):
        return bool(self.queue.control(None, 1, 0))

    def watch(self, folders, files):
        self.queue = select.kqueue()
        flags = (select.KQ_NOTE_WRITE | select.KQ_NOTE_EXTEND | select.KQ_NOTE_ATTRIB
                 | select.KQ_NOTE_LINK | select.KQ_NOTE_RENAME | select.KQ_NOTE_DELETE
                 | select.KQ_NOTE_REVOKE)
        for folder in folders:
            with directory(folder) as fd:
                self.fds.append(os.dup(fd))
        for file in files:
            flag = getattr(os, 'O_EVTONLY', os.O_RDONLY)
            with directory(file.parent) as fd:
                self.fds.append(os.open(file.name, flag | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd))
        self.queue.control([select.kevent(fd, filter=select.KQ_FILTER_VNODE,
                                         flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR, fflags=flags)
                            for fd in self.fds], 0, 0)

    def get(self, root, scan):
        if not hasattr(select, 'kqueue'):
            return scan(root)[0]
        with self.lock:
            try:
                if root == self.root and self.queue is not None and not self.changed():
                    return self.value
            except OSError:
                pass
            self.close()
            self.root = root
            value, folders, files = scan(root)
            try:
                self.watch(folders, files)
                # Catch changes between the initial scan and opening the watch.
                latest, latest_folders, latest_files = scan(root)
                if (latest == value and folders == latest_folders and files == latest_files
                        and not self.changed()):
                    self.value = latest
                    return latest
                self.close()
                return latest
            except OSError:
                self.close()
                return scan(root)[0]


inventory = Inventory()

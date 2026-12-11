# Independent copy born from the author's private version on 11 Dec 2026; it diverges on purpose.
"""destinazione.py: the ONE safe way for the collector to write a file in a state location.

Every file the collector creates or appends to (the hook's JSONL, the SQLite database, the installer's
state sidecar, lock and backups) goes through `apri_destinazione`. The rules, all checked before a
byte is written or a mode is changed:

- the path is walked LEXICALLY, one component at a time, from `/`, with a directory descriptor per
  step (`openat` with O_NOFOLLOW, `fstat` on the descriptor): nothing is chosen by `realpath`;
- every directory on the way (also the ones reached through a symlink) is owned by us or root and not
  writable by group or others, unless it has the sticky bit (like /tmp);
- a symlink on the way is followed only if it is owned by us or root; it sits in a directory already
  validated, so nobody else can replace it. A symlink in a folder others can write to is refused with the
  folder (it fails the rule above); a symlink as the LAST folder or as the file is always refused;
- `..` is not accepted in the given path (it would be read differently by the OS and by us);
- the direct folder is a real directory owned by us and not writable by group or others at all;
- the file is opened relative to that folder's descriptor with O_NOFOLLOW, must be a regular file owned
  by us with exactly ONE hard link (a link planted to another file would be chmod-ed and written);
- the mode is tightened to 0600 through the descriptor, never through the path.

`apri_destinazione(..., con_percorso=True)` also returns the fully resolved path (no symlinks), the
one to hand to a library that opens by name (SQLite); the caller still compares inode and device of
what it opened with the descriptor.

Light on purpose (`os` and `stat` only): the hook has a 50 ms budget. Standard library only, Python 3.9.
Not covered: someone who already has our user id or root.
"""
from __future__ import annotations

import os
import stat

_MAX_LINK = 40
_DIR = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)


class DestinoNonSicuro(Exception):
    """The destination is a symlink, not a regular file, not ours, hard-linked or in an open folder."""


def _controlla(fd: int, nome: str, diretta: bool) -> None:
    st = os.fstat(fd)
    if not stat.S_ISDIR(st.st_mode):
        raise DestinoNonSicuro(f"{nome} is not a directory")
    if diretta:
        if st.st_uid != os.geteuid():
            raise DestinoNonSicuro(f"{nome} is a symlink, not a directory, or not owned by this user")
        if st.st_mode & 0o022:
            raise DestinoNonSicuro(f"{nome} is writable by group or others (mode "
                                   f"{oct(stat.S_IMODE(st.st_mode))}); use a folder only you can write to (chmod 700)")
        return
    if st.st_uid not in (os.geteuid(), 0):
        raise DestinoNonSicuro(f"{nome} (above the destination folder) is owned by another user")
    if st.st_mode & 0o022 and not st.st_mode & stat.S_ISVTX:
        raise DestinoNonSicuro(f"{nome} (above the destination folder) is writable by group or others "
                               "without the sticky bit")


def _cartella(d: str, crea: bool, stringi: bool):
    """Walks `d` and returns (descriptor of the final folder, resolved path). Raises DestinoNonSicuro."""
    if not os.path.isabs(d):
        d = os.path.join(os.getcwd(), d)
    parti = [c for c in d.split("/") if c and c != "."]
    if ".." in parti:
        raise DestinoNonSicuro(f"{d} contains '..': pass the real path of the folder")
    lavoro = [(c, i == len(parti) - 1) for i, c in enumerate(parti)][::-1]  # (name, is the last given name)
    cur = os.open("/", _DIR)
    reale: list[str] = []
    try:
        _controlla(cur, "/", False)
        seguiti = 0
        while lavoro:
            nome, finale = lavoro.pop()
            if nome == "..":  # only from a symlink target: the real parent, validated like the rest
                nuovo = os.open("..", _DIR | getattr(os, "O_NOFOLLOW", 0), dir_fd=cur)
                os.close(cur)
                cur = nuovo
                if reale:
                    reale.pop()
                _controlla(cur, "/" + "/".join(reale), False)
                continue
            try:
                st = os.lstat(nome, dir_fd=cur)
            except FileNotFoundError:
                if not crea:
                    raise
                os.mkdir(nome, 0o700, dir_fd=cur)
                st = os.lstat(nome, dir_fd=cur)
            if stat.S_ISLNK(st.st_mode):
                aqui = "/" + "/".join(reale + [nome])
                if finale:
                    raise DestinoNonSicuro(f"{aqui} is a symlink, not a directory, or not owned by this user")
                if st.st_uid not in (os.geteuid(), 0):
                    raise DestinoNonSicuro(f"{aqui} is a symlink owned by another user")
                seguiti += 1
                if seguiti > _MAX_LINK:
                    raise DestinoNonSicuro(f"too many symlinks in {d}")
                bersaglio = os.readlink(nome, dir_fd=cur)
                if bersaglio.startswith("/"):
                    os.close(cur)
                    cur = os.open("/", _DIR)
                    reale = []
                for c in reversed([c for c in bersaglio.split("/") if c and c != "."]):
                    lavoro.append((c, False))
                continue
            if not stat.S_ISDIR(st.st_mode):
                raise DestinoNonSicuro(f"{'/' + '/'.join(reale + [nome])} is not a directory")
            nuovo = os.open(nome, _DIR | getattr(os, "O_NOFOLLOW", 0), dir_fd=cur)
            os.close(cur)
            cur = nuovo
            reale.append(nome)
            ora = os.fstat(cur)
            if (ora.st_dev, ora.st_ino) != (st.st_dev, st.st_ino):
                raise DestinoNonSicuro(f"{'/' + '/'.join(reale)} changed while it was being checked")
            if lavoro:
                _controlla(cur, "/" + "/".join(reale), False)
        pieno = "/" + "/".join(reale)
        if stringi and os.fstat(cur).st_uid == os.geteuid() and os.fstat(cur).st_mode & 0o077:
            os.fchmod(cur, 0o700)  # the default state folder only, through its descriptor
        _controlla(cur, pieno, True)
        return cur, pieno
    except BaseException:
        os.close(cur)
        raise


def cartella_protetta(d, crea: bool = True, stringi: bool = False) -> None:
    """Checks the folder and everything above it (see the module docstring). `stringi=True` first
    tightens the folder itself to 0700 (only for the default state folder, which is ours); a folder the
    user chose is never chmod-ed, a loose one is refused."""
    fd, _ = _cartella(os.fspath(d), crea, stringi)
    os.close(fd)


def apri_destinazione(percorso, flag: int, stringi_cartella: bool = False, con_percorso: bool = False):
    """Opens `percorso` (flags as for `os.open`, O_CREAT allowed) after every check and returns the
    descriptor, already at mode 0600 (and the resolved path with `con_percorso`). Raises
    `DestinoNonSicuro`; a plain `OSError` from the open is also turned into it."""
    percorso = os.fspath(percorso)
    if not os.path.isabs(percorso):
        percorso = os.path.join(os.getcwd(), percorso)
    cartella, nome = os.path.split(percorso)
    if not nome or nome in (".", ".."):
        raise DestinoNonSicuro(f"{percorso} is not a file path")
    tronca = bool(flag & os.O_TRUNC)  # never at open time: the checks come first
    flag &= ~os.O_TRUNC
    try:
        dfd, reale = _cartella(cartella, bool(flag & os.O_CREAT), stringi_cartella)
    except OSError as e:
        if isinstance(e, DestinoNonSicuro):
            raise
        raise DestinoNonSicuro(f"{cartella} cannot be checked safely ({e.strerror})") from e
    try:
        try:
            fd = os.open(nome, flag | getattr(os, "O_NOFOLLOW", 0), 0o600, dir_fd=dfd)
        except OSError as e:
            raise DestinoNonSicuro(f"{percorso} cannot be opened safely ({e.strerror}); a symlink is refused") from e
    finally:
        os.close(dfd)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid():
            raise DestinoNonSicuro(f"{percorso} is not a regular file owned by this user")
        if st.st_nlink > 1:  # a link planted to another file: chmod and writes would reach it
            raise DestinoNonSicuro(f"{percorso} has {st.st_nlink} hard links; refusing to touch a file "
                                   "that is also reachable under another name")
        if st.st_mode & 0o077:
            os.fchmod(fd, 0o600)
        if tronca:
            os.ftruncate(fd, 0)
    except BaseException:
        os.close(fd)
        raise
    return (fd, os.path.join(reale, nome)) if con_percorso else fd

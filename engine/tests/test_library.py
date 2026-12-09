"""Stored paths, names and atomic placement (SPEC §1.8.8). Fakes only; no model, no GPU."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from voxpop_engine import config
from voxpop_engine import library as lib_mod
from voxpop_engine.library import (LIBRARY_FOLDERS, Library, check_name, check_rel, folder_name,
                                   is_legal_name, is_part_file, parse_stored, short_id, slugify)

PID, CID, TID = "p_3f9a0c2b7d14e865", "c_0123456789abcdef", "t_3f9a0c2b7d14e865"


def write_bytes(path: Path, data: bytes = b"fLaC fake") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def parts(directory: Path) -> list[str]:
    return [p.name for p in directory.iterdir() if p.name.endswith(".part")]


# -- slugs and names --------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "expected"), [
    ("Heavy Oak Door", "heavy-oak-door"),
    ("  rain -- on a TIN roof!!  ", "rain-on-a-tin-roof"),
    ("Café crème, déjà vu", "cafe-creme-deja-vu"),
    ("snake_case_name", "snake-case-name"),
    ("", "untitled"), ("???", "untitled"), ("日本語", "untitled"),
])
def test_slugify(text: str, expected: str) -> None:
    assert slugify(text) == expected


def test_slugify_limits() -> None:
    long = slugify("word " * 40)
    assert len(long) <= 40 and not long.endswith("-")
    assert slugify("x" * 100) == "x" * 40
    assert slugify("") == "untitled"
    assert slugify("", max_len=4) == "unti"
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            slugify("a", bad)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        slugify(None)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", [
    "a.flac", "Chapter 1.flac", "t_3f9a0c2b7d14e865.flac", "x-2.codes.npy", "a b", ".hidden",
    "CONSOLE.txt", "nul_x", "COM10.txt",
])
def test_legal_names(name: str) -> None:
    assert check_name(name) == name


@pytest.mark.parametrize("name", [
    "", ".", "..", "a<b", "a>b", "a:b", 'a"b', "a/b", "a\\b", "a|b", "a?b", "a*b", "a\x00b",
    "a\nb", "a\x7fb", "trail.", "trail ", "CON", "con", "NUL.txt", "Aux.tar.gz", "COM1", "lpt9.x",
    "COM\u00b9", "CONIN$", "x" * 256, "e\u0301.txt",
])
def test_illegal_names(name: str) -> None:
    assert not is_legal_name(name)
    with pytest.raises(ValueError):
        check_name(name)


def test_check_name_non_string() -> None:
    with pytest.raises(ValueError):
        check_name(None)  # type: ignore[arg-type]


def test_ids_and_folder_names() -> None:
    assert short_id(PID) == "3f9a0c"
    assert folder_name("The Long Quiet", PID) == "the-long-quiet_3f9a0c"
    assert folder_name("", PID) == "untitled_3f9a0c"
    for bad in ("", "3f9a0c", "p_xyz", "P_3f9a0c", "p_3f9a", None, "../x"):
        with pytest.raises(ValueError):
            short_id(bad)  # type: ignore[arg-type]
    assert is_legal_name(folder_name("CON", PID))


# -- stored paths -----------------------------------------------------------------------------

def test_parse_stored_ok() -> None:
    rel = "Projects/the-long-quiet_3f9a0c/takes/t_3f9a0c2b7d14e865.flac"
    assert parse_stored("library:" + rel) == ("library", rel)
    assert parse_stored("work:takes/a/b/c.flac") == ("work", "takes/a/b/c.flac")


@pytest.mark.parametrize("stored", [
    "", "x", "library:", "library", "work:", "other:a/b", "Library:a", "/abs/a.flac",
    "C:\\x\\a.flac", "C:/x/a.flac", "library:/abs", "library:C:/x", "library:a/../b",
    "library:..", "library:a/./b", "library:./a", "library:a//b", "library:a/", "library:a\\b",
    "library:a/b\x00", "library:a/CON", "library:a/b.", "library:" + "a/" * 101 + "b",
    "library:e\u0301/x", None, 5,
])
def test_parse_stored_refuses(stored: object) -> None:
    with pytest.raises(ValueError):
        parse_stored(stored)  # type: ignore[arg-type]


def test_rel_length_limit() -> None:
    ok = "a" * 99 + "/" + "b" * 100  # exactly 200
    assert check_rel(ok) == ok
    with pytest.raises(ValueError):
        check_rel(ok + "c")


def test_resolve(library: Library, paths: config.Paths) -> None:
    got = library.resolve("library:Projects/x_000000/takes/a.flac")
    assert got == paths.library_root / "Projects" / "x_000000" / "takes" / "a.flac"
    assert library.resolve("work:takes/a.flac") == paths.work_dir / "takes" / "a.flac"
    assert library.root_dir("work") == paths.work_dir
    with pytest.raises(ValueError):
        library.root_dir("home")


def test_resolve_refuses_symlink_escape(library: Library, paths: config.Paths,
                                        tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        os.symlink(outside, paths.library_root / "Projects" / "evil", target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not available")
    with pytest.raises(ValueError):
        library.resolve("library:Projects/evil/a.flac")
    with pytest.raises(ValueError):
        library.store_file(write_bytes(tmp_path / "s.flac"), "library:Projects/evil", "a.flac")
    assert list(outside.iterdir()) == []


def test_to_stored_round_trip(library: Library, paths: config.Paths) -> None:
    for stored in ("library:Projects/a_000000/takes/t.flac", "work:takes/p/c/t.flac"):
        assert library.to_stored(library.resolve(stored)) == stored


def test_to_stored_refuses(library: Library, paths: config.Paths, tmp_path: Path) -> None:
    for bad in (tmp_path / "x.flac", "relative/x.flac", paths.library_root / "a:b",
                paths.library_root / ("z" * 201)):
        with pytest.raises(ValueError):
            library.to_stored(bad)
    with pytest.raises(ValueError):
        library.to_stored(paths.library_root)  # the root itself has no relative path


# -- layout -----------------------------------------------------------------------------------

def test_ensure_dirs(paths: config.Paths) -> None:
    import shutil
    shutil.rmtree(paths.library_root)
    shutil.rmtree(paths.work_dir, ignore_errors=True)
    Library(paths).ensure_dirs()
    assert LIBRARY_FOLDERS == ("Projects", "Voices", "Recordings", "Lab", "Exports", "Backups")
    for name in LIBRARY_FOLDERS:
        assert (paths.library_root / name).is_dir()
    assert paths.work_dir.is_dir()
    Library(paths).ensure_dirs()  # idempotent


def test_layout_helpers() -> None:
    assert Library.project_dir("The Long Quiet", PID) == "Projects/the-long-quiet_3f9a0c"
    assert Library.voice_dir("Anna", "v_aabbccddeeff0011") == "Voices/anna_aabbcc"
    assert Library.work_take(PID, CID, TID) == f"work:takes/{PID}/{CID}/{TID}.flac"
    assert Library.work_nq(PID, CID, "n_00112233445566") == f"work:nq/{PID}/{CID}/n_00112233445566.json"
    assert Library.work_master(PID, CID, "m_00112233445566").startswith("work:masters/")
    assert Library.work_lab("r_001122334455", "k_001122334455") == "work:lab/r_001122334455/k_001122334455.flac"
    assert (Library.work_quarantine("20261208-101500Z", "takes/x.flac")
            == "work:_quarantine/20261208-101500Z/takes/x.flac")
    for call in (lambda: Library.work_take("../x", CID, TID),
                 lambda: Library.work_take(PID, CID, "t_zz"),
                 lambda: Library.work_quarantine("2026", "a"),
                 lambda: Library.work_quarantine("20261208-101500Z", "../a")):
        with pytest.raises(ValueError):
            call()


# -- unique_path ------------------------------------------------------------------------------

def test_unique_path(tmp_path: Path) -> None:
    assert Library.unique_path(tmp_path, "a.flac") == tmp_path / "a.flac"
    write_bytes(tmp_path / "a.flac")
    assert Library.unique_path(tmp_path, "a.flac") == tmp_path / "a-2.flac"
    write_bytes(tmp_path / "a-2.flac")
    assert Library.unique_path(tmp_path, "a.flac") == tmp_path / "a-3.flac"
    write_bytes(tmp_path / "t.codes.npy")
    assert Library.unique_path(tmp_path, "t.codes.npy") == tmp_path / "t-2.codes.npy"
    write_bytes(tmp_path / "noext")
    assert Library.unique_path(tmp_path, "noext") == tmp_path / "noext-2"


@pytest.mark.parametrize("name", ["", "a/b", "a\\b", "..", "CON", "bad."])
def test_unique_path_rejects(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError):
        Library.unique_path(tmp_path, name)


def test_unique_path_keeps_length(tmp_path: Path) -> None:
    name = "x" * 46 + ".flac"  # 51
    write_bytes(tmp_path / name)
    got = Library.unique_path(tmp_path, name, max_name_len=51)
    assert got.name == "x" * 44 + "-2.flac" and len(got.name) == 51
    with pytest.raises(ValueError):
        Library.unique_path(tmp_path, name, max_name_len=50)


def test_unique_path_gives_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_bytes(tmp_path / "a.flac")
    monkeypatch.setattr(lib_mod, "_MAX_UNIQUE_ATTEMPTS", 3)
    for n in (2, 3, 4):
        write_bytes(tmp_path / f"a-{n}.flac")
    with pytest.raises(FileExistsError):
        Library.unique_path(tmp_path, "a.flac")


# -- placement --------------------------------------------------------------------------------

def test_store_file(library: Library, paths: config.Paths, tmp_path: Path) -> None:
    src = write_bytes(tmp_path / "w.flac", b"fLaC" + bytes(range(256)) * 32)
    stored = library.store_file(src, "library:Projects/a_000000/takes", "t_1.flac")
    assert stored == "library:Projects/a_000000/takes/t_1.flac"
    dest = library.resolve(stored)
    assert dest.read_bytes() == src.read_bytes() and src.exists()
    assert parts(dest.parent) == []


def test_store_file_never_overwrites(library: Library, tmp_path: Path) -> None:
    folder = "library:Projects/a_000000"
    first = write_bytes(tmp_path / "1.flac", b"one")
    second = write_bytes(tmp_path / "2.flac", b"two")
    s1 = library.store_file(first, folder, "t.flac")
    s2 = library.store_file(second, folder, "t.flac")
    s3 = library.store_file(second, folder, "t.flac")
    assert (s1, s2, s3) == (f"{folder}/t.flac", f"{folder}/t-2.flac", f"{folder}/t-3.flac")
    assert library.resolve(s1).read_bytes() == b"one"
    assert library.resolve(s2).read_bytes() == b"two"
    assert parts(library.resolve(folder)) == []


def test_store_file_checks(library: Library, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        library.store_file(tmp_path / "nope", "library:Exports", "a.flac")
    src = write_bytes(tmp_path / "s.flac")
    for folder, name in (("library:Exports", "a/b.flac"), ("library:Exports", "CON.flac"),
                         ("elsewhere:Exports", "a.flac"), ("library:../x", "a.flac"),
                         ("library:Exports", "x" * 200)):
        with pytest.raises(ValueError):
            library.store_file(src, folder, name)
    assert parts(library.resolve("library:Exports")) == []


def test_store_file_long_names_stay_in_200(library: Library, tmp_path: Path) -> None:
    src = write_bytes(tmp_path / "s.flac")
    folder = "library:Exports"  # 'Exports' + '/' = 8 of 200 (the prefix is not counted)
    room = 200 - len("Exports") - 1
    name = "y" * (room - 5) + ".flac"
    first = library.store_file(src, folder, name)
    second = library.store_file(src, folder, name)
    assert first.endswith(name) and second != first
    assert len(parse_stored(second)[1]) <= 200


def test_failed_write_leaves_no_part(library: Library) -> None:
    def boom(part: Path) -> None:
        part.write_bytes(b"half")
        raise RuntimeError("disk full")

    with pytest.raises(RuntimeError):
        library.place("library:Exports", "a.flac", boom)
    directory = library.resolve("library:Exports")
    assert list(directory.iterdir()) == []


def test_place_part_name_and_race(library: Library, monkeypatch: pytest.MonkeyPatch) -> None:
    """The write goes to <name>.<8 hex>.part; a file that appears meanwhile is not replaced."""
    directory = library.resolve("library:Exports")
    seen: list[str] = []

    def write(part: Path) -> None:
        seen.append(part.name)
        part.write_bytes(b"new")
        (directory / "a.flac").write_bytes(b"rival")  # another writer wins the name

    stored = library.place("library:Exports", "a.flac", write)
    assert is_part_file(seen[0]) and seen[0].startswith("a.flac.")
    assert stored.endswith("a-2.flac")
    assert (directory / "a.flac").read_bytes() == b"rival"
    assert (directory / "a-2.flac").read_bytes() == b"new"
    assert parts(directory) == []


def test_place_without_hard_links(library: Library, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_link(*_a: object, **_k: object) -> None:
        raise OSError("no hard links here")

    monkeypatch.setattr(os, "link", no_link)
    stored = library.place("library:Exports", "a.flac", lambda p: p.write_bytes(b"x"))
    again = library.place("library:Exports", "a.flac", lambda p: p.write_bytes(b"y"))
    assert stored.endswith("/a.flac") and again.endswith("/a-2.flac")
    assert parts(library.resolve("library:Exports")) == []


def test_place_syncs_file_and_folder(library: Library, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (calls.append("sync"), real(fd))[1])
    library.place("work:takes/x", "a.flac", lambda p: p.write_bytes(b"x"))
    assert len(calls) == 2  # the file, then the folder


def test_is_part_file() -> None:
    assert is_part_file("a.flac.0123abcd.part")
    assert not is_part_file("a.flac.part") and not is_part_file("a.flac")


def test_to_windows() -> None:
    assert Library.to_windows("/mnt/c/Users/x/a.flac") == "C:\\Users\\x\\a.flac"
    assert Library.to_windows("/home/x/a.flac") is None


def test_atomic_writes_on_drvfs(windows_temp_dir: Path, tmp_path: Path) -> None:
    paths = config.Paths(app_home=tmp_path / "home", library_root=windows_temp_dir)
    library = Library(paths)
    library.ensure_dirs()
    src = write_bytes(tmp_path / "w.flac", b"fLaC" + bytes(range(256)) * 64)
    first = library.store_file(src, "library:Projects/a_000000", "t.flac")
    second = library.store_file(src, "library:Projects/a_000000", "t.flac")
    assert second.endswith("t-2.flac")
    assert library.resolve(first).read_bytes() == src.read_bytes()
    assert Library.to_windows(library.resolve(first)).endswith("t.flac")  # type: ignore[union-attr]
    assert parts(library.resolve("library:Projects/a_000000")) == []

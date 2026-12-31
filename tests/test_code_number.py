"""The code number in the report of the self-test: the same code has the same one on every PC."""

from pathlib import Path

from morph.self_checks import self_test


def test_the_order_in_which_a_system_lists_the_files_does_not_matter(tmp_path, monkeypatch):
    """On Windows the same version had another number than on Linux: the files called __init__.py
    came in another order."""
    for folder in ("a", "b", "web"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "__init__.py").write_text(f"# {folder}\n")
    here, lists = self_test.code_id(tmp_path), Path.rglob
    monkeypatch.setattr(Path, "rglob", lambda *a: reversed(sorted(lists(*a))))
    there = self_test.code_id(tmp_path)
    monkeypatch.setattr(Path, "rglob", lambda *a: sorted(lists(*a)))
    assert here == there == self_test.code_id(tmp_path)


def test_a_file_that_moved_is_another_code(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.py").write_text("one\n")
    before = self_test.code_id(tmp_path)
    (tmp_path / "a" / "x.py").rename(tmp_path / "x.py")
    assert self_test.code_id(tmp_path) != before

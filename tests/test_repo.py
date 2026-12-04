import subprocess

import pytest

from factory.repo import Repo, RepoError, added_lines, patch_paths


@pytest.fixture
def repo(tmp_path):
    src = tmp_path / "origin"
    (src / "src/click").mkdir(parents=True)
    (src / "src/click/a.py").write_text("x = 1\ny = 1\n")
    (src / "README.md").write_text("hi\n")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    for cmd in (["init", "-q"], ["add", "."], ["commit", "-qm", "base"]):
        subprocess.run([*git, *cmd], cwd=src, check=True)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
    ).stdout.strip()
    return Repo.clone(str(src), sha, tmp_path / "work")


def test_clone_is_at_commit(repo):
    assert repo.head() == repo.commit


def test_edit_and_patch_round_trip(repo):
    repo.edit("src/click/a.py", "x = 1", "x = 2")
    repo.edit("src/click/new.py", "", "z = 3\n")
    (repo.path / "README.md").write_text("changed\n")
    patch = repo.make_patch()
    assert patch_paths(patch) == {"src/click/a.py", "src/click/new.py"}
    assert added_lines(patch) == ["x = 2", "z = 3"]
    repo.apply(patch)
    assert (repo.path / "src/click/new.py").read_text() == "z = 3\n"
    assert (repo.path / "README.md").read_text() == "hi\n"


@pytest.mark.parametrize(
    "args",
    [
        ("src/click/a.py", "= 1", "= 2"),
        ("src/click/a.py", "missing", ""),
        ("src/click/none.py", "x", "y"),
        ("src/click/a.py", "", "clobber"),
        ("README.md", "hi", "yo"),
        ("src/click/../../README.md", "hi", "yo"),
        ("src/click_evil/a.py", "", "x"),
        ("/etc/hosts", "localhost", "x"),
    ],
)
def test_bad_edits(repo, args):
    with pytest.raises(RepoError):
        repo.edit(*args)


def test_edit_through_symlink_is_rejected(repo):
    (repo.path / "src/click/link.py").symlink_to(repo.path / "README.md")
    with pytest.raises(RepoError):
        repo.edit("src/click/link.py", "hi", "yo")


def test_apply_check_rejects_bad_patch(repo):
    repo.edit("src/click/a.py", "x = 1", "x = 2")
    patch = repo.make_patch().replace("-x = 1", "-x = 9")
    with pytest.raises(RepoError):
        repo.apply_check(patch)


def test_reset_removes_everything(repo):
    repo.edit("src/click/new.py", "", "z\n")
    repo.make_patch()
    repo.reset()
    assert not (repo.path / "src/click/new.py").exists()

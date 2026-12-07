import unittest

from devwatch_collector import gitinfo

from helpers import TempHomeCase, git


class NormalizeRemoteTest(unittest.TestCase):
    def test_forms(self):
        cases = {
            "git@github.com:Owner/Repo.git": "github.com/Owner/Repo",
            "https://github.com/owner/repo.git": "github.com/owner/repo",
            "https://github.com/owner/repo/": "github.com/owner/repo",
            "https://user:ghp_token@GitHub.com/owner/repo.git": "github.com/owner/repo",
            "ssh://git@gitlab.example.com:2222/group/sub/repo.git": "gitlab.example.com/group/sub/repo",
            "git://host.xz/path/repo": "host.xz/path/repo",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(gitinfo.normalize_remote(url), expected)

    def test_local_path_remote(self):
        self.assertIsNone(gitinfo.normalize_remote("/srv/git/repo.git"))
        self.assertIsNone(gitinfo.normalize_remote(""))


class IdentifyTest(TempHomeCase):
    def test_remote_repo(self):
        repo = self.make_repo(remote="git@github.com:me/demo.git")
        (repo / "sub").mkdir()
        info = gitinfo.identify(str(repo / "sub"), "m_1")
        self.assertEqual(info["key"], "github.com/me/demo")
        self.assertEqual(info["name"], "demo")
        self.assertEqual(info["root"], str(repo))
        self.assertFalse(info["is_worktree"])
        self.assertIsNone(info["worktree_path"])

    def test_no_remote_uses_root_commit(self):
        repo = self.make_repo()
        root_sha = git(repo, "rev-list", "--max-parents=0", "HEAD").strip()
        info = gitinfo.identify(str(repo), "m_1")
        self.assertEqual(info["key"], "git-root:" + root_sha)
        self.assertEqual(info["name"], "demo")

    def test_empty_repo(self):
        repo = self.make_repo(commit=False)
        info = gitinfo.identify(str(repo), "m_1")
        self.assertEqual(info["key"], "path:m_1:" + str(repo))

    def test_not_a_repo(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        info = gitinfo.identify(str(plain), "m_1")
        self.assertEqual(info["key"], "path:m_1:" + str(plain))
        self.assertIsNone(info["root"])

    def test_worktree_is_same_project(self):
        repo = self.make_repo(remote="https://github.com/me/demo.git")
        wt = self.tmp / "demo-feature"
        git(repo, "worktree", "add", "-q", "-b", "feature", str(wt))
        info = gitinfo.identify(str(wt), "m_1")
        self.assertEqual(info["key"], "github.com/me/demo")
        self.assertTrue(info["is_worktree"])
        self.assertEqual(info["worktree_path"], str(wt))
        self.assertEqual(gitinfo.snapshot(str(wt))["branch"], "feature")

    def test_worktree_without_remote_matches_main(self):
        repo = self.make_repo()
        wt = self.tmp / "demo-wt"
        git(repo, "worktree", "add", "-q", "-b", "wt", str(wt))
        self.assertEqual(gitinfo.identify(str(wt), "m_1")["key"],
                         gitinfo.identify(str(repo), "m_1")["key"])


class SnapshotTest(TempHomeCase):
    def test_clean(self):
        repo = self.make_repo()
        snap = gitinfo.snapshot(str(repo))
        self.assertEqual(snap["branch"], "main")
        self.assertEqual(snap["changed_files"], 0)
        self.assertEqual(snap["last_commit"]["subject"], "Initial commit")
        self.assertEqual(len(snap["last_commit"]["sha"]), 40)
        self.assertIsNone(snap["ahead"])  # no upstream

    def test_changes(self):
        repo = self.make_repo()
        (repo / "README.md").write_text("changed\n")
        (repo / "new.txt").write_text("x")
        (repo / "staged.txt").write_text("y")
        git(repo, "add", "staged.txt")
        snap = gitinfo.snapshot(str(repo))
        self.assertEqual(snap["staged"], 1)
        self.assertEqual(snap["unstaged"], 1)
        self.assertEqual(snap["untracked"], 1)
        self.assertEqual(snap["changed_files"], 3)

    def test_detached(self):
        repo = self.make_repo()
        git(repo, "checkout", "-q", "--detach")
        snap = gitinfo.snapshot(str(repo))
        self.assertTrue(snap["detached"])
        self.assertIsNone(snap["branch"])

    def test_empty_repo(self):
        repo = self.make_repo(commit=False)
        snap = gitinfo.snapshot(str(repo))
        self.assertIsNone(snap["last_commit"])

    def test_not_a_repo(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assertIsNone(gitinfo.snapshot(str(plain)))


if __name__ == "__main__":
    unittest.main()

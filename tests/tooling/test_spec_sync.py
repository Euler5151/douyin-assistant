"""规格与进度同步工具测试（状态即目录）。"""

from __future__ import annotations

from pathlib import Path

from scripts.spec_sync import build_index, main, scan


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_project(root: Path) -> None:
    """最小合规项目：历史规格无计划，implemented 下有一份规格与计划。"""
    write(root / "spec" / "implemented" / "001-legacy.md", "# Spec 001：历史规格\n")
    write(root / "spec" / "implemented" / "003-ui.md", "# Spec 003：界面\n")
    write(
        root / "spec" / "implemented" / "003-ui.plan.md",
        "# Spec 003 实施计划\n\n- [x] 第一阶段\n- [ ] 第二阶段\n",
    )


class TestScan:
    def test_status_comes_from_directory(self, tmp_path):
        make_project(tmp_path)
        specs, problems = scan(tmp_path)
        assert problems == []
        assert specs[3].status == "implemented"
        assert specs[3].plan_path.name == "003-ui.plan.md"
        assert (specs[3].done, specs[3].total) == (1, 2)

    def test_moving_both_files_changes_status(self, tmp_path):
        make_project(tmp_path)
        for name in ("003-ui.md", "003-ui.plan.md"):
            src = tmp_path / "spec" / "implemented" / name
            dst = tmp_path / "spec" / "developing" / name
            write(dst, src.read_text(encoding="utf-8"))
            src.unlink()
        specs, problems = scan(tmp_path)
        assert problems == []
        assert specs[3].status == "developing"

    def test_spec_and_plan_in_different_dirs_reported(self, tmp_path):
        make_project(tmp_path)
        src = tmp_path / "spec" / "implemented" / "003-ui.md"
        dst = tmp_path / "spec" / "developing" / "003-ui.md"
        write(dst, src.read_text(encoding="utf-8"))
        src.unlink()
        _, problems = scan(tmp_path)
        assert any("同一状态目录" in problem for problem in problems)

    def test_spec_at_root_reported(self, tmp_path):
        make_project(tmp_path)
        write(tmp_path / "spec" / "004-new.md", "# Spec 004：新功能\n")
        _, problems = scan(tmp_path)
        assert any("状态目录" in problem for problem in problems)

    def test_unknown_state_dir_reported(self, tmp_path):
        make_project(tmp_path)
        write(tmp_path / "spec" / "doing" / "005-x.md", "# Spec 005\n")
        _, problems = scan(tmp_path)
        assert any("非法状态目录" in problem for problem in problems)

    def test_new_spec_without_plan_reported(self, tmp_path):
        make_project(tmp_path)
        write(tmp_path / "spec" / "planned" / "004-new.md", "# Spec 004：新功能\n")
        _, problems = scan(tmp_path)
        assert any("缺少计划" in problem for problem in problems)

    def test_plan_without_spec_reported(self, tmp_path):
        make_project(tmp_path)
        write(tmp_path / "spec" / "developing" / "009-orphan.plan.md", "# 计划\n")
        _, problems = scan(tmp_path)
        assert any("没有对应规格" in problem for problem in problems)

    def test_duplicate_number_reported(self, tmp_path):
        make_project(tmp_path)
        write(tmp_path / "spec" / "planned" / "003-other.md", "# Spec 003：重复\n")
        _, problems = scan(tmp_path)
        assert any("编号重复" in problem for problem in problems)

    def test_plan_slug_mismatch_reported(self, tmp_path):
        make_project(tmp_path)
        write(tmp_path / "spec" / "implemented" / "003-old.plan.md", "# 计划\n")
        _, problems = scan(tmp_path)
        assert any("slug" in problem for problem in problems)

    def test_legacy_plans_dir_reported(self, tmp_path):
        make_project(tmp_path)
        write(tmp_path / "spec" / "plans" / "003-ui.md", "# 旧计划\n")
        _, problems = scan(tmp_path)
        assert any("spec/plans" in problem for problem in problems)

    def test_unrecognized_file_reported(self, tmp_path):
        make_project(tmp_path)
        write(tmp_path / "spec" / "implemented" / "notes.md", "# 随手记\n")
        _, problems = scan(tmp_path)
        assert any("无法识别" in problem for problem in problems)


class TestIndex:
    def test_index_links_state_paths_and_progress(self, tmp_path):
        make_project(tmp_path)
        specs, problems = scan(tmp_path)
        assert problems == []
        text = build_index(specs)
        assert "implemented/003-ui.md" in text
        assert "implemented/003-ui.plan.md" in text
        assert "1/2" in text
        assert "implemented" in text

    def test_write_and_check(self, tmp_path):
        make_project(tmp_path)
        assert main(["--write", "--root", str(tmp_path)]) == 0
        assert main(["--check", "--root", str(tmp_path)]) == 0

        plan = tmp_path / "spec" / "implemented" / "003-ui.plan.md"
        plan.write_text(
            plan.read_text(encoding="utf-8").replace("- [ ] 第二阶段", "- [x] 第二阶段"),
            encoding="utf-8",
        )
        assert main(["--check", "--root", str(tmp_path)]) == 1

        assert main(["--write", "--root", str(tmp_path)]) == 0
        assert main(["--check", "--root", str(tmp_path)]) == 0


class TestRepositoryStandard:
    def test_agents_md_declares_state_directories(self):
        root = Path(__file__).resolve().parents[2]
        text = (root / "AGENTS.md").read_text(encoding="utf-8")
        for status in ("planned", "developing", "implemented", "discarded"):
            assert f"spec/{status}/" in text, status
        assert "spec_sync.py --check" in text

    def test_repository_index_is_synced(self):
        root = Path(__file__).resolve().parents[2]
        assert main(["--check", "--root", str(root)]) == 0

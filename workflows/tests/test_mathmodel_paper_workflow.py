#!/usr/bin/env python3
"""Tests for the MODEX math-modeling paper workflow launcher."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "mathmodel_paper.py"
SPEC = importlib.util.spec_from_file_location("mathmodel_paper", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load the math-modeling workflow module.")
mathmodel_paper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mathmodel_paper)


class MathModelPaperWorkflowTests(unittest.TestCase):
    def create_modex_root(self, base: Path) -> Path:
        root = base / "MODEX"
        (root / "workflows").mkdir(parents=True)
        (root / "skills" / "1start-mathmodel").mkdir(parents=True)
        (root / "workflows" / "mathmodel-paper-dual-output.yaml").write_text(
            "name: test-workflow\n", encoding="utf-8"
        )
        (root / "skills" / "1start-mathmodel" / "SKILL.md").write_text(
            "---\nname: test\n---\n", encoding="utf-8"
        )
        return root

    def test_find_modex_root_from_nested_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = self.create_modex_root(Path(temp_dir))
            nested = root / "projects" / "contest" / "paper"
            nested.mkdir(parents=True)

            self.assertEqual(mathmodel_paper.find_modex_root(nested), root)

    def test_initialize_workspace_creates_dual_output_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = self.create_modex_root(Path(temp_dir))
            workspace = root / "projects" / "contest-a"
            workspace.mkdir(parents=True)

            created = mathmodel_paper.initialize_workspace(
                modex_root=root,
                workspace=workspace,
                contest="cumcm",
                language="zh",
                problem_count=3,
                template_path=None,
                force=False,
            )

            self.assertIn(workspace / "manuscript" / "main.tex", created)
            self.assertTrue((workspace / "manuscript" / "sections" / "05_problem_1.tex").is_file())
            self.assertTrue((workspace / "manuscript" / "sections" / "07_problem_3.tex").is_file())
            self.assertTrue((workspace / "output" / "README.md").is_file())
            self.assertTrue((workspace / "output" / "code" / "problem_1.py").is_file())
            self.assertTrue((workspace / "output" / "code" / "problem_1.m").is_file())
            self.assertTrue((workspace / "output" / "code" / "problem_3.py").is_file())
            self.assertTrue((workspace / "output" / "code" / "algorithm").is_dir())
            self.assertTrue((workspace / "output" / "figure" / "figure_manifest.json").is_file())
            self.assertTrue((workspace / "output" / "data" / "README.md").is_file())
            self.assertTrue((workspace / "output" / "tex" / "05_problem_1.tex").is_file())
            self.assertTrue((workspace / "output" / "tex" / "07_problem_3.tex").is_file())
            self.assertTrue((workspace / "output" / "docx" / "README.md").is_file())
            self.assertTrue((workspace / "planning" / "workflow.yaml").is_file())
            self.assertTrue((workspace / "planning" / "innovation_matrix.json").is_file())
            self.assertTrue((workspace / "planning" / "method_selection_rationale.md").is_file())
            self.assertTrue((workspace / "figures" / "figure_manifest.json").is_file())
            self.assertTrue((workspace / "figures" / "final").is_dir())
            self.assertTrue((workspace / "review" / "automatic_review.md").is_file())
            self.assertTrue((workspace / "planning" / "external_skills_status.json").is_file())
            figure_readme = (workspace / "figures" / "README.md").read_text(encoding="utf-8")
            self.assertIn("描述性中文文件名", figure_readme)
            self.assertIn("图例、坐标轴标签、图题、表题和表注默认使用中文", figure_readme)
            self.assertIn("文字不得与数据、节点、边、图片主体或图例重叠", figure_readme)
            self.assertIn("文字不得超出标定框、节点框、面板边界或画布边界", figure_readme)

            output_readme = (workspace / "output" / "README.md").read_text(encoding="utf-8")
            self.assertIn("/output/code", output_readme)
            self.assertIn("/output/figure", output_readme)
            self.assertIn("/output/tex", output_readme)

            output_manifest = json.loads(
                (workspace / "output" / "figure" / "figure_manifest.json").read_text(encoding="utf-8")
            )
            self.assertIn("text_overlap_check", output_manifest["required_fields"])
            self.assertIn("text_overflow_check", output_manifest["required_fields"])
            self.assertIn("frame_overflow_check", output_manifest["required_fields"])
            self.assertIn("final_size_visual_qa", output_manifest["required_fields"])

            innovation_matrix = json.loads(
                (workspace / "planning" / "innovation_matrix.json").read_text(encoding="utf-8")
            )
            self.assertIn("baseline_method", innovation_matrix["required_fields"])
            self.assertIn("hybrid_or_improved_route", innovation_matrix["required_fields"])
            self.assertIn("novelty_source", innovation_matrix["required_fields"])
            self.assertIn("verification_plan", innovation_matrix["required_fields"])

            method_selection = (workspace / "planning" / "method_selection_rationale.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("方法选择依据", method_selection)
            self.assertIn("创新候选", method_selection)
            self.assertIn("消融验证", method_selection)

            model_contracts = (workspace / "planning" / "model_contracts.md").read_text(encoding="utf-8")
            self.assertIn("创新组件契约", model_contracts)
            self.assertIn("what_changed_against_baseline", model_contracts)

            ablation_plan = (workspace / "planning" / "ablation_plan.md").read_text(encoding="utf-8")
            self.assertIn("创新组件", ablation_plan)

            acceptance_checklist = (workspace / "review" / "acceptance_checklist.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("每个创新点", acceptance_checklist)

            manifest = json.loads(
                (workspace / ".mathmodel-workflow" / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["paper_source"], "latex")
            self.assertEqual(manifest["deliverables"], ["tex", "pdf", "docx"])
            self.assertEqual(manifest["problem_count"], 3)

    def test_initialize_workspace_refuses_to_overwrite_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = self.create_modex_root(Path(temp_dir))
            workspace = root / "projects" / "contest-b"
            workspace.mkdir(parents=True)
            existing = workspace / "manuscript" / "main.tex"
            existing.parent.mkdir(parents=True)
            existing.write_text("original", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                mathmodel_paper.initialize_workspace(
                    modex_root=root,
                    workspace=workspace,
                    contest="cumcm",
                    language="zh",
                    problem_count=1,
                    template_path=None,
                    force=False,
                )

    def test_skill_status_is_read_only_and_detects_installed_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = self.create_modex_root(Path(temp_dir))
            workflow = root / "workflows" / "mathmodel-paper-dual-output.yaml"
            workflow.write_text(
                """name: test\nphases:\n  - id: demo\n    skills:\n      external_candidates:\n        - owner/repo@installed-skill\n        - owner/repo@missing-skill\n""",
                encoding="utf-8",
            )
            skills_dir = root / ".agents" / "skills" / "installed-skill"
            skills_dir.mkdir(parents=True)
            (skills_dir / "SKILL.md").write_text("---\nname: installed-skill\n---\n", encoding="utf-8")

            status = mathmodel_paper.inspect_external_skills(workflow, [root / ".agents" / "skills"])
            by_name = {item["skill"]: item for item in status}

            self.assertEqual(by_name["installed-skill"]["status"], "installed")
            self.assertEqual(by_name["missing-skill"]["status"], "missing")
            self.assertFalse((root / ".agents" / "skills" / "missing-skill").exists())

    def test_bootstrap_requires_explicit_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = self.create_modex_root(Path(temp_dir))
            workflow = root / "workflows" / "mathmodel-paper-dual-output.yaml"
            workflow.write_text(
                """name: test\nphases:\n  - id: demo\n    skills:\n      external_candidates:\n        - owner/repo@missing-skill\n""",
                encoding="utf-8",
            )

            with self.assertRaises(PermissionError):
                mathmodel_paper.bootstrap_external_skills(
                    workflow, [root / ".agents" / "skills"], confirm=False
                )


if __name__ == "__main__":
    unittest.main()

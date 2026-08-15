#!/usr/bin/env python3
"""Initialize and locate the MODEX dual-output math-modeling workflow."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import shutil
import sys
from pathlib import Path


WORKFLOW_FILENAME = "mathmodel-paper-dual-output.yaml"
ROOT_MARKERS = (
    Path("workflows") / WORKFLOW_FILENAME,
    Path("skills") / "1start-mathmodel" / "SKILL.md",
)


def find_modex_root(start: Path | str) -> Path:
    """Return the nearest ancestor that contains the MODEX workflow markers."""
    current = Path(start).resolve()
    if current.is_file():
        current = current.parent

    for candidate in (current, *current.parents):
        if all((candidate / marker).is_file() for marker in ROOT_MARKERS):
            return candidate
    raise FileNotFoundError(
        "Unable to find the MODEX root. Run this from MODEX or one of its subdirectories."
    )


def _write_file(path: Path, content: str, force: bool) -> bool:
    if path.exists() and not force:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def _load_workflow_yaml(path: Path) -> dict:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - environment-specific
        raise RuntimeError("PyYAML is required for skill inspection.") from exc
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _candidate_name(package: str) -> str:
    return package.rsplit("@", 1)[-1].strip()


def _candidate_packages(workflow_path: Path) -> list[str]:
    document = _load_workflow_yaml(workflow_path)
    packages: list[str] = []
    for phase in document.get("phases", []):
        candidates = (phase.get("skills") or {}).get("external_candidates", [])
        for package in candidates:
            if package not in packages:
                packages.append(package)
    return packages


def inspect_external_skills(workflow_path: Path, skill_roots: list[Path]) -> list[dict[str, str]]:
    """Read-only inspection of external skill candidates."""
    installed_names = {
        child.name
        for root in skill_roots
        if root.exists()
        for child in root.iterdir()
        if child.is_dir() and (child / "SKILL.md").is_file()
    }
    result: list[dict[str, str]] = []
    for package in _candidate_packages(workflow_path):
        skill = _candidate_name(package)
        result.append(
            {
                "package": package,
                "skill": skill,
                "status": "installed" if skill in installed_names else "missing",
            }
        )
    return result


def bootstrap_external_skills(
    workflow_path: Path,
    skill_roots: list[Path],
    *,
    confirm: bool,
    packages: list[str] | None = None,
) -> list[dict[str, object]]:
    """Install explicitly approved candidates; never install without confirmation."""
    if not confirm:
        raise PermissionError(
            "External skill installation requires explicit confirmation. Re-run with --confirm."
        )
    selected = packages or _candidate_packages(workflow_path)
    installed_names = {
        child.name
        for root in skill_roots
        if root.exists()
        for child in root.iterdir()
        if child.is_dir() and (child / "SKILL.md").is_file()
    }
    results: list[dict[str, object]] = []
    for package in selected:
        skill = _candidate_name(package)
        if skill in installed_names:
            results.append({"package": package, "skill": skill, "status": "already_installed"})
            continue
        command = ["npx", "skills", "add", package, "-g", "-y"]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        results.append(
            {
                "package": package,
                "skill": skill,
                "status": "installed" if completed.returncode == 0 else "failed",
                "returncode": completed.returncode,
                "stdout": completed.stdout[-2000:],
                "stderr": completed.stderr[-2000:],
            }
        )
    return results


def _section(title: str, label: str, body: str = "") -> str:
    return f"""\\section{{{title}}}\\label{{sec:{label}}}

{body or '% 本节由论文写作阶段基于已验证的语义内容生成。'}
"""


def _workflow_manifest(
    contest: str,
    language: str,
    problem_count: int,
    template_path: Path | None,
) -> dict[str, object]:
    return {
        "workflow": "mathmodel-paper-dual-output",
        "paper_source": "latex",
        "deliverables": ["tex", "pdf", "docx"],
        "contest": contest,
        "language": language,
        "problem_count": problem_count,
        "template_path": str(template_path) if template_path else None,
        "workflow_file": "planning/workflow.yaml",
        "template_contract": "planning/template_spec.json",
        "semantic_source": "manuscript/semantic",
        "canonical_output_root": "output",
        "output_contract": {
            "code": "output/code",
            "figure": "output/figure",
            "data": "output/data",
            "tex": "output/tex",
            "docx": "output/docx",
        },
    }


def initialize_workspace(
    *,
    modex_root: Path,
    workspace: Path,
    contest: str,
    language: str,
    problem_count: int,
    template_path: Path | None,
    force: bool,
) -> list[Path]:
    """Create a non-destructive, LaTeX-first paper workspace."""
    if problem_count < 1:
        raise ValueError("problem_count must be at least 1.")

    workspace = workspace.resolve()
    main_tex = workspace / "manuscript" / "main.tex"
    if main_tex.exists() and not force:
        raise FileExistsError(
            f"{main_tex} already exists. Use --force only if overwriting the workflow scaffold is intended."
        )

    if template_path is not None:
        template_path = template_path.resolve()
        if not template_path.is_file():
            raise FileNotFoundError(f"Template file not found: {template_path}")
        if template_path.suffix.lower() != ".docx":
            raise ValueError("The learning template must be a .docx file.")

    created: list[Path] = []

    for relative_dir in (
        "output/code/algorithm",
        "output/figure/source",
        "output/figure/raw",
        "output/figure/final",
        "output/figure/docx",
        "output/data",
        "output/tex",
        "output/docx",
        "figures/source",
        "figures/raw",
        "figures/final",
        "figures/docx",
        "reports",
    ):
        (workspace / relative_dir).mkdir(parents=True, exist_ok=True)

    def write(relative_path: str, content: str) -> None:
        target = workspace / relative_path
        if _write_file(target, content, force):
            created.append(target)

    workflow_source = modex_root / "workflows" / WORKFLOW_FILENAME
    workflow_target = workspace / "planning" / "workflow.yaml"
    if not workflow_target.exists() or force:
        workflow_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(workflow_source, workflow_target)
        created.append(workflow_target)

    if template_path is not None:
        template_target = workspace / "input" / "template.docx"
        if not template_target.exists() or force:
            template_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(template_path, template_target)
            created.append(template_target)

    manifest = _workflow_manifest(contest, language, problem_count, template_path)
    write(
        ".mathmodel-workflow/manifest.json",
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
    )
    write(
        "planning/template_spec.json",
        json.dumps(
            {
                "status": "pending_template_analysis",
                "source_template": "input/template.docx" if template_path else None,
                "required_styles": [
                    "title",
                    "heading_1",
                    "heading_2",
                    "body",
                    "equation",
                    "figure_caption",
                    "table_caption",
                    "references",
                ],
                "rule": "DOCX formatting is derived from this contract; LaTeX remains the source of paper content.",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )
    write(
        "planning/README.md",
        """# 数模论文双格式工作流

以 `manuscript/semantic/` 中的语义内容为事实来源，以 `manuscript/` 下的 LaTeX 文件为可编辑主稿，最后生成 PDF 与基于学习模板的 DOCX。

执行顺序见 `workflow.yaml`。只有通过验证的结果、图表和引用才能进入正文。
""",
    )
    write(
        "planning/paper_outline.md",
        """# 论文大纲

由 `outline_design_space` 阶段根据题目子问题和竞赛模板补全；每个章节必须映射到已批准证据。
""",
    )
    write(
        "planning/innovation_matrix.json",
        json.dumps(
            {
                "status": "pending_design_space_review",
                "items": [],
                "required_fields": [
                    "subproblem",
                    "baseline_method",
                    "candidate_methods",
                    "hybrid_or_improved_route",
                    "novelty_source",
                    "expected_benefit",
                    "risk",
                    "verification_plan",
                    "selection_reason",
                ],
                "novelty_source_values": [
                    "problem_reformulation",
                    "feature_construction",
                    "constraint_modeling",
                    "solver_strategy",
                    "evaluation_metric",
                    "model_fusion",
                    "interpretability_design",
                ],
                "rule": "Each accepted innovation must improve the problem-specific modeling argument and have a verification or ablation plan before it is written as a contribution.",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )
    write(
        "planning/method_selection_rationale.md",
        """# 方法选择依据

本文件由 `outline_design_space` 阶段补全，用于说明每个子问题为什么选择当前建模方法。

## 创新候选

每个子问题至少比较一个基准方法、一个可行替代方法和一个改进或融合路线。创新可以来自问题重构、特征构造、约束建模、求解策略、评价指标、模型融合或可解释性设计。

## 选择依据

选择方法前先定义评价标准：贴合题意、数据需求、可解释性、可求解性、稳定性、复现成本和论文表达清晰度。不得只因方法复杂或名称新颖而选择。

## 消融验证

所有进入正文的创新点必须绑定验证计划或消融实验，说明相对基准方法改变了什么、预期收益是什么、失败模式是什么，以及如何用结果证明其必要性。
""",
    )
    write(
        "planning/experiment_plan.md",
        """# 实验规划

由 `experiment_planning` 阶段补全基线、指标、随机种子、数据切分、敏感性范围和停止规则。每个被采纳的创新组件必须有对应验证实验或消融实验。
""",
    )
    write(
        "planning/ablation_plan.md",
        """# 消融实验规划

每个消融只移除一个可识别的模型组件、特征、约束或假设，并保持其他设置不变。

创新组件必须进入消融计划：记录对应的 `innovation_matrix.json` 条目、移除内容、保持不变的条件、评价指标、预期变化和失败解释。未验证的创新点不得写成论文贡献。
""",
    )
    write(
        "planning/goal_contract.md",
        """# 目标契约

记录竞赛、语言、受众、交付格式、成功标准和必须由用户确认的决策。
""",
    )
    write(
        "planning/model_contracts.md",
        """# 模型契约

每个子问题记录变量、单位、目标函数、约束、假设、求解器、验证计划和结果口径。

## 创新组件契约

每个被采纳的创新组件必须记录以下字段：

- `component_name`：组件名称。
- `what_changed_against_baseline`：相对基准方法改变了什么。
- `mathematical_form`：变量、目标函数、约束、权重、特征或算法步骤中的数学表达。
- `expected_benefit`：预期提升的问题适配性、稳定性、精度、解释性或可操作性。
- `failure_mode`：可能失败或不值得采用的情形。
- `ablation_test`：对应的验证或消融实验。

没有数学形式、风险边界和验证计划的创新组件不得进入最终论文贡献表述。
""",
    )
    write(
        "planning/external_skills_status.json",
        "{\n  \"status\": \"not_checked\",\n  \"candidates\": []\n}\n",
    )
    write(
        "planning/external_skills_review.md",
        """# 外部 skills 审阅记录

默认不自动安装外部 skill。运行 `check-skills` 后记录候选来源、SKILL.md、脚本、依赖、许可证、网络访问、写入范围和用户批准结果。
""",
    )
    write(
        "input/README.md",
        """# 输入

- `problem.pdf`：赛题文件。
- `data/`：原始附件数据。
- `template.docx`：可选的学习模板。模板分析只提取样式和版式，不复制其正文内容。
""",
    )
    write(
        "evidence/literature/README.md",
        "# 文献证据\n\n保存检索记录、DOI、引用映射和模型选择依据。\n",
    )
    write(
        "evidence/verification/README.md",
        "# 验证证据\n\n每个子问题必须存放可行性、边界、稳定性和替代方法验证报告。\n",
    )
    write(
        "figures/README.md",
        """# 图表

目录约定：规范交付目录为 `/output/figure/`；兼容工作目录 `figures/` 可作为过程缓存。`source/` 保存可编辑脚本或 Mermaid/DrawIO，`raw/` 保存未经修饰的输出，`final/` 保存 LaTeX 的 PDF/SVG，`docx/` 保存 Word 可用的 PNG/SVG/EMF。

数据图由可复现代码生成；流程图或概念图须在正文中说明其非数据属性。每张图必须登记到 `figure_manifest.json`。

命名与语言规范：

- 图表资产使用描述性中文文件名，例如 `问题一误差分布.pdf`、`模型总体流程图.png`。
- `final/` 与 `docx/` 保持同一语义基名，只改变扩展名或必要的格式后缀。
- 图例、坐标轴标签、图题、表题和表注默认使用中文；仅在竞赛规则、模板或英文论文明确要求时使用英文。
- 同一张图或表不得无必要地混用中英文标签。

图像自检硬性要求：

- 文字不得与数据、节点、边、图片主体或图例重叠。
- 文字不得超出标定框、节点框、面板边界或画布边界。
- 坐标轴标签、图例、色条、子图编号、注释框和流程图节点必须在最终物理尺寸下人工复核。
- 发现重叠、越框、裁切、图例遮挡主体、文字过密、中文字体缺字或导出格式异常时，图件状态必须为 `needs_revision`，不得进入正文。
- 结果说明图、模型结构图、数据可视化、流程图和算法图均需保留可编辑源文件，并在 `figure_manifest.json` 记录自检结果。
""",
    )
    figure_manifest = {
        "style": "pending",
        "figures": [],
        "required_fields": [
            "id",
            "type",
            "source_script",
            "data_source",
            "latex_file",
            "docx_file",
            "section",
            "caption",
            "label",
            "language",
            "filename_basename",
            "text_overlap_check",
            "text_overflow_check",
            "frame_overflow_check",
            "legend_occlusion_check",
            "font_glyph_check",
            "final_size_visual_qa",
            "status",
        ],
        "status_values": ["pending", "pass", "needs_revision"],
        "failure_rule": "Any text overlap, text overflow, frame overflow, legend occlusion, clipping, unreadable label, or missing glyph marks the figure as needs_revision.",
    }
    write(
        "figures/figure_manifest.json",
        json.dumps(figure_manifest, ensure_ascii=False, indent=2) + "\n",
    )
    write(
        "output/figure/figure_manifest.json",
        json.dumps(figure_manifest, ensure_ascii=False, indent=2) + "\n",
    )
    write(
        "output/figure/README.md",
        """# /output/figure

这里存放最终图件资产，图片文件使用描述性中文命名，例如 `问题一误差分布.pdf`、`模型总体流程图.png`。

- `source/`：可编辑源文件，包括 Python/R 脚本、Mermaid、DrawIO、SVG 源文件等。
- `raw/`：未经修饰或初步渲染的过程图。
- `final/`：LaTeX 使用的 PDF/SVG。
- `docx/`：DOCX 使用的 PNG/SVG/EMF。
- `figure_manifest.json`：记录每张图的来源、正文位置、图注、导出文件和图像自检结果。

任何文字重叠、文字越出标定框、图例遮挡主体、坐标轴标签裁切、中文字体缺字或最终尺寸不可读，均视为自检失败。
""",
    )
    write(
        "reports/FIGURE_EXPORT_REPORT.md",
        """# 图表导出报告

待 `figure_refinement_export` 阶段填写：来源追踪、风格统一、LaTeX/DOCX 资产、图注标签和视觉检查结果。
""",
    )
    write(
        "review/automatic_review.md",
        "# 自动审稿\n\n待 `review_improvement` 阶段填写结构、引用、数值、编译和资产检查。\n",
    )
    write(
        "review/external_review.md",
        "# 外部评审\n\n待 `review_improvement` 阶段填写建模合理性、创新性、证据强度和结论边界。\n",
    )
    write(
        "review/improvement_log.md",
        "# 论文改进记录\n\n每轮修复记录发现、文件、证据和重新验证结果。\n",
    )
    write(
        "results/README.md",
        "# 结果\n\n保存经验证的数值、表格数据和供论文引用的结果 JSON。\n",
    )
    write(
        "output/data/README.md",
        "# /output/data\n\n保存最终交付所需的数据、结果表、指标 JSON、敏感性分析和消融结果。过程性原始数据可继续放在 `input/data/` 或 `results/`，但进入论文的结果必须同步到本目录并可追溯。\n",
    )
    write(
        "code/README.md",
        "# 代码\n\n按子问题保存模型、验证和敏感性分析代码；每个模型都必须有对应验证脚本。\n",
    )
    write(
        "output/code/README.md",
        """# /output/code

最终代码按问题编号命名：`problem_1.py` / `problem_1.m`、`problem_2.py` / `problem_2.m`、`problem_3.py` / `problem_3.m`。若只使用 Python 或 MATLAB，可以保留另一种语言文件作为接口占位，说明未采用该语言。

`algorithm/` 存放算法伪代码、流程说明、可复用函数和算法图源文件。所有脚本必须能从 `/output/data` 或题目附件读取数据，并复现论文中的关键数值和图件。
""",
    )
    for index in range(1, problem_count + 1):
        write(
            f"output/code/problem_{index}.py",
            f'"""Problem {index} reproducible Python entry point.\n\nFill this script during the coding_solving phase. It should read approved inputs, reproduce key results, and write outputs under ../data or ../figure as appropriate.\n"""\n\n\ndef main() -> None:\n    raise NotImplementedError("Problem {index} implementation is filled during the coding_solving phase.")\n\n\nif __name__ == "__main__":\n    main()\n',
        )
        write(
            f"output/code/problem_{index}.m",
            f"% Problem {index} reproducible MATLAB entry point.\n% Fill this script during the coding_solving phase if MATLAB is used.\nerror('Problem {index} MATLAB implementation is filled during the coding_solving phase.');\n",
        )
    write(
        "output/code/algorithm/README.md",
        "# /output/code/algorithm\n\n存放算法伪代码、流程说明、公共函数说明和算法流程图源文件。\n",
    )
    write(
        "review/acceptance_checklist.md",
        """# 最终验收清单

- [ ] 每个数值结论能追溯到 `results/` 和验证报告。
- [ ] `manuscript/main.tex` 可重新编译为 PDF。
- [ ] 所有图、表、公式和引用在 LaTeX 中完整且可解析。
- [ ] DOCX 继承 `planning/template_spec.json` 中的模板约束。
- [ ] LaTeX 与 DOCX 的正文、公式编号、图表和参考文献一致。
- [ ] 图表文件名为描述性中文名称，LaTeX/DOCX 使用同一语义基名。
- [ ] 图例、坐标轴标签、图题、表题和表注默认使用中文；例外均有竞赛、模板或语言依据。
- [ ] 同一图表不存在无必要的中英文混用。
- [ ] 每张图均通过文字重叠、文字越框、边界裁切、图例遮挡、字体缺字和最终物理尺寸可读性检查。
- [ ] 每个创新点都能追溯到 `planning/innovation_matrix.json`、模型契约和至少一个验证或消融结果。
- [ ] 方法选择依据区分了基准方法、替代方法、改进路线、预期收益和失败风险。
- [ ] 已完成模型、统计、论文和格式四类审查。
""",
    )

    write(
        "manuscript/preamble.tex",
        r"""\usepackage[UTF8]{ctex}
\usepackage{amsmath,amssymb,booktabs,graphicx,float}
\usepackage{geometry}
\usepackage{hyperref}
\geometry{a4paper,margin=2.54cm}
\graphicspath{{../figures/}}
""",
    )
    inputs = [
        "00_abstract",
        "01_restatement",
        "02_analysis",
        "03_assumptions",
        "04_symbols",
        *[f"{4 + index:02d}_problem_{index}" for index in range(1, problem_count + 1)],
        f"{5 + problem_count:02d}_sensitivity",
        f"{6 + problem_count:02d}_evaluation",
        f"{7 + problem_count:02d}_conclusion",
        "A_appendix",
    ]
    main_body = "\n".join(f"\\input{{sections/{section}}}" for section in inputs)
    write(
        "manuscript/main.tex",
        f"""\\documentclass[12pt]{{ctexart}}
\\input{{preamble}}

\\begin{{document}}

{main_body}

\\bibliographystyle{{plain}}
\\bibliography{{references}}
\\end{{document}}
""",
    )
    write("manuscript/references.bib", "% Verified references are added by the literature stage.\n")

    section_definitions = [
        ("00_abstract", "摘要", "abstract"),
        ("01_restatement", "问题重述", "restatement"),
        ("02_analysis", "问题分析与总体思路", "analysis"),
        ("03_assumptions", "模型假设", "assumptions"),
        ("04_symbols", "符号说明", "symbols"),
    ]
    for index in range(1, problem_count + 1):
        section_definitions.append((f"{4 + index:02d}_problem_{index}", f"问题{index}模型建立与求解", f"problem-{index}"))
    section_definitions.extend(
        [
            (f"{5 + problem_count:02d}_sensitivity", "敏感性分析", "sensitivity"),
            (f"{6 + problem_count:02d}_evaluation", "模型评价与推广", "evaluation"),
            (f"{7 + problem_count:02d}_conclusion", "结论", "conclusion"),
            ("A_appendix", "附录", "appendix"),
        ]
    )
    for filename, title, label in section_definitions:
        if filename == "00_abstract":
            content = """\\begin{abstract}
% 摘要必须基于已验证的模型结论、关键数值与贡献撰写。
\\end{abstract}
"""
        else:
            content = _section(title, label)
        write(f"manuscript/sections/{filename}.tex", content)
        write(f"output/tex/{filename}.tex", content)
        write(
            f"manuscript/semantic/{filename}.json",
            json.dumps(
                {
                    "section_id": filename,
                    "title": title,
                    "status": "pending",
                    "paragraphs": [],
                    "equations": [],
                    "tables": [],
                    "figures": [],
                    "citations": [],
                    "evidence_links": [],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
        )

    write(
        "output/README.md",
        """# 交付物

`/output` 是最终规范输出根目录，所有可提交、可复现、可审查的产物均需汇总到这里：

- `/output/code`：按 `problem_1.py/.m`、`problem_2.py/.m`、`problem_3.py/.m` 命名的子问题代码，以及 `/output/code/algorithm` 算法材料。
- `/output/figure`：最终图片资产，图片使用描述性中文命名；同时保留 source/raw/final/docx 和 `figure_manifest.json`。
- `/output/data`：最终结果数据、指标、表格、敏感性分析和消融结果。
- `/output/tex`：每部分独立 `.tex` 文件。
- `/output/docx`：DOCX 交付稿、模板映射记录和 Word 可用附件。

最终交付包括：

- `final_paper.tex`：可编辑 LaTeX 主稿。
- `final_paper.pdf`：由 LaTeX 编译的归档版本。
- `final_paper.docx`：按 `input/template.docx` 和 `planning/template_spec.json` 生成的可编辑交付稿。

DOCX 必须从已经批准的 `manuscript/semantic/` 与 LaTeX 内容生成，不允许成为独立且会漂移的正文源。
""",
    )
    write(
        "output/docx/README.md",
        "# /output/docx\n\n存放最终 DOCX、模板样式映射记录以及 Word 可用图件引用清单。DOCX 必须由已批准的 LaTeX/语义内容生成，不得成为独立正文源。\n",
    )
    return created


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MODEX dual-output math-modeling workflow")
    subcommands = parser.add_subparsers(dest="command", required=True)

    locate = subcommands.add_parser("locate", help="Print the MODEX root found from a path.")
    locate.add_argument("--from", dest="start", default=".", help="Start directory or file.")

    check = subcommands.add_parser("check-skills", help="Read-only check of external skill candidates.")
    check.add_argument("--workflow", help="Workflow YAML path; defaults to MODEX workflow.")
    check.add_argument("--json", action="store_true", help="Print machine-readable JSON.")

    bootstrap = subcommands.add_parser(
        "bootstrap-skills", help="Install approved external skills after explicit confirmation."
    )
    bootstrap.add_argument("--workflow", help="Workflow YAML path; defaults to MODEX workflow.")
    bootstrap.add_argument(
        "--confirm", action="store_true", help="Required confirmation; without it nothing is installed."
    )
    bootstrap.add_argument("--skill", action="append", help="Install only this exact package; repeatable.")

    init = subcommands.add_parser("init", help="Initialize a LaTeX-first paper workspace.")
    init.add_argument("--workspace", default=".", help="Workspace to initialize, relative to the current directory.")
    init.add_argument("--contest", default="cumcm", help="Contest identifier used in the manifest.")
    init.add_argument("--language", choices=["zh", "en"], default="zh", help="Paper language.")
    init.add_argument("--problems", type=int, default=3, help="Number of contest subproblems.")
    init.add_argument("--template", help="Optional .docx learning template to copy into input/.")
    init.add_argument("--force", action="store_true", help="Overwrite existing workflow scaffold files.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    start = Path(getattr(args, "start", "."))
    if args.command == "locate":
        print(find_modex_root(start))
        return 0

    modex_root = find_modex_root(Path.cwd())
    workflow_path = Path(args.workflow).resolve() if getattr(args, "workflow", None) else modex_root / "workflows" / WORKFLOW_FILENAME
    skill_roots = [
        Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "skills",
        Path.home() / ".agents" / "skills",
        modex_root / ".agents" / "skills",
    ]
    if args.command == "check-skills":
        status = inspect_external_skills(workflow_path, skill_roots)
        if args.json:
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            for item in status:
                print(f"{item['status']:>9}  {item['package']}")
        return 0
    if args.command == "bootstrap-skills":
        results = bootstrap_external_skills(
            workflow_path,
            skill_roots,
            confirm=args.confirm,
            packages=args.skill,
        )
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0 if all(item["status"] != "failed" for item in results) else 1

    workspace = Path(args.workspace)
    if not workspace.is_absolute():
        workspace = Path.cwd() / workspace
    template_path = Path(args.template) if args.template else None
    created = initialize_workspace(
        modex_root=modex_root,
        workspace=workspace,
        contest=args.contest,
        language=args.language,
        problem_count=args.problems,
        template_path=template_path,
        force=args.force,
    )
    print(f"Initialized {workspace.resolve()} with {len(created)} workflow files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

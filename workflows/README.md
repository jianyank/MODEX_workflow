# MODEX Workflows

`mathmodel-paper-dual-output.yaml` 定义数模论文的方案 B 工作流：14 个阶段（含外部 skill 检查与显式安装引导）、主链顺序控制、子问题并行、图表修饰与多格式导出、LaTeX 主稿、模板驱动 DOCX 交付以及自动审稿/外部评审闭环。

工作流开始时不会自动下载外部 skills。先检查候选：

```bash
python3 /absolute/path/to/MODEX/workflows/mathmodel_paper.py check-skills
```

审阅来源、权限、依赖和风险后，明确同意才安装：

```bash
python3 /absolute/path/to/MODEX/workflows/mathmodel_paper.py bootstrap-skills --confirm
```

也可以只安装一个已审阅的候选：

```bash
python3 /absolute/path/to/MODEX/workflows/mathmodel_paper.py bootstrap-skills \
  --confirm --skill yonatangross/orchestkit@agent-orchestration
```

从 MODEX 内任意目录初始化当前目录：

```bash
python3 /absolute/path/to/MODEX/workflows/mathmodel_paper.py init \
  --workspace . \
  --contest cumcm \
  --language zh \
  --problems 3 \
  --template /absolute/path/to/template.docx
```

入口会向上查找同时含有 `workflows/mathmodel-paper-dual-output.yaml` 和 `skills/1start-mathmodel/SKILL.md` 的 MODEX 根目录，因此可以从任意嵌套项目目录调用。默认不会覆盖现有 `manuscript/main.tex`。

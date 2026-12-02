# Huashu Art Motion for HiAgent

HiAgent-ready animation Skill for local file analysis and offline HTML video creation.

The Skill analyzes Excel and CSV data with the bundled DB-GPT csv-data-analysis engine, extracts text and provenance from PDF and Word files, and creates self-contained HTML animations with seven explainer grammars and four evidence presentation styles.

## Download for HiAgent

Download [dist/huashu-art-motion.zip](dist/huashu-art-motion.zip) and import the ZIP into HiAgent as a Skill. The archive contains one top-level huashu-art-motion/ directory.

The runtime is designed for network-restricted sandboxes. HTML output embeds its scripts, fonts, and supplied media. The bundled spreadsheet readers support basic statistics and explicit group totals or means with only Python. Compatible NumPy and pandas packages enable the full DB-GPT engine. PDF text extraction, DOCX text extraction, and animation building use bundled or standard-library components.

Set a background for the whole video or for individual shots. Use a solid color, a gradient, a texture, or an uploaded image. See [background examples](huashu-art-motion/references/hiagent-runtime.md#动画背景).

The bundled 19-second **Night Reading** example turns one CSV, two field notes and a fictional library photograph into four scenes. It demonstrates photo framing, a data keynote, a ranked comparison and a timed chalkboard explanation. [Build the offline sample](huashu-art-motion/references/offline-showcases.md#四种文件分析风格的同题样片).

## Source

- Skill instructions: [huashu-art-motion/SKILL.md](huashu-art-motion/SKILL.md)
- Offline file analysis: [references/file-analysis.md](huashu-art-motion/references/file-analysis.md)
- Build and runtime guide: [references/hiagent-runtime.md](huashu-art-motion/references/hiagent-runtime.md)
- License notices for bundled code, fonts, and parsers are included with the Skill.

Based on the public alchaincyf/huashu-art-motion project. See its upstream revision and adaptation details in the Skill metadata and references.

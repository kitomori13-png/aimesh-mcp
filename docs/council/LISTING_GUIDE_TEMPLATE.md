# AIMesh Listing Quality Checklist

> Apply to every AIMesh repo and Agensi.io skill before publishing.
> All items are **required** unless marked `[optional]`.

---

## 1. `llms.txt`

- [ ] File exists at repo/skill root
- [ ] First line: `# <Title>` (≤60 chars, verified in §6)
- [ ] Second line: blank
- [ ] `> <One-sentence description>` block present
- [ ] Sections use `## <Heading>` with no sub-headings deeper than `###`
- [ ] All URLs are absolute HTTPS
- [ ] No binary content, images, or HTML tags
- [ ] File size ≤ 32 KB

---

## 2. `llms-full.txt`

- [ ] File exists at repo/skill root
- [ ] Superset of `llms.txt` (every line in `llms.txt` appears here)
- [ ] Extended API reference, examples, and changelog included
- [ ] All URLs are absolute HTTPS
- [ ] File size ≤ 512 KB
- [ ] Ends with single newline character

---

## 3. `aimesh-manifest.json`

- [ ] Valid JSON (lint with `python -m json.tool`)
- [ ] Required top-level keys present:

# `docs/` — the design picture

The pipeline in this repository is the one drawn in
`diagrams/pipeline/Pipeline-Design-UAT-PROD.png`.

| | |
|---|---|
| `diagrams/pipeline/Pipeline-Design-UAT-PROD.png` | the picture — the CI band, the three tiers, the approval gate |
| `diagrams/pipeline/build_design.py` | the builder that draws it |
| `diagrams/pipeline/build_diagrams.py` | the shared renderer the builder imports |
| `diagrams/pipeline/reference-redhat-pipeline.png` | the Red Hat reference pipeline the CI band order is taken from |

## Rebuilding the picture

```bash
cd docs/diagrams/pipeline
python3 build_design.py
```

It writes `Pipeline-Design-UAT-PROD.png` next to itself. Nothing else in the
repository depends on the picture — the Jenkinsfile is the source of truth
for what the pipeline does, and the picture is how it is explained.

## What the picture says

- **Three tiers, three hosts.** `.103` is the data tier (PostgreSQL 14).
  `.104` is UAT **and** CI — Jenkins, the image registry, plus the UAT
  container. `.105` is PROD, and nothing else.
- **The CI band reads left to right.** `code scan → build → push → image
  scan`. The code scan comes first on purpose: a hardcoded secret is caught
  before it is baked into a layer and pushed to the registry. Both scans are
  **Trivy** — the same open-source tool, no commercial scanner, no console.
- **UAT and PROD are separate Jenkins jobs.** The CI band builds and deploys
  UAT; the approval gate lives in the *second* job, which a human starts after
  the UAT test has passed. The band therefore ends at UAT, and the promotion
  is a job boundary, not a step inside one build.
- **Both sites run the *same* image tag.** So the gate decides *whether* those
  bytes reach production, never *which* bytes that is.
- **The two boxes carry a `running <tag>` chip, and they are not equal.**
  That is the picture of the whole point: UAT is on the candidate version
  being tested, PROD is still on the version that was approved last. The two
  carry the same tag only after the same bytes are promoted.

## The documents

| File | What it is |
|------|------------|
| `SETUP-CHEATSHEET.md` → `SETUP-CHEATSHEET.docx` | **the build sheet** — Step 0 to Step 21, from three bare VMs to a running DEV, UAT and PROD |
| `FROM-ZERO.md` → `FROM-ZERO.docx` | the day-one guide — the same path, with the reasoning and the trap table |
| `COMMAND-SHEET.md` → `COMMAND-SHEET.docx` | the operating sheet — every command, in order, for `.110` / `.111` / `.112` |
| `UBUNTU-DEPLOY.md` → `UBUNTU-DEPLOY.docx` | the Ubuntu 24.04 platform layer — every value to type into vSphere, the installer and the first-boot console, then the DEV / UAT / PROD use case |
| `BREAKDOWN.md` → `BREAKDOWN.docx` | the 14 December milestone — the first-boot packages, the repository patches, the image test and the Gitea server |
| `SITE-PREP.md` → `SITE-PREP.docx` | **the customer-facing input sheet** — the six things that must be true, the three decisions, the firewall ports, and the day itself |

The `.docx` files are **generated**. The `.md` is the source of truth; edit it
and re-run the builder. Never edit the `.docx` by hand.

```bash
cd docs
python build_docx.py SETUP-CHEATSHEET.md   # -> SETUP-CHEATSHEET.docx
python build_docx.py FROM-ZERO.md         # -> FROM-ZERO.docx
python build_docx.py COMMAND-SHEET.md     # -> COMMAND-SHEET.docx
python build_docx.py UBUNTU-DEPLOY.md     # -> UBUNTU-DEPLOY.docx
python build_docx.py BREAKDOWN.md         # -> BREAKDOWN.docx
python build_docx.py SITE-PREP.md         # -> SITE-PREP.docx
python verify_docx.py                     # zip validity, code overflow, content coverage
```

The builder reads the cover from HTML comments at the top of the `.md`:

```
<!-- cover-title: HKU ENGG Intranet -->
<!-- cover-subtitle: Command Sheet — .110 / .111 / .112 -->
<!-- cover-meta: Hosts | 192.168.147.110 (DEV + CI) · .111 (UAT) · .112 (PROD) -->
```

One further marker is understood: `<!-- center -->` centres the paragraph that
follows it. `BREAKDOWN.md` uses it for the statement of confidentiality.

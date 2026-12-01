# docs/ – human-readable documentation

| File | For |
|---|---|
| `course/` | **the assignment** (PDF, slides, examples) + `requirements.md` checklist; don't edit the sources |
| `architecture.md` | how the pieces connect, data formats (imported into root CLAUDE.md) |
| `protocol.md` | step-by-step recording procedure (placements, 10 samples each) |
| `ai_demo.md` | step-by-step AI demo: record on the ESP32 page → `scripts/ai_server.py` shows the trained AI on it |
| `privacy.md` | privacy rules (LFPDPPP/GDPR), consent, what is stored where |
| `azure_setup.md` | portal steps to create + deploy the Azure resources |
| `git_workflow.md` | beginner Git/GitHub commands for the team |
| `tasks.md` | who owns which files (+ the historical week plan) |
| `report/` | final report material (figures, results) |

## Rules
- Update docs in the **same PR** as the code change that makes them wrong.
- Short and concrete: commands, tables, checklists. No marketing text.
- Decisions go into MEMORY.md (one line), not into long docs.

# Sharp2 dev2 – diagnostic safe export

Applies over dev2 + worker isolation. Replaces panel.py, panel.rml and test_panel_contract.py only. No worker, model, dependency or cache changes.

- Automatic native scene insertion disabled; Open PLY folder only opens Explorer. Use the host's own PLY import in an empty scene to isolate the failure.
- Persistent host-completion.log under worker_logs traces worker exit, successful export checks, final RML dirty_all and panel unmount. Native faults outside Python remain possible.
- Depth preview behavior unchanged; this is a diagnostic patch, not a verified native crash fix. Revert of previous plugin-imported nodes is not part of the diagnostic workflow.
- Three mocked panel tests passed; no real LichtFeld/Windows test performed here.

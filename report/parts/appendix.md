## Appendix: files

- Audit tool: `audit.py` (one dataset), `validate.py` (injected-delay validation), `select_targets.py` and `select_more.py` (choosing targets, replacing simulated datasets), `run_all.py` (batch run), `refresh_state.py` (re-measuring after code changes), `summarize.py` and `gen_report.py` (aggregation and report).
- Hub snapshot: `lists/all_lerobot.jsonl.gz` (all 91,036 `LeRobot`-tagged datasets at 2026-12-29 01:56 KST, from `list_all.py`).
- Target lists: `lists/targets.jsonl` (200 datasets, marked top by downloads or random), `lists/targets_meta.json` (seed and scanned range), `lists/screen.jsonl` (screening log), `lists/excluded_sim.json` (the 5 simulated datasets removed).
- Results: `results/*.json` (one per dataset), `report/summary.csv`, `report/results_en.csv` (the table on the Space), `report/stats.json`, `report/validation.json`, `report/gt/` (DROID ground-truth outputs, see `report/ground_truth_en.md`).
- Korean originals of this report and of the ground-truth write-up: `report/ko/`.
- I changed the audit code during the measurement. Every result measured before a change was either re-measured with the final code (all 26, the pre-fix results are not included in this repository), or, for one-frame state spikes only, recomputed under the new rule from re-downloaded data.

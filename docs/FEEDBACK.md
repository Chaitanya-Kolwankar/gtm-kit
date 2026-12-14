# Feedback loop

The first build ranks accounts from rules. This layer closes the loop: log what happened, see which
signals produced meetings, adjust the weights, and check that AI output stays inside the facts.

## The weekly loop

1. **Log outcomes** as reps work the call list: `run.py outcome --domain x.com --stage meeting`,
   `run.py outcomes-import --csv file.csv` (columns `domain,stage,at?,note?`), or `POST /outcome`
   (see [INTEGRATIONS.md](INTEGRATIONS.md)). Stages in order: `contacted < replied < meeting < opportunity < won`,
   plus the terminal negatives `lost` and `no_response`.
2. **Run the report**: `run.py report --client demo`. It writes `out/<client>/signal_report.md` and `.json`
   and adds the Feedback view to the dashboard (hidden until outcomes exist). A batch run also writes it when outcomes exist.
3. **Read the verdicts** per score reason, owner and score band (meeting rate and lift against the overall rate):
   - `scale` (lift >= 1.3): put more accounts through it.
   - `keep` (0.8 to 1.3): leave it.
   - `fix` or `kill` (< 0.8): `kill` when it produced no meetings at all. Fix the message or drop the rule.
   - `too few to judge`: fewer than `feedback.min_sample` (default 5) contacted accounts. Not scored, no suggestion.
   Run a play 2 to 4 weeks, then kill, fix or scale it.
4. **Review the suggested weights** (current weight x lift, clamped to 0.5x-2x, rounded, never below 0; penalty
   rules are not tuned). Nothing is applied automatically. `run.py report --apply` writes
   `configs/<client>.suggested.json`; the main config is never touched.
5. **Apply by hand**: copy the weights you accept into `configs/<client>.json`, then `run.py batch` again.

Benchmarks in the report are rules of thumb, not statistics: reply rate under 3% means revise the message, under
1% means pause; meeting to opportunity of 40-60% is healthy. With a few dozen accounts, treat every number as a
prompt for a conversation, not a result.

## What gets analysed

Each outcome row stores the account's `score` and `score_reasons` at the time it was logged
(`score_at_contact`, `reasons_at_contact`), so later re-scoring does not rewrite history. The report maps the
stored reason text back to rule ids (`score/rules.py: catalog, reason_ids`). Owner is the current owner.
Outcomes for domains that are not in the accounts table are stored with a warning and left out of the analysis.

## Simulated data

`run.py simulate-outcomes` writes fake outcomes (`source = simulated`, deterministic per seed, odds mildly higher
for hiring signals and a missing public page) so a demo has something to show. It is for demos only. Every surface
says so: the report and console show a SIMULATED OUTCOMES banner. If any real outcome exists, simulated rows are
ignored by the report, so the two never mix. Re-running the command replaces earlier simulated rows only.

## AI output checks

`run.py check-briefs` (also run automatically by `batch`) checks each brief against the source it was built from:
the homepage text stored at fetch time (`source_text`, max 20k chars) plus the account's own fields.

- Deterministic: banned hype words (`feedback.banned_words`), every number and every capitalised name or acronym must
  be in the source or be an allowed term (offer items, seller name, `feedback.allowed_terms`), first email under
  `feedback.email_max_words`, the sign-off placeholder (the first `[...]` in `seller.signoff`, e.g. `[AE name]`) present.
  The name check ignores a built-in stoplist (countries, nationalities, regions, job titles, business terms, frameworks, months), the config's industries, offer items and `allowed_terms`, and each sentence's first word; add any remaining false positive to `allowed_terms`.
- Optional LLM: lists the brief's claims and flags unsupported claims about the target company only (paraphrase counts as supported). A brief needs review only if more than `feedback.max_unsupported_claims` (default 1) are unsupported. Skipped with `--no-llm` and on the mock provider.

Failed briefs are marked `needs review` in the call list CSV (`brief_status`) and the console; the run is never blocked.
Each brief stores `PROMPT_VERSION` (in `research/brief.py`), so the report shows the pass rate per prompt version.
Bump the constant whenever you edit the prompt. The brief and why-now prompts are given `feedback.banned_words` as words to avoid; careers matching supports `careers.exclude` (default: labor law, legal...).

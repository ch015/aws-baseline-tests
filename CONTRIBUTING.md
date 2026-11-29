# Contributing

Thanks for helping. Please read DESIGN.md §3.3 (clean room), §3.4 (AI-assisted
writing) and §4.4 (licensing) first. The short version:

1. **Clean room.** Use only public standards, public AWS documentation, public tools
   and general knowledge. Do not bring in any organization's internal policies,
   private IaC or private scan results. Do not copy Checkov/Prowler check code into
   policies here; those tools are what we compare against.
2. **No CIS text.** Do not paste benchmark descriptions, rationale, audit or
   remediation text anywhere. Use item numbers and your own short summary. Run
   `uv run abt check-cis-text --reference <local CIS text>` before opening a PR if
   you have a local copy (never commit it; `cis-reference/` is gitignored).
3. **Fixtures before policies.** Add or change `fixtures/<family>/<name>/main.tf` and
   its `expected.yaml` in a commit before the policy change it tests. Regenerate
   plans with `uv run abt tools fetch --with-tofu && uv run abt fixtures plan --only <family>/`.
   A human must review every `expected.yaml`; the affected-item check
   (`tests/test_fixtures.py`) must pass. Commit order alone does not prove the fixture
   came first: push the fixture commit before writing the policy (DESIGN §5.5). Before
   writing mutants, list every provider resource/attribute that can produce the same
   violation (see `specs/provider/`).
4. **AI assistance.** If an LLM helped, add a row to `docs/ai-use.md` (model id, date,
   what it produced). Commits carry no trailers. Expected verdicts and catalog classes
   are always decided by a person.
5. **No secrets, no real accounts.** Nothing in this repository needs credentials.
   Never add real account IDs, keys or `.env` files.
6. Run `uv run ruff check src tests` and `uv run pytest` before opening a PR.

By contributing you agree that your contribution is licensed under the MIT License.

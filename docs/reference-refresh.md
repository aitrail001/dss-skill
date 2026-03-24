# Reference Refresh Policy

This repository uses local reference notes as the primary source for Dataiku work planning.

## Default mode (offline-first)
- Use `.agents/skills/dataiku-dss-dev/references/*.md` for:
  - command usage patterns,
  - API method selection,
  - safety checks, and
  - test ordering.
- Do not fetch Dataiku documentation for every DSS task.
- Use local diff/patch helpers and unit-tested logic for planning and validation where possible.

## When to fetch external docs
Fetch only when one of these is true:
- DSS version/client SDK changed materially.
- Live integration tests fail due to unknown/mismatched API behavior.
- New workflows or APIs are needed that are not documented in local references.

## How to refresh
1. Update the relevant reference file(s) and `Last verified` date.
2. Update any affected service/CLI implementation.
3. Run local checks and relevant integration-safe tests.
4. Update SKILL/rollout notes if workflow behavior changed.

## Expected cadence
- Routine: no external fetch required.
- Refresh: on version/API changes, or after repeated live contract mismatches.

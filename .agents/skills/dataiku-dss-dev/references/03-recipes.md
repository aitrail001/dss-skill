# Recipes

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/recipes.html
  - https://developer.dataiku.com/latest/api-reference/python/projects.html

## Methods used here

- `project.new_recipe("python", name=...)`
- `builder.with_input(...)`
- `builder.with_new_output_dataset(...)`
- `builder.with_script(...)`
- `builder.create()`
- `project.get_recipe(recipe_name)`
- `recipe.get_settings()`
- `settings.get_payload()`
- `settings.set_payload(payload)`
- `settings.save()`
- `recipe.get_status()`
- `recipe.run(wait=True, no_fail=False)`

## Workflow

- Inspect the current recipe first.
- Keep reusable logic in project libraries.
- Use dry-run for payload updates by default.
- After writes, run the recipe directly or through a scenario.
- Recipes are first-class flow graph nodes in the project’s dependency chain.
- A recipe payload update should be seen as a potential upstream/downstream behavior change, so include read-before-write and smoke checks through scenario or direct run.

## Local summary

- Recipe lifecycle in this skill is:
  - resolve project,
  - inspect existing recipe/recipe settings,
  - patch payload via `get_payload`/`set_payload` + `save`,
  - optionally run the recipe or a target scenario.
- Creation follows documented builder flow and is kept minimal to `python` recipes in this repo.
- Keep script updates small and library-driven to reduce downstream impact in managed flows.

## Offline execution mode

- This reference captures required methods and safe patterns for local planning, test drafting, and patch generation.
- You can compose payload changes and diff previews offline via unit-tested patch/diff helpers.
- Live checks (recipe run/status) remain opt-in and should be executed only with explicit test project targeting.

## Internet refresh policy

- When to fetch:
  - recipe builder signatures change between DSS versions or the integration suite reports schema mismatch.
- Why fetch:
  - Builder call behavior and payload shape can change across Dataiku releases.
- How:
  - Re-verify all recipe method signatures against official docs and update `03-recipes.md` and affected implementation paths.
  - Re-run recipe-focused tests (`tests/unit`, `tests/integration` markers) after any doc-driven changes.

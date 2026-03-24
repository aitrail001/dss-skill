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
- `project.list_recipes(as_type=...)`
- `recipe.delete()`
- `recipe.run(job_type='NON_RECURSIVE_FORCED_BUILD', partitions=...)`
- `recipe.compute_schema_updates()`
- `recipe.get_status()`
- `recipe.get_settings()`
- `settings.get_payload()`
- `settings.set_payload(payload)`
- `settings.get_raw()`
- `settings.set_code_env(...)`
- `settings.has_input(dataset)`
- `settings.replace_input(old_input, new_input)`
- `settings.save()`
- `recipe.run(wait=True, no_fail=False)`

## Workflow

- Inspect the current recipe first.
- Keep reusable logic in project libraries.
- Use dry-run for payload updates by default.
- After writes, run the recipe directly or through a scenario.
- For schema changes in recipe outputs, use `compute_schema_updates()` first, then apply when safe.

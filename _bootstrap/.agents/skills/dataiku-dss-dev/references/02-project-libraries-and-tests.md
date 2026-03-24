# Project Libraries And Tests

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/index.html
  - https://developer.dataiku.com/latest/tutorials/devtools/pycharm-plugin/index.html

## Library methods used here

- `project.get_library()`
- `library.list(folder_path="/")`
- `library.get_file(path)`
- `library.get_folder(path)`
- `file.read()`
- `file.write(data)`

## Workflow

- Put reusable Python logic in DSS project libraries first.
- Keep recipe code small when it can import project-library modules.
- Test library logic locally before pushing remote mutations when possible.
- Treat library writes like code changes: read current content, diff, then apply.

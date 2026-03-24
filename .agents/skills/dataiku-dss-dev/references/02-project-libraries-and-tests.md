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
- In DSS concepts, libraries sit under projects, so operations are project-scoped by design:
  - project is the boundary for ownership and dependency graphs;
  - managed outputs can be reused by many downstream recipes.

## Local summary

- Project libraries are the preferred home for shared code logic and are discoverable through `project.get_library()`.
- Read/write operations should be validated with diff-first behavior and unit test equivalents where possible.
- This repo treats library updates as code change candidates and requires explicit project targeting plus safe rollback guidance.

## Offline execution mode

- You can maintain library workflows (read, write, list, and diff review) using this summary and local tests.
- Use local unit tests for patching payload helpers and service logic without calling external Dataiku docs every run.
- Treat live library write tests as opt-in and project-safe through existing integration scaffolding.

## Internet refresh policy

- When to fetch:
  - Public library APIs are extended or changed in the version you run against.
- Why fetch:
  - API surface drift changes available operations and can break write safety assumptions.
- How:
  - Update this file from the official API docs and run the DSS integration tests that touch libraries before enabling apply mode.

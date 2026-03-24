# DSS Repo Rules

- Always use `dataiku-dss-dev` for Dataiku DSS work.
- Never commit secrets, live API keys, or `config/dss.toml`.
- Default all mutating commands to dry-run; remote writes only with `--apply`.
- Prefer read-before-write and use `--project` explicitly for project-scoped writes.
- Run local tests before proposing finish; run approval-gated DSS/API checks only for applied writes.
- Final response must include:
  - DSS target and explicit scope
  - objects inspected
  - objects changed
  - mutation mode (`dry-run` vs `applied`) + diff summary
  - local and remote checks run
  - failures and any remaining risks
  - rollback guidance for any successful changes

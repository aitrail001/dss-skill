# DSS Repo Rules

- Always use the `dataiku-dss-dev` skill for Dataiku DSS work.
- Never commit secrets or live API keys.
- Prefer read-before-write and show diffs before applying remote mutations.
- Run local tests before finishing, then run the relevant DSS/API checks after remote writes.
- In the final response, summarize DSS objects changed, tests run, failures, and rollback guidance.


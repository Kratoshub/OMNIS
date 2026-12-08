## Summary
Describe what this pull request changes and why.

## Related Issues
Closes #

## Verification Checklist
- [ ] `py -3.11 -m compileall -q app tests scripts` passes
- [ ] `ruff check app tests scripts` passes with 0 errors
- [ ] `pytest -q` passes with 0 regressions
- [ ] `cd desktop && npm test -- --run` passes
- [ ] No secrets, `.env` files, or local runtime logs included
- [ ] Documentation updated if user-facing behavior changed

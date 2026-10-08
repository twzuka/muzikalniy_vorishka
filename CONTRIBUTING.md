# Contributing

## Before opening a pull request

Run the deterministic checks:

```powershell
python -m pytest -q -m "not live and not integration"
python -m pytest -q -m stress
python -m compileall -q main.py gui_entry.py muzikalniy_vorishka tests
git diff --check
```

Do not commit downloaded media, tokens, local configuration, `build/`, or
`dist/` artifacts. Keep changes focused and update the README or changelog
when user-visible behavior changes.

## External services

Integration tests require explicit credentials and network access. They must
not be made mandatory for the normal CI workflow.

# Contributing

Start with a small reproduction using generated signals. Describe the event, expected behavior, actual result and environment. Discuss schema changes before implementation. Keep existing recipes readable and originals intact.

On Windows run the setup in [README](README.md). From the repository root run the following with the virtual environment active.

```sh
python -m pip check
python scripts/check_environment.py
python -m pytest -q
python tools/package.py
```

The packager writes a new archive exclusively. Move a previous build to a private location before rebuilding. Review release-files.txt manually for added and removed paths. Inspect the ZIP contents and test extraction into a fresh folder. Check the notices again after dependency changes.

Submit focused pull requests with reproducible steps, tests, limitations and relevant English and Korean instructions. Contribute only work you can share under MIT. Exclude recordings, proprietary guides, keys, local databases, generated previews and unredacted logs. See [security](SECURITY.md) for private reporting.

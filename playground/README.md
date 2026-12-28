# Browser playground and guides

From the repository root with Python 3.11 or newer, run

```console
python -m pip install build Markdown
python -m build --wheel
python playground/build.py dist/speceq-1.0.0-py3-none-any.whl
python -m http.server 8000 --bind 127.0.0.1 --directory build/pages
```

Open [the local playground](http://127.0.0.1:8000/). The browser fetches
Pyodide 0.27.7 from jsDelivr and unpacks the locally built Python wheel
in a worker. Product inputs stay in the browser. The demo uses Python
without the native extension and limits query and title length.

For a release, select GitHub Actions as the Pages source, then dispatch
`pages.yml` at the release tag. The site includes one version per build.
The permanent documentation archive is the `docs/` directory on each Git tag.

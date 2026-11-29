# Verify the project and inspect an example

## Install and check

From the repository root, use Python 3.12. A fresh virtual environment keeps the check independent of other projects.

```bash
python -m venv .venv
# macOS or Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
```

The tests ensure the page has a title, the local stylesheet resolves, and every on-page navigation target exists exactly once.

## Browser checks

Run these from the repository root. GitHub Actions installs Chromium with its Linux system dependencies.

```sh
python -m pip install -r browser_tests/requirements.txt
python -m playwright install chromium
python -m unittest discover -s browser_tests -v
```

The tests start a local server and check keyboard navigation at 320 CSS pixels, the guide in forced colors with JavaScript off, and the downloaded fixture against its checksum. The browser does not make requests to linked external sites.

## Example

Start `python -m http.server 8000 --bind 127.0.0.1` from the root, then open the address in the README.

For a link or layout problem, include the section and browser. Project descriptions should distinguish published results from demonstrations.

For the full workflow and project context, see the [README](../README.md).

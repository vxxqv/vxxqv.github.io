"""Execute the exact commands from the portfolio's release verification guide."""

from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import urlopen


GUIDE = Path(__file__).resolve().parents[1] / "guides/release-verification/index.html"
RELEASE_HOST = "github.com"
RELEASE_PATH = "/vxxqv/cellmeta-receipt/releases/download/"


class Example(HTMLParser):
    def __init__(self, command_id):
        super().__init__()
        self.command_id = command_id
        self.in_commands = False
        self.commands = []
        self.assets = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "code" and attrs.get("id") == self.command_id:
            self.in_commands = True
        if tag == "a" and (url := attrs.get("href")):
            link = urlsplit(url)
            if link.scheme == "https" and link.netloc == RELEASE_HOST and link.path.startswith(RELEASE_PATH):
                filename = link.path.rsplit("/", 1)[-1]
                if filename in self.assets:
                    raise ValueError(f"Duplicate download for {filename}")
                self.assets[filename] = url

    def handle_endtag(self, tag):
        if tag == "code":
            self.in_commands = False

    def handle_data(self, data):
        if self.in_commands:
            self.commands.append(data)


def check():
    windows = sys.platform == "win32"
    example = Example("windows-commands" if windows else "linux-commands")
    example.feed(GUIDE.read_text(encoding="utf-8"))
    code = "".join(example.commands)
    wheels = [name for name in example.assets if name.endswith(".whl")]
    if not code or len(wheels) != 1 or set(example.assets) != {wheels[0], "SHA256SUMS.txt"}:
        raise ValueError("Expected one example wheel, its checksum file and a shell snippet")
    wheel = wheels[0]
    version = wheel.split("-", 2)[1]
    release_directories = {url.rsplit("/", 1)[0] for url in example.assets.values()}
    expected_release = f"https://{RELEASE_HOST}{RELEASE_PATH}v{version}"
    if release_directories != {expected_release}:
        raise ValueError("The wheel and checksum must be from the same named release")

    with TemporaryDirectory(prefix="release-guide-") as temp:
        root = Path(temp)
        for filename, url in example.assets.items():
            with urlopen(url, timeout=30) as response:
                (root / filename).write_bytes(response.read())
        script = root / ("example.ps1" if windows else "example.sh")
        script.write_text(code, encoding="utf-8", newline="\n")
        command = ["pwsh", "-NoProfile", "-NonInteractive", "-File"] if windows else ["bash"]
        runner = [*command, str(script)]
        result = subprocess.run(runner, cwd=root, capture_output=True, text=True, timeout=120)
        if result.returncode or f"cellmeta-receipt {version}" not in result.stdout.splitlines():
            raise RuntimeError(f"Documented install failed:\n{result.stdout}{result.stderr}")
        print(result.stdout.strip())

        tampered_dir = root / "tampered"
        tampered_dir.mkdir()
        (tampered_dir / wheel).write_bytes((root / wheel).read_bytes() + b"modified")
        (tampered_dir / "SHA256SUMS.txt").write_bytes((root / "SHA256SUMS.txt").read_bytes())
        tampered = subprocess.run(runner, cwd=tampered_dir, capture_output=True, text=True, timeout=20)
        if tampered.returncode == 0 or (tampered_dir / ".venv").exists():
            raise RuntimeError("A modified wheel passed the checksum or reached installation")
        print("Modified wheel rejected before installation.")

        tampered_sha = sha256((tampered_dir / wheel).read_bytes()).hexdigest()
        (tampered_dir / "SHA256SUMS.txt").write_text(f"{tampered_sha}  {wheel}\n", encoding="ascii")
        tampered = subprocess.run(runner, cwd=tampered_dir, capture_output=True, text=True, timeout=20)
        if tampered.returncode == 0 or (tampered_dir / ".venv").exists():
            raise RuntimeError("A replacement checksum hid a modified wheel")
        print("Modified wheel and replacement checksum rejected before installation.")


if __name__ == "__main__":
    check()

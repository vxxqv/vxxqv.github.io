"""Execute the exact commands from the portfolio's release verification guide."""

from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile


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


def check_source_archive():
    """Run the source guide against the public archived ZIP and one changed file."""
    html = GUIDE.read_text(encoding="utf-8")
    example = Example("source-archive-commands")
    example.feed(html)
    commands = [shlex.split(line) for line in "".join(example.commands).splitlines()]
    clone, verify = commands
    source_zip = "resultreview-v0.2.0-source.zip"
    skill_zip = "check-source-archive.zip"
    skill_root = "https://github.com/vxxqv/workflow-verification-skills/releases/download/v0.4.0/"
    source_url = f"https://zenodo.org/records/24665532/files/{source_zip}?download=1"
    if clone != ["git", "clone", "--branch", "v0.2.0", "--single-branch", "https://github.com/vxxqv/resultreview.git"]:
        raise ValueError("Expected the pinned ResultReview clone command")
    script = "check-source-archive/scripts/source_archive.py"
    if verify[:3] != ["python", script, source_zip]:
        raise ValueError("Expected to verify the named ZIP using the standalone skill")
    if source_url not in html or skill_root + skill_zip not in html:
        raise ValueError("The guide lost a pinned source ZIP or skill download link")

    def download(url):
        with urlopen(url, timeout=30) as response:
            return response.read()

    artifact = download(source_url)
    if sha256(artifact).hexdigest() != "08d2c857048f1904aa30f4a15667053c5741aadecf563c90af25e8f7d1b8f39f":
        raise ValueError("The Zenodo ZIP differs from the published ResultReview digest")

    skill = download(skill_root + skill_zip)
    checksums = download(skill_root + "SHA256SUMS.txt").decode("ascii").splitlines()
    expected = [line.split()[0] for line in checksums if line.split()[1:] == [skill_zip]]
    if expected != [sha256(skill).hexdigest()]:
        raise ValueError("The standalone skill ZIP differs from its release checksum")

    with TemporaryDirectory(prefix="release-source-") as directory:
        root = Path(directory)
        (root / source_zip).write_bytes(artifact)
        (root / skill_zip).write_bytes(skill)
        script_file = root / script
        script_file.parent.mkdir(parents=True)
        with ZipFile(root / skill_zip) as packaged:
            script_file.write_bytes(packaged.read(script))
        subprocess.run(clone, cwd=root, check=True, timeout=60)
        result = subprocess.run([sys.executable, *verify[1:]], cwd=root, check=True, capture_output=True, text=True, timeout=30)
        report = json.loads(result.stdout)
        if report["status"] != "exact" or report["counts"]["matched"] != 71:
            raise ValueError("The ResultReview release must compare exactly on all 71 files")
        print("The archived ResultReview ZIP matched all 71 tracked files.")

        modified = root / "changed.zip"
        with ZipFile(root / source_zip) as original, ZipFile(modified, "w") as changed:
            for item in original.infolist():
                content = original.read(item)
                if item.filename == "resultreview-v0.2.0/README.md":
                    content += b"\nArchive-only modification.\n"
                changed.writestr(item, content)
        modified_run = subprocess.run(
            [sys.executable, *verify[1:2], modified.name, *verify[3:]],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        if modified_run.returncode != 1:
            raise ValueError("The verifier did not reject the modified source ZIP")
        changed_report = json.loads(modified_run.stdout)
        if changed_report["details"] != [{"path": "README.md", "kind": "changed"}]:
            raise ValueError("The verifier did not identify the modified source file")
        print("A single changed source file was reported by name.")


if __name__ == "__main__":
    check()
    check_source_archive()

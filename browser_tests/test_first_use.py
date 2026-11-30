import functools
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
from threading import Thread
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
GUIDE_PATH = "/guides/single-cell-handoff/"
REVIEW_PATH = "/guides/receipt-review/"
VERIFICATION_PATH = "/guides/release-verification/"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class FirstUseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(QuietHandler, directory=ROOT)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.addClassCleanup(server.server_close)
        cls.base_url = f"http://127.0.0.1:{server.server_port}"
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        cls.addClassCleanup(worker.join, 5)
        cls.addClassCleanup(server.shutdown)

        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        browser_path = os.environ.get("PORTFOLIO_TEST_BROWSER")
        cls.browser = playwright.chromium.launch(executable_path=browser_path)
        cls.addClassCleanup(cls.browser.close)

    def page(self, width, **options):
        context = self.browser.new_context(viewport={"width": width, "height": 720}, **options)
        self.addCleanup(context.close)

        def block_external(route):
            url = urlsplit(route.request.url)
            if url.hostname == "127.0.0.1":
                route.continue_()
            else:
                route.abort()

        context.route("**/*", block_external)
        return context.new_page()

    def follow_skip_link(self, page):
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.get_by_role("main")).to_be_focused()

    def no_horizontal_overflow(self, page):
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))

    def test_mobile_keyboard_can_reach_the_handoff(self):
        page = self.page(320)
        self.assertTrue(page.goto(self.base_url + "/").ok)
        self.follow_skip_link(page)
        self.no_horizontal_overflow(page)
        toolkit = page.locator("#workflow-index")
        link = toolkit.get_by_role("link", name="Worked single-cell example")
        link.focus()
        page.keyboard.press("Enter")
        expect(page).to_have_url(self.base_url + GUIDE_PATH)
        expect(page.get_by_role("heading", name="Audit a single-cell handoff", level=1)).to_be_visible()
        self.no_horizontal_overflow(page)

    def test_homepage_separates_benchmark_destinations_and_focuses_software(self):
        page = self.page(320, java_script_enabled=False, forced_colors="active")
        self.assertTrue(page.goto(self.base_url + "/").ok)
        feature = page.locator("#openomicsbench")
        for label, href in (
            ("Try the browser demo", "https://vxxqv.github.io/openomicsbench/demo.html"),
            ("Benchmark catalog", "/openomicsbench/#collection"),
            ("Project overview", "/openomicsbench/"),
        ):
            expect(feature.get_by_role("link", name=label, exact=True)).to_have_attribute("href", href)

        page.get_by_role("link", name="Software", exact=True).press("Enter")
        expect(page).to_have_url(self.base_url + "/#software")
        expect(page.get_by_role("region", name="Software and simulations")).to_be_focused()
        expect(page.get_by_role("heading", name="Software and simulations")).to_have_css("outline-style", "solid")
        expect(page.get_by_role("heading", name="Find a research tool by task")).to_be_in_viewport()
        self.no_horizontal_overflow(page)

    def test_research_tool_choices_show_worked_examples_without_javascript(self):
        page = self.page(320, java_script_enabled=False, forced_colors="active")
        self.assertTrue(page.goto(self.base_url + "/#workflow-index").ok)
        index = page.get_by_role("navigation", name="Find a research tool by task")
        expect(index.get_by_text("no installation or files needed", exact=False)).to_be_visible()
        choices = (
            ("Check a model contrast", "Condition and batch", "Design and contrast CSVs", "omics-design-audit/#demo"),
            ("Compare HGNC releases", "approved gene symbol", "Results TSV", "hgnc-release-audit/#viewer"),
            ("Trace missing spots", "four-stage QC run", "roster TSVs", "spatial-qc-ledger/#ledger"),
            ("Check split overlap", "training and test sets", "Split assignment TSV", "donor-split-audit/#viewer"),
        )
        page.get_by_role("link", name="Software", exact=True).press("Enter")
        page.keyboard.press("Tab")
        software = page.get_by_role("region", name="Software and simulations")
        expect(software.get_by_role("link", name="Developer tools")).to_be_focused()
        page.keyboard.press("Tab")
        for name, sample, inputs, path in choices:
            with self.subTest(tool=name):
                link = index.get_by_role("link", name=name, exact=False)
                expect(link).to_be_focused()
                expect(link).to_have_css("outline-style", "solid")
                expect(link).to_contain_text(sample)
                expect(link).to_contain_text(inputs)
                expect(link).to_have_attribute("href", "https://vxxqv.github.io/" + path)
                self.assertGreaterEqual(link.bounding_box()["height"], 44)
            page.keyboard.press("Tab")
        expect(index.get_by_role("link", name="Worked single-cell example")).to_be_focused()
        self.no_horizontal_overflow(page)

    def test_guide_download_matches_published_manifest_without_javascript(self):
        page = self.page(1280, java_script_enabled=False, forced_colors="active")
        self.assertTrue(page.goto(self.base_url + GUIDE_PATH).ok)
        self.follow_skip_link(page)
        expect(page.get_by_role("heading", name="Where four counts changed")).to_be_visible()
        archive_link = page.get_by_role("link", name=re.compile(r"^Download the synthetic example"))
        archive_link.focus()
        with page.expect_download() as download:
            page.keyboard.press("Enter")
        self.assertEqual(download.value.suggested_filename, "single-cell-handoff-fixture.zip")
        checksum = (ROOT / GUIDE_PATH.strip("/") / "SHA256SUMS.txt").read_text(encoding="ascii").split()[0]
        self.assertEqual(hashlib.sha256(download.value.path().read_bytes()).hexdigest(), checksum)

    def test_workflow_and_captured_run_downloads_are_reachable_by_keyboard(self):
        page = self.page(320, java_script_enabled=False, forced_colors="active")
        self.assertTrue(page.goto(self.base_url + GUIDE_PATH).ok)
        page.get_by_role("link", name="Run with Nextflow").press("Enter")
        expect(page).to_have_url(self.base_url + GUIDE_PATH + "#nextflow-handoff")
        section = page.get_by_role("region", name="Run the Nextflow workflow")
        expect(section).to_be_focused()
        page.keyboard.press("Tab")
        link = section.get_by_role("link", name="Download the runnable Nextflow source (ZIP)")
        expect(link).to_be_focused()
        expect(link).to_have_css("outline-style", "solid")
        with page.expect_download() as download:
            page.keyboard.press("Enter")
        path = "single-cell-handoff-nextflow.validation.json"
        response = page.request.get(self.base_url + GUIDE_PATH + path)
        self.assertTrue(response.ok)
        report = response.json()
        self.assertEqual(download.value.suggested_filename, report["crate"])
        self.assertEqual(hashlib.sha256(download.value.path().read_bytes()).hexdigest(), report["sha256"])
        for name in (
            "Workflow validation and checksum (JSON)", "Passing Linux run",
            "Nextflow example and commands", "Download the captured run",
        ):
            page.keyboard.press("Tab")
            expect(page.get_by_role("link", name=name)).to_be_focused()
        self.no_horizontal_overflow(page)

    def test_handoff_replay_controls_show_exact_changes_and_independent_binding(self):
        page = self.page(320, forced_colors="active", reduced_motion="reduce")
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        self.assertTrue(page.goto(self.base_url + GUIDE_PATH).ok)
        page.get_by_role("link", name="Try the browser replay").press("Enter")
        replay = page.get_by_role("region", name="Try the handoff in your browser")
        expect(replay).to_be_focused()
        expect(replay.get_by_text("All 15 labeled counts and their totals match.")).to_be_visible()
        matrix = replay.get_by_role("table", name=re.compile(r"^Counts by feature"))
        expect(matrix.locator("tfoot tr").get_by_role("cell")).to_have_text(["3", "8", "0", "6", "8", "25"])

        page.keyboard.press("Tab")
        expect(replay.get_by_role("radio", name="Matched export")).to_be_focused()
        page.keyboard.press("ArrowRight")
        drift = replay.get_by_role("radio", name="Count drift")
        expect(drift).to_be_focused()
        expect(drift).to_be_checked()
        expect(drift.locator("..")).to_have_css("outline-style", "solid")
        expect(replay.get_by_text("4 of 15 entries differ. All feature and observation totals match.")).to_be_visible()
        expect(matrix.locator(".replay-change")).to_have_text(["1 → 2", "6 → 5", "5 → 4", "2 → 3"])
        expect(matrix.locator("tbody tr td:last-child")).to_have_text(["10", "15", "0"])
        expect(matrix.locator("tfoot tr").get_by_role("cell")).to_have_text(["3", "8", "0", "6", "8", "25"])

        page.keyboard.press("Tab")
        expect(replay.get_by_role("radio", name="Match by ID")).to_be_focused()
        expect(replay.get_by_text("All 5 rows attach to the matching observation.")).to_be_visible()
        page.keyboard.press("ArrowRight")
        expect(replay.get_by_role("radio", name="Assign by position")).to_be_checked()
        expect(replay.get_by_text("5 of 5 rows attach to a different observation.")).to_be_visible()
        binding = replay.get_by_role("table", name="Metadata pairs in the exported matrix order")
        expect(binding.locator("tbody tr td:first-of-type")).to_have_text(["O-B", "O-D", "O-C", "O-A", "O-empty"])
        expect(binding.get_by_role("cell", name="Mismatch", exact=True)).to_have_count(5)
        expect(drift).to_be_checked()
        self.no_horizontal_overflow(page)
        self.assertTrue(replay.evaluate("root => [...root.querySelectorAll('table')].every(t => t.scrollWidth <= t.clientWidth)"))
        self.assertTrue(requests)
        self.assertEqual({urlsplit(url).hostname for url in requests}, {"127.0.0.1"})

    def test_handoff_replay_falls_back_to_the_static_example_without_javascript(self):
        page = self.page(320, java_script_enabled=False, forced_colors="active")
        self.assertTrue(page.goto(self.base_url + GUIDE_PATH).ok)
        page.get_by_role("link", name="Try the browser replay").press("Enter")
        replay = page.get_by_role("region", name="Try the handoff in your browser")
        expect(replay).to_be_focused()
        expect(replay.get_by_role("radio")).to_have_count(0)
        expect(replay.get_by_role("link", name="metadata binding result")).to_have_attribute("href", "#observation-binding")
        page.keyboard.press("Tab")
        counts = replay.get_by_role("link", name="four count changes")
        expect(counts).to_be_focused()
        page.keyboard.press("Enter")
        expect(page).to_have_url(self.base_url + GUIDE_PATH + "#changed-counts")
        expect(page.get_by_role("heading", name="Where four counts changed")).to_be_in_viewport()
        self.no_horizontal_overflow(page)

    def test_receipt_review_keyboard_jump_in_forced_colors(self):
        page = self.page(320, java_script_enabled=False, forced_colors="active")
        self.assertTrue(page.goto(self.base_url + "/").ok)
        index = page.locator("#workflow-index")
        guide = index.get_by_role("link", name="When a receipt needs review")
        guide.focus()
        page.keyboard.press("Enter")
        expect(page).to_have_url(self.base_url + REVIEW_PATH)
        self.follow_skip_link(page)
        expect(page.get_by_role("heading", name="When a receipt needs review", level=1)).to_be_visible()
        jump = page.get_by_role("navigation", name="Receipt tools").get_by_role("link", name="Split assignments")
        jump.focus()
        expect(jump).to_have_css("outline-style", "solid")
        page.keyboard.press("Enter")
        expect(page).to_have_url(self.base_url + REVIEW_PATH + "#donor")
        expect(page.get_by_role("heading", name="Donor Split Audit")).to_be_focused()
        expect(page.get_by_role("link", name="Missing fields on lines 14–16")).to_have_attribute(
            "href", "https://vxxqv.github.io/donor-split-audit/examples/unresolved.json"
        )
        self.no_horizontal_overflow(page)

    def test_release_verification_keyboard_steps_fit_mobile(self):
        page = self.page(320, java_script_enabled=False, forced_colors="active")
        self.assertTrue(page.goto(self.base_url + "/").ok)
        guide = page.locator("#workflow-index").get_by_role("link", name="Verify or cite a tool release")
        guide.focus()
        page.keyboard.press("Enter")
        expect(page).to_have_url(self.base_url + VERIFICATION_PATH)
        self.follow_skip_link(page)
        example = page.get_by_role("link", name="Try a verified install")
        example.focus()
        page.keyboard.press("Enter")
        expect(page).to_have_url(self.base_url + VERIFICATION_PATH + "#example")
        expect(page.get_by_role("heading", name=re.compile(r"^Try it with CellMeta Receipt v"))).to_be_focused()
        for title, code in (("Windows PowerShell", "windows-commands"), ("Linux Bash", "linux-commands")):
            summary = page.get_by_text(title, exact=True)
            summary.focus()
            expect(summary).to_have_css("outline-style", "solid")
            page.keyboard.press("Enter")
            expect(page.locator("#" + code)).to_be_visible()
            self.no_horizontal_overflow(page)

        archive = page.get_by_role("link", name="Compare a source archive with Git")
        archive.focus()
        page.keyboard.press("Enter")
        expect(page).to_have_url(self.base_url + VERIFICATION_PATH + "#source-archive")
        expect(page.get_by_role("heading", name="Compare an archived source ZIP with Git")).to_be_focused()
        expect(page.locator("#source-archive-commands")).to_contain_text("--commit 51ff9952")
        expect(page.get_by_role("link", name="ResultReview 0.2.0 source ZIP")).to_be_visible()
        self.no_horizontal_overflow(page)

    def test_version_citation_follows_install_links_in_the_keyboard_order(self):
        page = self.page(320, java_script_enabled=False, forced_colors="active")
        self.assertTrue(page.goto(self.base_url + VERIFICATION_PATH).ok)
        page.get_by_role("link", name="Find a release or citation").press("Enter")
        expect(page.get_by_role("heading", name="Download and citation links")).to_be_focused()
        for label in ("Omics Design Audit release assets", "Install Omics Design Audit", "Cite v0.2.0 of Omics Design Audit"):
            page.keyboard.press("Tab")
            expect(page.get_by_role("link", name=label, exact=True)).to_be_focused()
        citation = page.get_by_role("link", name="Cite v0.2.0 of Omics Design Audit", exact=True)
        expect(citation).to_have_attribute("href", "https://doi.org/10.5281/zenodo.24664339")
        expect(citation).to_have_css("outline-style", "solid")
        self.no_horizontal_overflow(page)


if __name__ == "__main__":
    unittest.main()

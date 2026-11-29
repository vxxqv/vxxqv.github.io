# vxxqv.github.io

[![Repository checks](https://github.com/vxxqv/vxxqv.github.io/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vxxqv/vxxqv.github.io/actions/workflows/ci.yml)

[Verification and examples](docs/verification.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

[Live research portfolio](https://vxxqv.github.io/)

Source for Vivaan Patni’s research portfolio. The homepage features OpenOmicsBench with a preview of its browser-based comparison, followed by versioned research archives and simulation software. GitHub Pages serves the static site from the repository root.

## Preview the site locally

The portfolio uses static HTML and CSS. From the repository root, start Python's local web server.

```bash
python -m http.server 8000 --bind 127.0.0.1
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) and try the Benchmark, Research, and Software navigation links. The Software section and footer link to Developer tools. Use `Ctrl+C` to stop the server. The homepage preview is local and the [browser demo](https://vxxqv.github.io/openomicsbench/demo.html) runs on the separately published OpenOmicsBench site.

## Update a project listing

Edit [index.html](index.html) for the content and links, or [style.css](style.css) for the layout. Preview the change locally, then open a pull request. GitHub Pages publishes from `main`.

## License

The [MIT License](LICENSE) covers the original site source and its software documentation. Linked projects, figures, and data retain their own terms.

# vxxqv.github.io

[![Repository checks](https://github.com/vxxqv/vxxqv.github.io/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vxxqv/vxxqv.github.io/actions/workflows/ci.yml)

[Verification and examples](docs/verification.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

[Live research portfolio](https://vxxqv.github.io/)

Source for Vivaan Patni’s research portfolio. The site presents OpenOmicsBench, research software, and versioned research archives, with previews based on existing project material. GitHub Pages serves the static site from the repository root.

## Preview the site locally

The portfolio uses static HTML and CSS. From the repository root, start Python's local web server.

```bash
python -m http.server 8000 --bind 127.0.0.1
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) and try the Research and Software navigation links. Use `Ctrl+C` to stop the server. OpenOmicsBench is published from a separate repository, so its [live demo](https://vxxqv.github.io/openomicsbench/) is available on the deployed site.

## Update a project listing

Edit [index.html](index.html) for the content and links, or [style.css](style.css) for the layout. Preview the change locally, then open a pull request. GitHub Pages publishes from `main`.

## License

The [MIT License](LICENSE) covers the original site source and its software documentation. Linked projects, figures, and data retain their own terms.

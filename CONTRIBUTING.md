# Contributing

Thanks for your interest in contributing to NeuroTab OS.

## Getting Started

1. Fork the repository
2. Clone your fork
3. Create a feature branch: `git checkout -b feature/your-feature`
4. Install dependencies: `pip install -r requirements.txt`
5. Run the optimizer to verify your setup: `python run.py`

## Development Guidelines

- **Test on real browser sessions** — open 20+ tabs across Chrome/Edge and verify the optimizer handles them correctly
- **Don't break standalone mode** — the optimizer must work without the extension installed
- **Preserve tab state** — never use APIs that could cause a tab to reload, crash, or lose data
- **Measure before and after** — memory optimization changes should include before/after measurements
- **Keep the Python footprint low** — avoid heavy dependencies; we're a memory optimizer, we shouldn't waste memory ourselves

## Code Style

- Python 3.8+ compatible
- No external formatting tools enforced — just keep it consistent with existing code
- Type hints where they clarify intent
- Docstrings on public methods

## What We're Looking For

### High Impact
- **Linux support** — `madvise(MADV_COLD)` / `madvise(MADV_PAGEOUT)` based trimming
- **macOS support** — `madvise` + process priority via `setpriority`
- **Firefox support** — adapt process discovery for `firefox.exe` and its content processes
- **System tray UI** — cross-platform tray icon (pystray) with quick stats

### Medium Impact
- Better standalone scoring without extension (window title parsing, heuristics)
- Improved anti-thrash algorithms
- Per-domain priority rules (user-configurable)
- Notification on large memory reclamation events

### Always Welcome
- Bug fixes
- Performance improvements
- Documentation improvements
- Test coverage

## Pull Request Process

1. Describe what you changed and why
2. Include before/after measurements if it's a performance change
3. Test with at least Chrome or Edge on Windows
4. Keep PRs focused — one feature or fix per PR

## Reporting Issues

- Include your OS version, Python version, and browser
- Include the output of `python run.py` if relevant
- For memory-related issues, include system RAM and number of open tabs

<div align="center">

<img src="docs/banner.png" alt="PDF Studio - Every Document. Perfectly Managed." width="100%">

A local desktop PDF & document workspace for Windows 10/11, in English and Arabic.

![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-2457D6)
![Python](https://img.shields.io/badge/python-3.11-2457D6)
![UI](https://img.shields.io/badge/UI-PySide6-2457D6)

**[العربية](README.ar.md)** · [Features](#features) · [Screenshots](#screenshots) · [Install](#install)

</div>

## Features
- **PDF tools:** merge, split, extract, delete, reorder, rotate, crop, organize, compress, page numbers, watermarks.
- **Reader and editor:** search, highlight, comments, shapes, image overlays, undo/redo.
- **OCR:** Arabic and English, deskew and orientation detection, searchable PDF.
- **Converter:** PDF to Word, Excel, PowerPoint and images; Office, images and HTML to PDF.
- **AI assistant (optional):** chat with page citations, summaries, translation, data extraction. Local or cloud.
- **Library, automation and batch processing, history.**
- **Protection:** AES-256 passwords, permanent redaction, metadata removal, signature verification.
- Core PDF tools work offline. Light and dark themes, full right-to-left layout.

## Screenshots
<table>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/home-light.png" alt="Dashboard"><br><b>Dashboard</b></td>
<td width="50%" align="center"><img src="docs/screenshots/tools.png" alt="PDF Tools"><br><b>PDF Tools</b></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/editor.png" alt="Reader & Editor"><br><b>Reader & Editor</b></td>
<td width="50%" align="center"><img src="docs/screenshots/ocr.png" alt="OCR (Arabic & English)"><br><b>OCR (Arabic & English)</b></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/converter.png" alt="Document Converter"><br><b>Document Converter</b></td>
<td width="50%" align="center"><img src="docs/screenshots/ai-assistant.png" alt="AI Assistant"><br><b>AI Assistant</b></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/library.png" alt="Document Library"><br><b>Document Library</b></td>
<td width="50%" align="center"><img src="docs/screenshots/automation.png" alt="Automation Center"><br><b>Automation Center</b></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/protect.png" alt="Sign & Protect"><br><b>Sign & Protect</b></td>
<td width="50%" align="center"><img src="docs/screenshots/home-dark.png" alt="Dark Mode"><br><b>Dark Mode</b></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/home-arabic-dark.png" alt="Arabic, Dark Mode"><br><b>Arabic, Dark Mode</b></td>
<td width="50%" align="center"><img src="docs/screenshots/tools-arabic.png" alt="Arabic, right-to-left"><br><b>Arabic, right-to-left</b></td>
</tr>
</table>

## Install
Download `PDFStudio-Setup-1.0.0.exe` from the **Releases** page and run it (per user, no administrator rights). The installer is **not code-signed**, so
Windows SmartScreen may warn: *More info > Run anyway*. Uninstall from Windows Settings; your documents and
`%APPDATA%\PDFStudio` (settings, history, library index) are kept.

## What is bundled and what is not
| Component | Bundled | Needed for | How it is found |
|---|---|---|---|
| Python, Qt, PDF/Office libraries, fonts, icons | yes | everything | - |
| Arabic, English and orientation OCR data | yes | OCR | used automatically |
| Tesseract OCR engine | **no** | OCR | Settings path, `PATH`, `Program Files\Tesseract-OCR` |
| LibreOffice | **no** | DOCX/XLSX/PPTX to PDF | Settings path, `PATH`, `Program Files\LibreOffice` |
| Ollama + a model | **no** | offline AI | `http://127.0.0.1:11434` |

- Tesseract: https://github.com/tesseract-ocr/tesseract/releases
- LibreOffice: https://www.libreoffice.org/download/

## AI setup
Without a provider you still get passage search with page numbers, extractive summaries, pattern and table
extraction, and document comparison. These are labelled as non-AI.
- **Local:** install Ollama, run `ollama pull <model>`, then Settings > AI provider > Local, enter the model name.
  For better retrieval also pull an embedding model and enter it. Arabic quality depends on the model.
- **Cloud (optional):** OpenAI-compatible or Anthropic. Enter the model name and API key. The key is stored in
  Windows Credential Manager. Document text is sent to that service, and the app asks first.

## Develop and build
Requires Python 3.11 64-bit; NSIS for the installer.
```
scripts\setup.bat    create .venv and install dependencies
scripts\run.bat      start from source
scripts\build.bat    tests, PyInstaller (PDFStudio.spec), smoke test, installer
scripts\clean.bat    remove build output
```

## Architecture
`app/ui` (Qt Widgets) → `app/services`, `app/automation`, `app/ai` → `app/engines` (no Qt). Every file operation is
declared once in `app/engines/registry.py`; tool screens, batch and workflows are generated from it.
Long jobs run in **separate processes** (MuPDF is not thread-safe, and a process can be cancelled safely).
Results are staged and only complete files are published; existing files are never overwritten by tools.

## Testing status
- Linux: 42 automated tests pass, including LibreOffice conversions and Arabic OCR.
- Windows build of Python under Wine 9: 39 pass, 3 skipped (LibreOffice absent). The installer installed and the
  installed app opened under Wine.
- **Not yet tested on real Windows**, including: Windows 10/11 rendering and scaling, file dialogs, drag and drop,
  Office conversion, Follow Windows Theme, uninstall.
- AI providers were tested against a fake server speaking the Ollama/OpenAI formats, **not with a real model**.
  The Anthropic format has no automated test.
- The interactive editor dialogs, library and settings screens have limited or no automated coverage.

## Limitations
- Editing adds overlays and annotations. "Replace text" removes and re-draws text; it does not reflow paragraphs.
- PDF to DOCX/XLSX/PPTX reconstructs content; complex layouts differ. Scans need OCR first.
- HTML to PDF: static HTML/CSS only, no JavaScript or remote resources.
- Digital signatures can be verified (integrity, not trust chain revocation); the app cannot create them.
- Visual signatures are pictures and carry no legal validity by themselves.
- Redaction removes matching text, image pixels and drawings; check the result, especially for scans
  (OCR first) and text split in unusual ways. The editor's area redaction does not strip metadata.
- Document translation keeps layout approximately and needs an AI provider.
- Without an embedding model, chat finds passages by words, so a question in Arabic may miss English text.
- Shortcuts are fixed. Updates: an optional version check only; nothing is downloaded.
- The editor renders and searches on the interface thread; very large documents may pause briefly.
- pypdf, pdfplumber and ReportLab from the original brief are not used: PyMuPDF covers those jobs.

## Troubleshooting
| Symptom | Fix |
|---|---|
| "Tesseract OCR is not installed" | Install it, or set the program path in Settings |
| "LibreOffice could not convert" | Open the file in LibreOffice to check it; remove its password |
| Permission denied | Close the file in other programs; choose another output folder |
| Cannot reach the AI server | Start Ollama; check the address and model name |
| Text not found / cannot redact | The page is a scan: run OCR first |
| App does not start | Check `%APPDATA%\PDFStudio\pdfstudio.log` |

## License
PDF Studio is released under the [GNU AGPL v3.0](LICENSE).

Third-party components keep their own licences:
| Component | Licence |
|---|---|
| PyMuPDF | AGPL-3.0 (or commercial from Artifex) |
| Qt / PySide6 | LGPL-3.0 |
| Tesseract language data | Apache-2.0 |
| Lucide icons | ISC |
| Inter, IBM Plex Sans Arabic | SIL OFL 1.1 |

Other Python dependencies are listed in `requirements.txt`, each under its own licence.

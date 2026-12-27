# office — module index

Office 2026-style editors mounted by `../office_viewer.ts`. Each module is a real
document engine (read → edit → save back to the opened file); `chrome.ts` is the shared
window chrome (title bar, ribbon, popovers, find bar, status bar, zoom), and the
`*_writer.ts` / `pptx_text.ts` modules perform in-package OOXML writes with JSZip.

| File | Purpose |
|---|---|
| [chrome.md](chrome.md) | 34 exports |
| [docx_writer.md](docx_writer.md) | 10 exports |
| [excel.md](excel.md) | 1 exports |
| [formula.md](formula.md) | 9 exports |
| [pptx.md](pptx.md) | 1 exports |
| [pptx_deck.md](pptx_deck.md) | 24 exports |
| [pptx_text.md](pptx_text.md) | 11 exports |
| [pptx_slides.md](pptx_slides.md) | 26 exports |
| [word.md](word.md) | 2 exports |
| [xlsx_writer.md](xlsx_writer.md) | 3 exports |
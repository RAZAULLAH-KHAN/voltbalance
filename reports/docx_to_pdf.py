"""Open the DOCX in Microsoft Word (COM), update all fields (TOC, captions, page numbers), save, export PDF."""

import sys
from pathlib import Path

import win32com.client


def convert(docx: Path) -> Path:
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(docx.resolve()))
        doc.Fields.Update()
        for i in range(1, doc.TablesOfContents.Count + 1):
            doc.TablesOfContents(i).Update()
        doc.Fields.Update()
        for i in range(1, doc.TablesOfContents.Count + 1):   # second pass: captions are numbered now
            doc.TablesOfContents(i).Update()
        doc.Save()
        pdf = docx.with_suffix(".pdf")
        doc.ExportAsFixedFormat(str(pdf.resolve()), 17)  # wdExportFormatPDF
        pages = doc.ComputeStatistics(2)  # wdStatisticPages
        doc.Close(False)
        print(f"pdf: {pdf} ({pages} pages)")
        return pdf
    finally:
        word.Quit()


if __name__ == "__main__":
    convert(Path(sys.argv[1]))

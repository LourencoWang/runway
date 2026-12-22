# PDF lab

Tests the reader that gets balance sheets out of scanned accounts (`assets/pdf-reader.js`) on thousands of real filings.

- **marked**: companies that filed electronically. Companies House also keeps a PDF of those accounts, and the electronic
  figures (from the project's accounts archive) say what the right answers are, so the reader is marked automatically.
- **pdfonly**: companies whose accounts exist only as a PDF. There is no answer sheet; the reader's own cross-checks apply.

Every company is put in the **practice** or **exam** group by the SHA-256 of `pdf-lab|` + its number (last 1 in 5: exam),
before any result is seen. Rules are improved on practice only; exam results are looked at only to report how well it reads.

`make_list.py` picks the companies, `run.py` reads them on the live website in a browser, `mark.py` marks the answers.
`.github/workflows/pdf-lab.yml` runs it by hand. Results go to the `pdf-lab-data` branch: words and positions from balance
sheet pages only, cut off above the signatures, so no directors' names are stored.

# Step 13 · IROS-style manuscript

Open `main.pdf` for the compiled English manuscript. The source starts at `main.tex`. The source ZIP contains the class, bibliography, figures and generated data macros required for compilation.

## Build

On Overleaf, upload the source ZIP, set the main document to `main.tex` and select pdfLaTeX. On Windows with MiKTeX or TeX Live, open PowerShell in the extracted source directory and run the following.

~~~powershell
pdflatex -interaction=nonstopmode -halt-on-error main.tex
bibtex main
pdflatex -interaction=nonstopmode -halt-on-error main.tex
pdflatex -interaction=nonstopmode -halt-on-error main.tex
~~~

The delivered PDF was built using Tectonic. An equivalent Tectonic build is:

~~~powershell
tectonic --keep-logs --keep-intermediates main.tex
~~~

## Check the data

Place the official Step 12 ZIP next to the extracted source directory. The audit uses the exact ZIP hash and checks the inherited Step 11 payload, qualified totals, paired observations, selected trace milestones and the N4 lower bounds.

~~~powershell
py -3.13 -B .\audit.py --zip '..\C9A-Step12-Ablation-Windows.zip' --tables-only
~~~

To regenerate the figures too, use Pillow and Arial, then omit `--tables-only`.

~~~powershell
py -3.13 -m pip install Pillow
py -3.13 -B .\audit.py --zip '..\C9A-Step12-Ablation-Windows.zip'
~~~

`numbers.tex` holds the table rows and manuscript macros. `audit.json` lists the hashes of the numerical sources. The two figures are generated from the archived run and replay CSVs. The audit runs without re-executing policies or accessing new test data.

## Before a conference submission

Replace the author block with names, affiliations and contact details confirmed by the team. Confirm authorship and artifact release terms, and add the group's permanent artifact URL when available. Use the edition-specific PaperCept upload instructions and run its compliance check. The draft uses the official IEEE RAS PaperCept `ieeeconf` class with the US Letter conference option. The six-page target follows a recent IROS call. Check the target edition's author guidelines for final page size and rules.

[IEEE RAS PaperCept class and template](https://ras.papercept.net/conferences/support/tex.php) · [Recent IROS call](https://2025.ieee-iros.org/CallForPapersv2) · [IROS 2027 event](https://2027.ieee-iros.org/) · [IEEE RAS disclosure guidance](https://www.ieee-ras.org/publications/guidelines-for-generative-ai-usage/)

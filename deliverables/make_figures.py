"""Render code and test-output screenshots for the report and slides.

Run from the repository root:  python deliverables/make_figures.py
Writes PNGs to deliverables/figures/.
"""

import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pygments import highlight
from pygments.formatters import ImageFormatter
from pygments.lexers import PythonLexer

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "deliverables" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
MONO = "/System/Library/Fonts/Menlo.ttc"


def code_image(path: str, first: int, last: int, out: str) -> None:
    lines = (ROOT / path).read_text().splitlines()[first - 1:last]
    code = "\n".join(lines)
    png = highlight(code, PythonLexer(), ImageFormatter(
        style="github-dark", font_name="Menlo", font_size=22, line_numbers=True,
        line_number_start=first, line_number_bg="#161b22", line_number_fg="#6e7681",
        line_pad=6, image_pad=24))
    (OUT / out).write_bytes(png)


def terminal_image(text: str, out: str, title: str) -> None:
    font = ImageFont.truetype(MONO, 22)
    lines = text.rstrip("\n").splitlines()
    w = max(font.getlength(line) for line in lines) + 60
    lh = 30
    h = lh * len(lines) + 90
    img = Image.new("RGB", (int(w), h), "#0d1117")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 44], fill="#161b22")
    for i, c in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        d.ellipse([18 + i * 26, 14, 34 + i * 26, 30], fill=c)
    d.text((110, 10), title, font=font, fill="#8b949e")
    y = 64
    for line in lines:
        color = "#c9d1d9"
        if "PASSED" in line or " passed" in line:
            color = "#3fb950"
        elif "FAILED" in line or "failed" in line:
            color = "#f85149"
        elif line.startswith("$"):
            color = "#58a6ff"
        d.text((30, y), line, font=font, fill=color)
        y += lh
    img.save(OUT / out)


def main() -> None:
    py = sys.executable
    tests = subprocess.run([py, "-m", "pytest", "-v", "-p", "no:warnings", "--no-header"],
                           cwd=ROOT, capture_output=True, text=True).stdout
    tests = tests.replace("tests/", "")
    keep = [ln for ln in tests.splitlines() if "::" in ln or "passed" in ln or "failed" in ln]
    terminal_image("$ python -m pytest -v\n" + "\n".join(keep), "tests_pytest.png", "pytest")

    summary = (ROOT / "results" / "summary.md").read_text().splitlines()
    table = [ln for ln in summary if ln.startswith("|")]
    terminal_image("$ python -m src.run_all\n1/5 Cleaning data\n2/5 Infinite-capacity plan and overload analysis\n"
                   "3/5 Dispatching: ERP plan as executed, EDD, SPT\n4/5 CP-SAT\n5/5 Metrics and charts\n\n"
                   + "\n".join(table), "run_all_output.png", "python -m src.run_all")

    code_image("src/cpsat_scheduler.py", 94, 125, "code_cpsat_model.png")
    code_image("src/lower_bound.py", 39, 71, "code_lower_bound.png")
    code_image("src/validate.py", 23, 63, "code_validator.png")


if __name__ == "__main__":
    main()

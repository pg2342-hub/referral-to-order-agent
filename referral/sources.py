"""Load one referral: every fax that came in for it, page by page, as files and as plain text."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "data" / "cases"
FAX_HEADER = re.compile(r"(\d{2})/(\d{2})/(\d{4}) \d{2}:\d{2}")
PATIENT_LINE = re.compile(r"Patient: (.+?)\s+DOB: (\d{2}/\d{2}/\d{4})")


def norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("≥", ">=").replace("≤", "<=")
    s = re.sub(r"\s*:\s*", ": ", s)
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class Referral:
    id: str
    faxes: dict[str, Path] = field(default_factory=dict)
    pages: dict[str, list[str]] = field(default_factory=dict)  # fax file name -> text of each page

    @classmethod
    def load(cls, case_id: str, root: Path = CASES) -> "Referral":
        d = root / case_id
        faxes = {p.name: p for p in sorted(d.glob("*.pdf"))}
        pages = {n: [pg.extract_text() or "" for pg in PdfReader(p).pages] for n, p in faxes.items()}
        return cls(case_id, faxes, pages)

    @property
    def received(self) -> date | None:
        """The day the last fax arrived, from the fax header on its first page."""
        days = []
        for texts in self.pages.values():
            m = FAX_HEADER.search(texts[0]) if texts else None
            if m:
                days.append(date(int(m.group(3)), int(m.group(1)), int(m.group(2))))
        return max(days) if days else None

    def page_text(self, source: str, page: int) -> str | None:
        texts = self.pages.get(source)
        if not texts or not isinstance(page, int) or not 1 <= page <= len(texts):
            return None
        return texts[page - 1]

    def contains(self, source: str, page: int, quote: str) -> bool:
        text = self.page_text(source, page)
        return bool(text) and bool(quote.strip()) and norm(quote) in norm(text)

    def patient_on_page(self, source: str, page: int) -> tuple[str, str] | None:
        """The name and DOB printed on a page's patient line, if it has one."""
        text = self.page_text(source, page) or ""
        m = PATIENT_LINE.search(text)
        return (m.group(1).strip(), m.group(2)) if m else None

    def referral_patient(self) -> tuple[str, str] | None:
        """The patient this referral is for: the patient line on the written order, else the first page that has one."""
        for name, texts in self.pages.items():
            for i, t in enumerate(texts, 1):
                if "WRITTEN ORDER" in t.upper() and self.patient_on_page(name, i):
                    return self.patient_on_page(name, i)
        for name, texts in self.pages.items():
            for i in range(1, len(texts) + 1):
                if self.patient_on_page(name, i):
                    return self.patient_on_page(name, i)
        return None

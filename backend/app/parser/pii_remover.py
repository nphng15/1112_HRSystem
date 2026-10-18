import re
from typing import Dict, Tuple, List, Optional


class PIIRemover:
    def __init__(
        self,
        mask_email: bool = True,
        mask_phone: bool = True,
        mask_url: bool = True,
        mask_dob: bool = True,
        mask_name: bool = True,
        mask_location: bool = True,
        mask_college: bool = True
    ):
        self.mask_email = mask_email
        self.mask_phone = mask_phone
        self.mask_url = mask_url
        self.mask_dob = mask_dob
        self.mask_name = mask_name
        self.mask_location = mask_location
        self.mask_college = mask_college

        self.email_pattern = re.compile(
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            re.IGNORECASE
        )

        self.phone_pattern = re.compile(
            r'(?:\+?\d{1,3}[-.\s]?)?\(?\d{2,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{3,4}\b'
        )

        self.url_pattern = re.compile(
            r'https?://(?:www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b(?:[-a-zA-Z0-9()@:%_\+.~#?&//=]*)'
            r'|'
            r'(?:www\.)?linkedin\.com/in/[-a-zA-Z0-9_]+'
            r'|'
            r'(?:www\.)?github\.com/[-a-zA-Z0-9_]+',
            re.IGNORECASE
        )

        self.dob_pattern = re.compile(
            r'\b(?:dob|date of birth|born|birthday)\s*[:\-]?\s*(?:\d{1,2}[\/\.-]\d{1,2}[\/\.-]\d{2,4}|\d{4}[\/\.-]\d{1,2}[\/\.-]\d{1,2}|[A-Za-z]+\s+\d{1,2},?\s+\d{4})\b'
            r'|'
            r'\b\d{1,2}[\/\.-]\d{1,2}[\/\.-](?:19|20)\d{2}\b',
            re.IGNORECASE
        )

        self.name_header_patterns = [
            (re.compile(r'(Name\s*[:\-]\s*)([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})', re.IGNORECASE), r'\1[NAME]'),
            (re.compile(r'(Resume\s+of\s+)([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})', re.IGNORECASE), r'\1[NAME]'),
            (re.compile(r'(Curriculum\s+Vitae\s*[\-:]?\s*)([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})', re.IGNORECASE), r'\1[NAME]'),
        ]

        self.college_pattern = re.compile(
            r'\b(?:University|College|Institute|Polytechnic|Academy)\s+of\s+[A-Za-z\s]+'
            r'|'
            r'\b[A-Za-z\s]+\s+(?:University|College|Institute|Polytechnic|Academy)\b',
            re.IGNORECASE
        )

        self.location_pattern = re.compile(
            r'(Address|Location|City|Residence)\s*[:\-]\s*([^\n,]+,\s*[^\n,]+(?:\s*\d{5})?)',
            re.IGNORECASE
        )

    def remove_pii(self, text: str) -> str:
        if not text or not isinstance(text, str):
            return ""

        anonymized = text

        if self.mask_email:
            anonymized = self.email_pattern.sub("[EMAIL]", anonymized)

        if self.mask_url:
            anonymized = self.url_pattern.sub("[URL]", anonymized)

        if self.mask_phone:
            def phone_replacer(match):
                val = match.group(0).strip()
                digit_count = sum(c.isdigit() for c in val)
                if digit_count >= 7:
                    return "[PHONE]"
                return val

            anonymized = self.phone_pattern.sub(phone_replacer, anonymized)

        if self.mask_dob:
            anonymized = self.dob_pattern.sub("[DATE_OF_BIRTH]", anonymized)

        if self.mask_name:
            for pat, repl in self.name_header_patterns:
                anonymized = pat.sub(repl, anonymized)

        if self.mask_location:
            anonymized = self.location_pattern.sub(r'\1: [LOCATION]', anonymized)

        if self.mask_college:
            anonymized = self.college_pattern.sub("[COLLEGE]", anonymized)

        return anonymized


def anonymize_cv(text: str) -> str:
    remover = PIIRemover()
    return remover.remove_pii(text)


if __name__ == "__main__":
    sample_cv = """
    CURRICULUM VITAE - JOHN MICHAEL DOE
    Name: John Michael Doe
    Email: john.m.doe@gmail.com
    Phone: +1 (555) 234-5678 or 0912-345-678
    LinkedIn: https://linkedin.com/in/john-doe-data-sci
    GitHub: https://github.com/johndoe
    DOB: 15/08/1994
    Location: New York City, NY 10001
    Education: Bachelor of Science in Computer Science, Stanford University (2012-2016).
    Summary: Data Scientist specialized in Natural Language Processing and Multi-Agent AI systems.
    """
    
    remover = PIIRemover()
    result = remover.remove_pii(sample_cv)
    
    print("=== RAW INPUT CV ===")
    print(sample_cv.strip())
    print("\n=== ANONYMIZED CV (PII REMOVED) ===")
    print(result.strip())

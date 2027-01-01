"""Unit tests cho PIIRemover — TASK-2.2. Chạy: python -m pytest tests/test_pii_remover.py"""
import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.app.parser.pii_remover import PIIRemover


def test_email_masked():
    r = PIIRemover()
    out = r.remove_pii("Contact me at john.doe@gmail.com for details")
    assert "[EMAIL]" in out and "john.doe@gmail.com" not in out


def test_phone_masked():
    r = PIIRemover()
    for phone in ["+1 (555) 234-5678", "0912-345-678", "555.123.4567"]:
        out = r.remove_pii(f"Phone: {phone}")
        assert "[PHONE]" in out, f"missed {phone}"


def test_url_and_social_masked():
    r = PIIRemover()
    out = r.remove_pii("See https://linkedin.com/in/jane-smith and https://github.com/janesmith")
    assert "[URL]" in out and "linkedin.com/in" not in out


def test_dob_masked():
    r = PIIRemover()
    for dob in ["DOB: 15/08/1994", "date of birth: 08/15/1994", "born 1990-05-21"]:
        out = r.remove_pii(dob)
        assert "[DATE_OF_BIRTH]" in out, f"missed {dob}"


def test_name_header_masked():
    r = PIIRemover()
    out = r.remove_pii("Name: John Michael Doe\nExperience...")
    assert "[NAME]" in out


def test_college_masked():
    r = PIIRemover()
    out = r.remove_pii("Graduated from Stanford University in 2016")
    assert "[COLLEGE]" in out


def test_short_numbers_not_masked():
    """Năm / số ngắn không bị nhầm thành phone."""
    r = PIIRemover()
    out = r.remove_pii("Graduated in 2020, GPA 3.8")
    assert "2020" in out and "3.8" in out


def test_empty_and_none():
    r = PIIRemover()
    assert r.remove_pii("") == "" and r.remove_pii(None) == ""


def test_header_preserves_job_title():
    for header in ("Jane Smith", "NGUYỄN VĂN AN", "Họ và tên: Nguyễn Văn An", "Name: Jane Smith"):
        result = PIIRemover().remove_pii(header + "\nSoftware Engineer")
        assert result.endswith("[NAME]\nSoftware Engineer")
    assert PIIRemover(mask_name=False).remove_pii("Jane Smith") == "Jane Smith"
    for title in ("Software Engineer", "Work Experience", "Data Scientist",
                  "Machine Learning", "Project Management", "Computer Science"):
        assert PIIRemover().remove_pii(title) == title


def test_selective_masking():
    """Tắt mask_name thì tên không bị ẩn."""
    r = PIIRemover(mask_name=False, mask_email=False)
    out = r.remove_pii("Name: John Doe, email john@x.com")
    assert "John Doe" in out and "john@x.com" in out

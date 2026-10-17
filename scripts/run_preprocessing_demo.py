import sys
import os
import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.app.parser.pii_remover import PIIRemover
from backend.app.parser.text_cleaner import TextCleaner


def run_demo():
    csv_path = os.path.join("kaggel datasets", "UpdatedResumeDataSet", "UpdatedResumeDataSet.csv")
    
    if not os.path.exists(csv_path):
        csv_path = os.path.join("kaggel datasets", "resume dataset", "Resume", "Resume.csv")

    print(f"[1] Nạp dữ liệu mẫu từ: {csv_path}")
    df = pd.read_csv(csv_path, nrows=5)
    
    text_col = "Resume" if "Resume" in df.columns else "Resume_str"
    category_col = "Category" if "Category" in df.columns else None

    pii_remover = PIIRemover()
    text_cleaner = TextCleaner()

    processed_samples = []

    for idx, row in df.iterrows():
        raw_text = row[text_col]
        cat = row[category_col] if category_col else "N/A"
        
        anonymized_text = pii_remover.remove_pii(raw_text)
        
        cleaned_text = text_cleaner.clean_text(anonymized_text)

        processed_samples.append({
            "id": idx + 1,
            "category": cat,
            "raw_text_length": len(raw_text),
            "cleaned_text_length": len(cleaned_text),
            "raw_sample": raw_text[:200] + "...",
            "anonymized_sample": anonymized_text[:200] + "...",
            "cleaned_sample": cleaned_text[:200] + "..."
        })

    os.makedirs("data/processed", exist_ok=True)
    out_df = pd.DataFrame(processed_samples)
    out_path = os.path.join("data", "processed", "demo_preprocessed_resumes.csv")
    out_df.to_csv(out_path, index=False, encoding="utf-8")
    
    print("\n" + "=" * 80)
    print(f"res: {out_path}")
    print("=" * 80)


if __name__ == "__main__":
    run_demo()

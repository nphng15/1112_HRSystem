import pandas as pd

df = pd.read_csv('eval/golden_dataset.csv')
print("Columns:", df.columns.tolist())
print("Total rows:", len(df))
print("Label counts:\n", df['relevance_label'].value_counts())

print("\n--- 10 SAMPLE RELEVANT PAIRS (label = 1) ---")
for _, r in df[df['relevance_label'] == 1].head(10).iterrows():
    print(f"[{r['pair_id']}] Job: {r['job_title']}  <--->  Resume: {r['resume_category']} (ID: {r['resume_id']})")

print("\n--- 10 SAMPLE IRRELEVANT PAIRS (label = 0) ---")
for _, r in df[df['relevance_label'] == 0].head(10).iterrows():
    print(f"[{r['pair_id']}] Job: {r['job_title']}  <--->  Resume: {r['resume_category']} (ID: {r['resume_id']})")


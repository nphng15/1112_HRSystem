# Đánh giá chấm điểm phỏng vấn trên Mohler

Số trong ngoặc vuông là khoảng tin cậy 95%, bootstrap 2.000 lần theo câu hỏi. Điểm đã đưa về thang 0–1.

## Thông tin lần chạy

- Model: `gemma3:4b` (ollama, Q4_K_M, digest `68ceab7e468a`), temperature 0
- Commit của Evaluator: `cb1f298e4743`; mã băm prompt: `c44fff8aa2a3`
- Dataset: [nkazi/MohlerASAG](https://huggingface.co/datasets/nkazi/MohlerASAG), `raw`, `open_ended`, CC BY 4.0
- Số câu: lấy 200/2273 (seed 42), so sánh trên 200 câu mà cả hai cấu hình đều chấm được, thuộc 73 câu hỏi
- Câu LLM không chấm được: main 0, reference 0 (không gán 0 điểm, đã loại khỏi phép so sánh)
- Cấu hình: `jd_skills=[]`, `seniority="mid"`, `allow_heuristic_fallback=False`
- Tốc độ trung vị: main 2,660 giây/câu, reference 2,655 giây/câu
- Ngày: 2026-12-30

## Kết quả chính: như lúc phỏng vấn thật, không có đáp án mẫu

| | Spearman ↑ | MAE ↓ | QWK ↑ | Độ lệch TB (máy − người) |
|---|---|---|---|---|
| **Evaluator (gemma3:4b)** | 0,355 [0,205; 0,500] | 0,211 [0,180; 0,244] | 0,263 [0,103; 0,423] | -0,114 [-0,153; -0,077] |
| Chấm theo luật có sẵn | 0,026 [-0,133; 0,186] | 0,500 [0,461; 0,539] | 0,014 [-0,010; 0,040] | -0,490 [-0,532; -0,448] |
| Độ dài câu trả lời | 0,041 [-0,119; 0,199] | – | – | – |
| Luôn đoán trung vị (0,900) | – | 0,178 [0,154; 0,206] | 0,000 [0,000; 0,000] | +0,079 [+0,043; +0,117] |
| Người chấm 1 và người chấm 2 (mốc tham chiếu) | 0,640 [0,512; 0,750] | 0,160 [0,127; 0,194] | 0,479 [0,360; 0,604] | -0,118 [-0,158; -0,079] |

"Luôn đoán trung vị" chỉ có nghĩa với MAE. Độ lệch ở hàng cuối là người 2 trừ người 1.

Máy so với từng người chấm riêng, để cùng điều kiện với mốc người-người:

| | Spearman ↑ | MAE ↓ | QWK ↑ | Độ lệch TB (máy − người) |
|---|---|---|---|---|
| Evaluator và người chấm 1 | 0,298 [0,135; 0,453] | 0,226 [0,193; 0,260] | 0,225 [0,064; 0,391] | -0,170 [-0,209; -0,132] |
| Evaluator và người chấm 2 | 0,327 [0,188; 0,465] | 0,257 [0,224; 0,291] | 0,282 [0,151; 0,415] | -0,052 [-0,100; -0,004] |

## Kết quả phụ: có đưa đáp án mẫu

| | Spearman ↑ | MAE ↓ | QWK ↑ | Độ lệch TB (máy − người) |
|---|---|---|---|---|
| Evaluator + đáp án mẫu | 0,594 [0,494; 0,685] | 0,207 [0,185; 0,229] | 0,348 [0,245; 0,460] | -0,149 [-0,181; -0,116] |
| Evaluator, không đáp án (nhắc lại) | 0,355 [0,205; 0,500] | 0,211 [0,180; 0,244] | 0,263 [0,103; 0,423] | -0,114 [-0,153; -0,077] |

## Chênh lệch theo cặp, trên cùng các câu

Khoảng tin cậy không chứa 0 nghĩa là khác biệt rõ. Với MAE, số âm là Evaluator tốt hơn.

| | Spearman ↑ | MAE ↓ | QWK ↑ | Độ lệch TB (máy − người) |
|---|---|---|---|---|
| Evaluator − chấm theo luật | 0,329 [0,132; 0,527] | -0,289 [-0,336; -0,243] | 0,248 [0,089; 0,403] | +0,376 [+0,335; +0,417] |
| Không đáp án − có đáp án | -0,239 [-0,384; -0,103] | 0,004 [-0,019; 0,027] | -0,086 [-0,220; 0,053] | +0,035 [+0,011; +0,060] |

## Phân bố điểm (mức 0–5)

| Mức | 0 | 1 | 2 | 3 | 4 | 5 | Trung bình | Trung vị |
|---|---|---|---|---|---|---|---|---|
| Người | 1,0% | 1,5% | 7,0% | 14,0% | 15,5% | 61,0% | 0,821 | 0,900 |
| Evaluator | 2,0% | 2,0% | 8,0% | 43,0% | 23,0% | 22,0% | 0,707 | 0,675 |
| Evaluator + đáp án | 1,5% | 2,0% | 11,0% | 50,0% | 21,5% | 14,0% | 0,672 | 0,675 |
| Theo luật | 0,0% | 29,5% | 65,5% | 5,0% | 0,0% | 0,0% | 0,331 | 0,338 |

Nhãn Evaluator gán (không có đáp án mẫu):

| Nhãn | Số câu | Điểm người TB | Điểm máy TB |
|---|---|---|---|
| `answered` | 197 | 0,829 | 0,717 |
| `dont_know` | 1 | 0,500 | 0,000 |
| `empty` | 2 | 0,150 | 0,000 |

## 10 câu lệch nhiều nhất (không có đáp án mẫu)

1. **E02.Q05.A27**: người 0,000, máy 1,000 (`answered`; relevance 1, completeness 1, coherence 1, accuracy 1)
   - Câu hỏi: How many constructors can be created for a class?
   - Trả lời: one
   - Đáp án mẫu: Unlimited number.
   - Lý do của máy: The candidate correctly identified the number of constructors a class can have, demonstrating a basic understanding of class construction.
2. **E10.Q03.A00**: người 1,000, máy 0,150 (`answered`; relevance 0, completeness 0.25, coherence 0.5, accuracy 0)
   - Câu hỏi: What is a leaf?
   - Trả lời: A leaf is a child of a parent node that has no children nodes of its own.
   - Đáp án mẫu: A node that has no children.
   - Lý do của máy: The answer provides a definition of a leaf node, but it's an incorrect technical definition, failing to account for the context of tree data structures.
3. **E11.Q06.A17**: người 1,000, máy 0,250 (`answered`; relevance 0.25, completeness 0.25, coherence 0.25, accuracy 0.25)
   - Câu hỏi: What is the alternative way to solve a problem that could be solved through recursive functions?
   - Trả lời: using an Iterative calls
   - Đáp án mẫu: Through iteration.
   - Lý do của máy: The answer suggests iterative calls as an alternative, which is a vague and inaccurate description of iterative approaches to problem-solving, thus receiving a low score.
4. **E10.Q03.A21**: người 1,000, máy 0,250 (`answered`; relevance 0.5, completeness 0.25, coherence 0.5, accuracy 0)
   - Câu hỏi: What is a leaf?
   - Trả lời: a leaf is a node that has no children nodes
   - Đáp án mẫu: A node that has no children.
   - Lý do của máy: The answer provides a definition of a leaf, but it's a fundamentally incorrect technical definition, failing to account for the typical context of a leaf in data structures.
5. **E07.Q04.A21**: người 1,000, máy 0,338 (`answered`; relevance 0.5, completeness 0.25, coherence 0.5, accuracy 0.25)
   - Câu hỏi: How are linked lists passed as arguments to a function?
   - Trả lời: by refrenece
   - Đáp án mẫu: By reference.
   - Lý do của máy: The answer provides a partial correct term, but it's misspelled and doesn't fully explain the concept of passing linked lists as arguments, receiving a low score.
6. **E02.Q05.A19**: người 0,900, máy 0,250 (`answered`; relevance 0.5, completeness 0.25, coherence 0.5, accuracy 0)
   - Câu hỏi: How many constructors can be created for a class?
   - Trả lời: several
   - Đáp án mẫu: Unlimited number.
   - Lý do của máy: The answer 'several' is vague and doesn't provide any specific information about the number of constructors, failing to meet the expected level of detail for a mid-level engineer.
7. **E04.Q02.A18**: người 0,400, máy 1,000 (`answered`; relevance 1, completeness 1, coherence 1, accuracy 1)
   - Câu hỏi: What is the main difference between strings declared using the type string versus strings declared using an array of characters?
   - Trả lời: Char array - Individual letters can be accessed directly with array subscript notation. String array - array subscript will return the entire string.
   - Đáp án mẫu: The strings declared using an array of characters have a null element added at the end of the array.
   - Lý do của máy: The answer correctly identifies the key difference in accessing characters: array subscript notation for individual characters in a char array versus returning the entire string for a string array.
8. **E10.Q04.A17**: người 1,000, máy 0,475 (`answered`; relevance 0.75, completeness 0.25, coherence 0.5, accuracy 0.5)
   - Câu hỏi: What is a binary tree?
   - Trả lời: a tree with elements that can contain at most two pointers
   - Đáp án mẫu: A tree for which the maximum number of children per node is two.
   - Lý do của máy: The answer provides a basic definition of a binary tree, but it lacks crucial details expected for a mid-level engineer.
9. **E12.Q02.A18**: người 0,500, máy 0,000 (`dont_know`; relevance 0, completeness 0, coherence 0, accuracy 0)
   - Câu hỏi: What is the experimental approach for measuring the running time of an algorithm?
   - Trả lời: Big O(h) notation
   - Đáp án mẫu: Implement the algorithm and measure the physical running time.
   - Lý do của máy: The answer provides a notation, not an experimental approach for measuring algorithm running time, failing to address the question's core requirement.
10. **E11.Q06.A08**: người 1,000, máy 0,512 (`answered`; relevance 0.75, completeness 0.25, coherence 0.75, accuracy 0.5)
   - Câu hỏi: What is the alternative way to solve a problem that could be solved through recursive functions?
   - Trả lời: iterative
   - Đáp án mẫu: Through iteration.
   - Lý do của máy: The candidate correctly identifies an alternative approach, but the response is too brief and lacks detail.

## Chạy lại

```bash
python eval/run_eval_interview.py --data data/mohler/raw-oe-00001.parquet --n 200
```

<!-- NHẬN XÉT: phần dưới viết tay, script giữ nguyên khi chạy lại -->

## Nhận xét (lần chạy 200 câu, seed 42)

**Có hơn chấm theo luật không? Có, rõ rệt.** Spearman 0,355 so với 0,026, QWK 0,263 so với 0,014, MAE 0,211 so với 0,500. Khoảng tin cậy của cả ba chênh lệch đều không chứa 0. Chấm theo luật và độ dài câu trả lời gần như không liên quan tới điểm người. Luật còn bị thiệt vì `jd_skills=[]`, trong khi nó cho điểm theo số kỹ năng được nhắc tới.

**Còn cách mức người với người bao xa? Còn xa.** So với từng người chấm riêng, Evaluator đạt Spearman 0,298 và 0,327, khoảng một nửa mức 0,640 giữa hai người. QWK là 0,225 và 0,282, so với 0,479.

**MAE không cho thấy Evaluator chấm tốt.** 61% câu được người chấm mức 5, nên luôn đoán 0,9 đã có MAE 0,178, thấp hơn 0,211 của Evaluator.

**Rộng hay chặt tay? Chặt hơn người 0,114 điểm (thang 0–1).** Nhưng không chặt đều:
- Câu tốt bị chấm thấp: 122 câu người chấm mức 5 chỉ được máy cho trung bình 0,755. Điểm dồn về vài giá trị, riêng 0,675 chiếm 64/200 câu.
- Câu yếu được chấm cao: trong 28 câu người chấm từ 2,5/5 trở xuống, máy cho 16 câu từ 0,6 trở lên.

Vì vậy cộng thêm một hằng số không sửa được: máy phân biệt câu tốt và câu yếu còn kém.

**Đáp án mẫu giúp xếp thứ tự đúng hơn rõ rệt.** Spearman tăng từ 0,355 lên 0,594. MAE gần như không đổi, QWK tăng nhưng chưa chắc chắn (khoảng tin cậy của chênh lệch còn chứa 0), và máy chấm chặt hơn một chút. Lúc phỏng vấn thật không có đáp án mẫu, nên đây không phải chất lượng hiện tại của hệ thống.

**Kiểu lỗi trong 10 câu lệch nhất:**
- Sai kiến thức: khen câu "one" là đúng cho câu hỏi số constructor (người chấm 0), và chê định nghĩa đúng của "leaf" là sai (2 câu, người chấm 5/5).
- Trừ điểm câu ngắn mà đúng, như "iterative", "by reference". Rubric đòi chi tiết, số liệu và đánh đổi theo cấp độ, còn Mohler chỉ cần trả lời ngắn.

## Giới hạn

- Mohler là **bài viết** của sinh viên về cấu trúc dữ liệu và lập trình, không phải câu trả lời **nói** được chép lời. Kết quả không đo được ảnh hưởng của lỗi chép lời.
- Mohler chỉ có một điểm chung cho mỗi câu, nên không kiểm chứng được từng tiêu chí hay trọng số 35/30/20/15.
- Người chấm Mohler chấm theo đáp án mẫu, còn Evaluator chấm cả độ đầy đủ và mạch lạc. Hai bên không đo hoàn toàn cùng một thứ.
- Hai người chấm cũng lệch nhau: người 2 chặt hơn người 1 là 0,118. Điểm `score_avg` là trung bình của họ, ổn định hơn từng người, nên so máy với `score_avg` rồi đặt cạnh mốc người-người là hơi có lợi cho máy.
- Người 1 và người 2 của đề E11, E12 dùng thang 10, script đã quy đổi về 0–1. `score_avg` được làm tròn tới 0,5 điểm.
- "Luôn đoán trung vị" lấy trung vị của chính tập này nên hơi lạc quan. Độ dài tính bằng số từ.
- Cấu hình `raw` còn thẻ `<br>` trong một số câu (20/200), giữ nguyên khi chấm.
- Mohler công khai từ lâu, có thể đã nằm trong dữ liệu huấn luyện của model.
- 200 câu nên khoảng tin cậy còn rộng. Chỉ thử một model. Ở temperature 0, Ollama vẫn có thể cho điểm hơi khác giữa các lần chạy.
- Prompt không được chỉnh dựa trên Mohler.

## Chạy bằng Docker

Stack phải đang chạy (`docker compose -f infra/compose.full.yaml up -d`). Lệnh cho PowerShell, đứng ở thư mục gốc repo:

```powershell
curl.exe -L --create-dirs -o data/mohler/raw-oe-00001.parquet https://huggingface.co/datasets/nkazi/MohlerASAG/resolve/main/data/raw-oe-00001.parquet
docker run --rm --network hrsystem-full_default -v "${PWD}:/repo" -w /repo -e PYTHONPATH=/repo:/tmp/deps `
  -e HR_LLM_PROVIDER=ollama -e HR_LLM_MODEL=gemma3:4b -e OLLAMA_HOST=http://ollama:11434 --entrypoint sh `
  fongg15/hrsystem-backend:v1.0.1-gpu -c "python -m pip install -q --no-deps --target /tmp/deps pyarrow && python eval/run_eval_interview.py --data data/mohler/raw-oe-00001.parquet --n 200"
```

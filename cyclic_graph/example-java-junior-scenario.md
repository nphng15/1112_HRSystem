# Kịch bản minh họa: phỏng vấn Java Developer junior

Đây là **một cuộc phỏng vấn giả lập**, không phải transcript thực tế hoặc kết quả đã được thử nghiệm. Câu hỏi và câu trả lời được viết bằng tiếng Anh theo phạm vi đã chốt; phần giải thích bằng tiếng Việt. Cấu hình, rubric và cách đánh giá bên dưới chỉ để minh họa graph; cần chuyên gia và team phê duyệt trước khi sử dụng.

## 1. Bối cảnh

- **Vị trí:** Java Developer junior. `target_level = junior` do vị trí quy định, không suy ra từ CV.
- **JD giả định:** Java cơ bản, làm việc với exception, REST API và database ở mức cơ bản.
- **CV giả định:** ứng viên từng làm một ứng dụng quản lý công việc bằng Java và Spring Boot. CV là bối cảnh để đặt câu hỏi, không tự động là bằng chứng năng lực.
- **Ngôn ngữ:** English. Mỗi lượt chỉ có một câu hỏi đánh giá.
- **Giới hạn minh họa:** tối đa 2 probe/criterion, 1 step-down/stage, 1 redirect/stage, `allow_hints = false`.
- **Mức khó:** 1 = dễ hơn, 2 = mức mục tiêu junior trong ví dụ này. Mức khó là cấu hình nội bộ, không đổi level vị trí.

### Cấu hình stage

| Stage | Mục tiêu | Criterion bắt buộc | Lượt |
|---|---|---|---|
| `java_fundamentals` | Kiểm tra Java cơ bản | `oop_application`, `exception_handling` | min 2, max 4 |
| `project_api` | Hiểu cách ứng viên làm việc với API trong dự án | `api_request_flow`, `validation` | min 2, max 4 |

**Anchor minh họa cho reviewer:** `oop_application` mức 2 khi giải thích được cách tổ chức class/object và một lý do thực tế; `exception_handling` mức 2 khi giải thích được exception có thể làm gì với luồng thực thi và nêu cách xử lý phù hợp trong tình huống; `api_request_flow` mức 2 khi nêu được các bước chính từ request đến response; `validation` mức 2 khi xác định được việc kiểm tra input và phản hồi khi input không hợp lệ. Chưa có đủ bằng chứng thì `rating = null`; đây không phải rubric đầy đủ để chấm ứng viên thật.

## 2. Nhìn nhanh đường đi

```text
Java fundamentals: INITIAL → PROBE → NEXT_CRITERION → STEP_DOWN
                                      ↓
                         CLOSE_STAGE: max_turns
                                      ↓
Project API: INITIAL → REDIRECT → NEXT_CRITERION
                                      ↓
                     CLOSE_STAGE: criteria_covered → Báo cáo
```

Mỗi hộp câu hỏi đều đi qua `Plan → Generate → Validate → Ask → Evaluate → Update → Router`. Để dễ nhìn, sơ đồ chỉ hiển thị action được router chọn.

### Đối chiếu từng lượt với graph

Bảng này mô tả trạng thái **sau khi answer đã được xử lý, ngay trước router**; action được chọn dùng cho câu kế tiếp, không phải câu vừa hỏi. Thứ tự điều kiện lấy từ bảng routing trong [graph.md](graph.md). `P/S/R` là số probe, step-down, redirect đã gửi trong stage; `P` áp dụng cho criterion hiện tại.

| Stage / lượt | Action của câu vừa hỏi | State trước router | Điều kiện đầu tiên khớp | Action và node kế tiếp |
|---|---|---|---|---|
| Java / 1 | `INITIAL` | `1/4`; OOP `partial`; P/S/R `0/0/0` | 6: liên quan, partial, còn probe | `PROBE → Plan` cho OOP |
| Java / 2 | `PROBE` | `2/4`; OOP `sufficient`; exception `not_observed`; P/S/R `1/0/0` | 7: còn criterion khác chưa đánh giá | `NEXT_CRITERION → Plan` cho exception |
| Java / 3 | `NEXT_CRITERION` | `3/4`; exception `not_observed`; `dont_know`; P/S/R `0/0/0` | 5: không biết, còn step-down và có câu dễ hơn | `STEP_DOWN → Plan` cho exception |
| Java / 4 | `STEP_DOWN` | `4/4`; exception `partial`; P/S/R `0/1/0` | 2: lượt cuối đã xử lý, đạt max | `CLOSE_STAGE → Close`; còn stage → reset → `Plan(INITIAL)` |
| API / 1 | `INITIAL` | `1/4`; API flow `not_observed`; `off_topic`; P/S/R `0/0/0` | 4: lạc đề, còn redirect | `REDIRECT → Plan` cho API flow |
| API / 2 | `REDIRECT` | `2/4`; API flow `sufficient`; validation `not_observed`; P/S/R `0/0/1` | 7: còn criterion khác chưa đánh giá | `NEXT_CRITERION → Plan` cho validation |
| API / 3 | `NEXT_CRITERION` | `3/4`; cả hai criterion `sufficient`; P/S/R `0/0/1` | 3: đủ criterion và đạt min 2 | `CLOSE_STAGE → Close`; không còn stage → `Finalize` |

Tại Java lượt 3–4, `P=0` vì đang xem criterion exception; probe của criterion OOP vẫn được lưu là 1. Các counter reset khi sang stage API, không reset ở mỗi vòng hỏi. Nếu ứng viên dừng khi đang chờ, đường đi là `Ask/Wait → Finalize`; ví dụ chính không đi qua nhánh này.

## 3. Stage 1 — Java fundamentals

State ban đầu: `stage_turns = 0/4`; cả hai criterion là `not_observed`; bộ đếm probe, step-down và redirect đều bằng 0.

### Lượt 1 — Hỏi mở đầu, sau đó probe

**Plan / Generate:** `action = INITIAL`, `criterion = oop_application`, `difficulty = 2`.

> **Interviewer:** “How did you use classes and objects in your task management application?”

> **Candidate:** “I used a Task class for the tasks.”

**Evaluate:** Ứng viên trả lời đúng chủ đề và đề cập class, nhưng chưa nói class được dùng như thế nào hay lý do tổ chức như vậy. Evidence của `oop_application` là `partial`, chưa đủ để gán rating.

```json
{
  "answer_status": "answered",
  "relevance": "on_topic",
  "assessment_confidence": "medium",
  "criterion_updates": [
    {
      "criterion_id": "oop_application",
      "evidence_status": "partial",
      "evidence_quote": "I used a Task class for the tasks.",
      "answer_id": "s1_a1",
      "rating": null,
      "reason": "The answer identifies a class but does not explain its use or rationale."
    }
  ]
}
```

**Update / Router:** `stage_turns = 1/4`; câu trả lời liên quan, criterion hiện tại còn `partial` và chưa hết probe → **`PROBE`**. Đây là hỏi sâu phần chưa rõ, không phải chấm trượt.

### Lượt 2 — Ứng viên làm rõ, chuyển criterion

**Plan / Generate:** `action = PROBE`, vẫn nhắm `oop_application`, `difficulty = 2`.

> **Interviewer:** “How did you use Task objects to organize the application's data?”

> **Candidate:** “Each Task object represented one task with its title and status, so the application could manage each task as a separate item.”

**Evaluate / Update:** Câu trả lời mô tả object và đưa ra lý do tổ chức ở mức cơ bản; với anchor minh họa, `oop_application = sufficient`, rating ví dụ `2`. Bộ đếm probe của criterion là 1; `stage_turns = 2/4`.

**Router:** Đã đủ `min_turns` nhưng `exception_handling` chưa được đánh giá → **`NEXT_CRITERION`**, chưa đóng stage.

### Lượt 3 — Ứng viên không biết, giảm độ khó

**Plan / Generate:** `action = NEXT_CRITERION`, `criterion = exception_handling`, `difficulty = 2`.

> **Interviewer:** “How would you handle an exception that occurs while reading a file in Java?”

> **Candidate:** “I don't know how I would handle that.”

**Evaluate / Update:** `answer_status = dont_know`; chưa có bằng chứng nội dung để chấm `exception_handling`. `stage_turns = 3/4`.

**Router:** Ứng viên nói không biết; vẫn còn 1 lượt step-down và còn chỗ trong stage → **`STEP_DOWN`**. `target_level` vẫn là `junior`.

### Lượt 4 — Trả lời câu dễ hơn, chạm giới hạn stage

**Plan / Generate:** `action = STEP_DOWN`, cùng criterion, `difficulty = 1`.

> **Interviewer:** “What can happen to a Java program when an exception is not handled?”

> **Candidate:** “The program may stop, and the error can be shown to the user.”

**Evaluate / Update:** Ứng viên đã nêu được một khả năng về luồng thực thi, nhưng chưa làm rõ cách xử lý trong tình huống. Với anchor minh họa, `exception_handling = partial`, `rating = null`. Lưu rằng bằng chứng đến từ câu hỏi difficulty 1; `step_downs = 1`, `stage_turns = 4/4`.

**Router:** Câu trả lời lượt 4 đã được xử lý; ưu tiên giới hạn stage → **`CLOSE_STAGE: max_turns_reached`**, dù vẫn còn thiếu bằng chứng.

```json
{
  "stage_id": "java_fundamentals",
  "exit_reason": "max_turns_reached",
  "turns_used": 4,
  "criteria": {
    "oop_application": {"status": "sufficient", "rating": 2, "references": ["s1_a1", "s1_a2"]},
    "exception_handling": {"status": "partial", "rating": null, "references": ["s1_a4"], "question_difficulty": 1}
  }
}
```

Chuyển stage vì đã hết lượt. **Không diễn giải việc chuyển stage là pass**, và không đổi `rating = null` thành 0. Khi sang stage mới, bộ đếm stage được reset; transcript và kết quả stage 1 được giữ lại.

## 4. Stage 2 — Project API

State đầu stage: `stage_turns = 0/4`; `api_request_flow` và `validation` là `not_observed`; các bộ đếm nhánh của stage về 0.

### Lượt 1 — Ứng viên lạc đề, redirect

**Plan / Generate:** `action = INITIAL`, `criterion = api_request_flow`, `difficulty = 2`.

> **Interviewer:** “What happens in your application when a client sends a request to create a task?”

> **Candidate:** “I used Git and Docker while working on the project.”

**Evaluate / Update:** Câu trả lời không mô tả request flow: `relevance = off_topic`, chưa có bằng chứng cho criterion. `stage_turns = 1/4`.

**Router:** Còn lượt redirect → **`REDIRECT`**, giữ `api_request_flow`. Không coi việc lạc đề là gian lận.

### Lượt 2 — Trả lời đúng trọng tâm, chuyển criterion

**Plan / Generate:** `action = REDIRECT`, criterion không đổi.

> **Interviewer:** “Could you describe how the application processes a create-task request?”

> **Candidate:** “The controller receives the request, the service creates the task, and the application returns a response to the client.”

**Evaluate / Update:** Theo anchor ví dụ, đã có các bước chính của request flow → `api_request_flow = sufficient`, rating `2`; `redirects = 1`, `stage_turns = 2/4`.

**Router:** `validation` chưa được đánh giá → **`NEXT_CRITERION`**.

### Lượt 3 — Đủ bằng chứng để đóng stage

**Plan / Generate:** `action = NEXT_CRITERION`, `criterion = validation`.

> **Interviewer:** “What should your API do if a create-task request has a missing required title?”

> **Candidate:** “It should check the request and return a client error explaining that the title is required.”

**Evaluate / Update:** Nêu việc kiểm tra input và phản hồi khi thiếu trường bắt buộc → `validation = sufficient`, rating minh họa `2`. `stage_turns = 3/4`.

**Router:** Mọi criterion bắt buộc đã `sufficient` và `3 >= min_turns 2` → **`CLOSE_STAGE: criteria_covered`**. Vì không còn stage, chuyển sang `finalize`.

## 5. Báo cáo cuối cho người đánh giá

| Stage | Criterion | Trạng thái | Diễn giải |
|---|---|---|---|
| Java fundamentals | `oop_application` | `sufficient`, rating ví dụ 2 | Có lời giải thích về class/object và lý do tổ chức. |
| Java fundamentals | `exception_handling` | `partial`, chưa có rating | Câu mục tiêu không trả lời được; có một phần bằng chứng từ câu dễ hơn. |
| Project API | `api_request_flow` | `sufficient`, rating ví dụ 2 | Mô tả được các bước chính sau khi được redirect. |
| Project API | `validation` | `sufficient`, rating ví dụ 2 | Nêu kiểm tra input và phản hồi lỗi. |

Báo cáo kèm question/answer ID, difficulty, action và nguyên nhân đóng stage. Người đánh giá có thể xem transcript trước khi đưa ra quyết định; các rating minh họa không phải kết luận tuyển dụng.

## 6. Nếu câu trả lời khác thì sao?

- **Sau lượt 1 ứng viên giải thích đầy đủ:** bỏ qua `PROBE`, router có thể chuyển sang `exception_handling` nếu còn câu hỏi phù hợp.
- **Sau step-down ứng viên vẫn không biết:** không lặp step-down vì đã hết quota; nếu còn lượt thì chọn criterion khác còn câu hợp lệ, nếu không thì đóng theo policy.
- **Evaluator trả JSON lỗi:** thử lại có giới hạn; nếu vẫn lỗi, lưu `evaluation_unavailable`, không quy lỗi thành điểm thấp của ứng viên.
- **Ứng viên yêu cầu nhắc lại câu hỏi:** nhắc lại mà không tính một câu hỏi đánh giá mới; deadline toàn buổi vẫn áp dụng.

Thiết kế tổng quát và thứ tự ưu tiên của router nằm trong [graph.md](graph.md); cơ sở và giới hạn nghiên cứu nằm trong [references.md](references.md).

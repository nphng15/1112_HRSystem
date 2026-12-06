# Thiết kế graph phỏng vấn thích ứng

## Mục tiêu và giả định

Thiết kế đặt mục tiêu cho các ứng viên cùng vị trí được đánh giá theo tiêu chí liên quan công việc và cùng rubric. Câu hỏi thích ứng có thể làm cơ hội thể hiện và độ khó khác nhau, nên tính tương đương chỉ là mục tiêu cần kiểm chứng, chưa được đảm bảo. Thiết kế là đề xuất kỹ thuật lấy cảm hứng từ phỏng vấn có cấu trúc và structured probing [R1–R3](references.md), không phải graph được các nghiên cứu đó đề xuất hoặc xác nhận.

## Công trình tham khảo và giới hạn áp dụng

1. **Campion, Palmer & Campion (1997),** [*A Review of Structure in the Selection Interview*](https://doi.org/10.1111/j.1744-6570.1997.tb00709.x): tổng quan các thành phần tạo cấu trúc cho nội dung và đánh giá phỏng vấn. Thiết kế này tham khảo nguyên tắc xác định tiêu chí liên quan công việc và cách đánh giá trước; bài báo không đề xuất graph hay chứng minh graph này tốt hơn chain.
2. **Levashina và cộng sự (2014),** [*The Structured Employment Interview*](https://doi.org/10.1111/peps.12052): tổng quan về rubric có anchor và probe; thảo luận việc chuẩn bị probe trung lập và giữ sự nhất quán giữa ứng viên. Đề xuất của ta cho phép câu hỏi thích ứng nên cần kiểm tra tính so sánh; không thể nói đã tuân thủ đầy đủ một phỏng vấn chuẩn hóa.
3. **Patel và cộng sự (2025),** [*Tell Me More!*](https://doi.org/10.1111/ijsa.12514): hai thí nghiệm về structured probing trong phỏng vấn video bất đồng bộ; cho thấy tác động đến cảm nhận cơ hội thể hiện và rating trong bối cảnh nghiên cứu. Không đánh giá graph LLM, step-down hoặc hiệu quả dự báo năng lực làm việc.
4. **Thakur và cộng sự (2025),** [*Judging the Judges*](https://aclanthology.org/2025.gem-1.33/): nghiên cứu LLM đánh giá câu trả lời của LLM khác, phát hiện hạn chế về độ tương đồng với người và thiên lệch. Tài liệu này dùng làm cơ sở thận trọng và đề xuất review bởi con người, không chứng minh evaluator tuyển dụng của ta chính xác.

**Phần do nhóm thiết kế đề xuất:** các node/edges, state, action, thứ tự router, ngưỡng và prompt. Chúng chưa được kiểm định trong dự án. Xem [phạm vi nguồn và đối chiếu chi tiết](references.md).

## Sơ đồ graph

![Sơ đồ cyclic interview graph nền trắng](interview-graph.svg)

Vòng lặp chính là `plan → generate → validate → ask/wait → evaluate → update → route → plan`. Node chờ input phải tạm dừng, không tự lặp liên tục. Graph không yêu cầu framework cụ thể.

Sau router có ba nhóm cạnh: **hỏi tiếp → Plan**, **CLOSE_STAGE → Close stage**, hoặc **END_SESSION → Finalize**. Từ Close stage: nếu còn stage thì lưu kết quả, reset counters và về Plan với `INITIAL`; nếu hết stage thì đến Finalize. Dừng hoặc timeout khi đang chờ câu trả lời đi thẳng tới Finalize và lưu stage là `interrupted`. Không phải mọi lượt đều đi qua Close stage.

Ví dụ Java junior được đối chiếu từng lượt trong [kịch bản Java](example-java-junior-scenario.md); dữ liệu tương ứng ở `worked_transcript` và `route_trace` của [examples.json](examples.json).

## Node và hợp đồng

| Node | Đầu vào | Đầu ra/trách nhiệm |
|---|---|---|
| Init | Profile, JD, CV, stage config | Kiểm tra config và khởi tạo state; không dùng CV như bằng chứng về câu trả lời. |
| Plan | State, action, criterion | Chọn criterion, difficulty, câu fallback đã duyệt. |
| Generate | Plan, context | Prompt `INTERVIEWER_PROMPT` sinh một câu bằng tiếng Anh. |
| Validate | Câu sinh, plan, policy | Kiểm tra đúng mục tiêu, một câu, không gợi ý nếu `allow_hints=false`; nếu lỗi dùng fallback đã duyệt. |
| Ask and wait | Câu hợp lệ | Lưu question ID, gửi câu hỏi, chờ ứng viên; nhận trả lời hoặc sự kiện dừng. |
| Evaluate | Câu hỏi, câu trả lời, rubric | Prompt `EVALUATOR_PROMPT` trả JSON bằng chứng cho lượt hiện tại. |
| Update | Evaluation, state | Kiểm tra schema, ID và trích dẫn; tổng hợp bằng chứng khi cần theo `EVIDENCE_SYNTHESIS_PROMPT`, cập nhật counters và audit. Nếu tổng hợp lỗi giữ `partial`/`contradictory` và gắn review; không tự cộng điểm. |
| Router | State, policy | Chọn một action theo thứ tự ưu tiên dưới đây; không phải LLM. |
| Close stage | Evidence, lý do | Lưu kết quả riêng cho từng criterion và chuyển stage, không ra quyết định tuyển dụng. |
| Finalize | Kết quả các stage | Báo cáo có nguồn bằng chứng, chỗ thiếu và lỗi cho người review. |

## State tối thiểu

Snapshot cụ thể có trong [examples.json](examples.json). Các trường chính:

| Nhóm | Trường | Ý nghĩa |
|---|---|---|
| Profile | `role`, `target_level`, `jd_summary`, `cv_summary` | Ngữ cảnh đã giảm thiểu dữ liệu; `target_level` giữ nguyên. |
| Stage | `stage_id`, `stage_turns`, `min_turns`, `max_turns`, `criteria` | Theo dõi giai đoạn hiện tại. |
| Question | `question_id`, `text`, `criterion_id`, `action`, `difficulty` | Hành động và mức khó câu đang hỏi; difficulty không đổi target level. |
| Answer/evaluation | `answer_id`, `text`, `status`, `relevance`, `confidence`, `criterion_updates` | Kết quả evaluator cho lượt gần nhất. |
| Evidence | `criterion_id`, `status`, `rating`, `references` | Coverage và chất lượng là hai trường tách biệt; `rating=null` khi chưa đủ căn cứ. |
| Counters | `probes_by_criterion`, `redirects`, `step_downs` | Giới hạn số lần rẽ nhánh trong một stage. |
| Control | `next_action`, `target_criterion`, `reason_code`, `session_deadline` | Thông tin cho router và node kế tiếp. |
| Audit | `events`, `prompt_version`, `rubric_version` | Ghi action, lý do, question/answer ID, difficulty và phiên bản cấu hình. |

`stage_turns` tăng một lần khi gửi một câu hỏi đánh giá mới, kể cả probe, step-down và redirect. Cùng `question_id` không được đếm lại khi gửi lại do lỗi mạng; ứng viên yêu cầu nhắc lại/giải thích câu hỏi không tạo turn mới. Router chỉ đóng vì `max_turns` sau khi câu trả lời cho lượt cuối đã được đánh giá, hoặc được đánh dấu `evaluation_unavailable`; timeout toàn session có thể dừng sớm hơn.

Counter action được tăng đúng một lần **khi gửi thành công câu hỏi mới** tương ứng, không tăng khi router chỉ dự kiến action hay khi retry cùng `question_id`. Lưu trạng thái `question_pending` và xử lý idempotent theo question/answer ID. Mỗi answer chỉ được áp dụng một lần. Ngân sách thời gian, timeout riêng cho từng câu và cách resume là policy triển khai cần team chốt, chưa được chọn trong thiết kế.

## Evidence và rubric

Mỗi criterion có `status` thuộc `not_observed | partial | sufficient | contradictory`; `sufficient` nghĩa đủ bằng chứng để áp dụng một anchor, **không có nghĩa trả lời tốt**. `rating` là `null` hoặc một mức trong rubric đã cấu hình. Với `not_observed`, `partial`, `contradictory`, rating phải là `null`. Các anchor phải mô tả bằng chứng quan sát được, kể cả mức thấp, và do chuyên gia định nghĩa cho từng criterion/level; ví dụ hiện tại chưa đủ để triển khai chấm điểm. Câu hỏi step-down ghi rõ difficulty để người review không xem bằng chứng từ câu dễ mặc nhiên tương đương với bằng chứng ở mức mục tiêu.

Không tự động đổi `not_observed` sang điểm thấp. Sau số lần thử hữu hạn mà evaluator lỗi, giữ `evaluation_unavailable`, không kết luận ứng viên yếu vì lỗi model.

## Routing: thứ tự ưu tiên

Chỉ route sau khi đã lưu trạng thái của lượt vừa rồi; trường hợp dừng khẩn hoặc hết hạn session được xử lý ngay tại node chờ.

| Thứ tự | Điều kiện | Action / kết quả |
|---|---|---|
| 1 | Ứng viên dừng, deadline hết, lỗi hệ thống không phục hồi | `END_SESSION`, ghi lý do. |
| 2 | Lượt cuối đã xử lý và `stage_turns >= max_turns` | `CLOSE_STAGE`, lý do `max_turns_reached`; giữ các criterion chưa đủ bằng chứng. |
| 3 | `stage_turns >= min_turns` và mọi criterion bắt buộc đã có `sufficient` | `CLOSE_STAGE`, lý do `criteria_covered`; rating có thể cao hoặc thấp. |
| 4 | `relevance=off_topic` và còn hạn mức redirect | `REDIRECT`, giữ criterion hiện tại. |
| 5 | `status=dont_know` hoặc `unable_to_answer` và còn step-down, có câu được duyệt ở mức dễ hơn | `STEP_DOWN`, cùng criterion; không đổi target level. |
| 6 | Criterion hiện tại có `partial` hoặc `contradictory`, câu trả lời liên quan, còn probe và có câu probe phù hợp | `PROBE`, tập trung vào thông tin thiếu. |
| 7 | Có criterion bắt buộc chưa đủ bằng chứng và có câu hỏi hợp lệ chưa dùng | `NEXT_CRITERION`. Đánh dấu criterion trước còn thiếu; không quay vòng vô hạn. |
| 8 | Chưa đạt min_turns và có câu kiểm chứng được duyệt, chưa dùng | `VERIFY`. |
| 9 | Không còn hành động khả thi | `CLOSE_STAGE`, lý do `policy_exhausted`, kể cả khi chưa đạt min_turns; ghi lại nguyên nhân. |

Khi mọi criterion đã đủ nhưng chưa đạt min_turns, áp dụng bước 8. Khi hết redirect/step-down/probe, thử criterion khác theo bước 7, rồi đóng nếu hết lựa chọn. `uncertain` không tự tương đương điểm thấp; có thể hỏi làm rõ nếu câu hỏi được phép, hoặc đánh dấu chưa đánh giá. Khi chuyển stage, đặt `stage_turns`, probe/redirect/step-down counters về 0, giữ toàn bộ transcript và kết quả stage trước.

Để tránh hiểu khác nhau ở bước 7: `NEXT_CRITERION` chọn criterion **khác criterion hiện tại** theo thứ tự ưu tiên cấu hình, chỉ khi còn câu gốc chưa sử dụng và đủ ngân sách. Không tự quay lại cùng criterion như một cách lách giới hạn probe. Nếu có nhiều criterion, việc chọn theo thứ tự cấu hình là đề xuất, cần kiểm thử tác động tiêu thụ ngân sách lên các criterion sau.

`empty` hoặc `uncertain` không tự route `STEP_DOWN`; nếu không có event làm rõ được chấp nhận trong policy, xét criterion khác rồi `policy_exhausted`. Nếu evaluator không hợp lệ sau một lần retry, không dùng output lỗi để suy ra `off_topic`, `dont_know` hay `partial`; lưu lỗi và xét criterion khác/đóng, có cờ review. Thực tế cần phân biệt câu trả lời rỗng với sự cố audio, và không tự suy luận ứng viên từ chối.

Nếu câu cuối vừa đạt đủ criteria vừa đạt `max_turns`, ưu tiên bước 2 và lưu đồng thời `criteria_covered_at_close=true`; lý do đóng không làm mất thông tin đã đủ bằng chứng. `END_SESSION` trước `CLOSE_STAGE` lưu stage hiện tại `interrupted` kèm bằng chứng hiện có, không mặc định fail.

## Ví dụ nhánh

| Trường hợp | Câu trả lời | Kết quả |
|---|---|---|
| Mơ hồ | “We optimized the consumer.” | `PROBE`: “What did your team change in the consumer?” |
| Không biết | “I don't know how to handle consumer lag.” | `STEP_DOWN`: “What can happen when events arrive faster than a consumer processes them?” |
| Lạc đề | “We used Java and Docker.” | `REDIRECT`: “What performance issue did the team encounter in that project?” |
| Đủ bằng chứng và min | Đã làm rõ criterion bắt buộc sau tối thiểu số lượt | `CLOSE_STAGE:criteria_covered` rồi stage tiếp theo. |
| Hết lượt | `stage_turns=max_turns`, vẫn thiếu trade-off | `CLOSE_STAGE:max_turns_reached`; trade-off chưa được đánh giá. |
| Lỗi evaluator | Output sai schema sau retry | `evaluation_unavailable`, route theo câu hỏi còn hợp lệ hoặc đóng; không tự trừ điểm. |

## Cách tổng quát hóa role / level

Graph và action dùng chung; profile theo role/level thay các stage, criterion, rubric, danh sách câu hỏi/phương án fallback. `examples.json` hiện chỉ minh họa Java Developer junior; profile và rubric chưa được xác thực. Không suy diễn level chỉ từ CV; target do cấu hình tuyển dụng cung cấp.

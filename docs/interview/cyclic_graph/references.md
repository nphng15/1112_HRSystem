# Nguồn nghiên cứu và giới hạn áp dụng

Đây là tổng hợp có chọn lọc phục vụ thiết kế, không phải systematic review. Các nguồn hỗ trợ nguyên tắc phỏng vấn có cấu trúc, hỏi tiếp hoặc cảnh báo về LLM judge. Không nguồn nào dưới đây chứng minh graph, prompt, ngưỡng hoặc rubric trong folder này có hiệu quả tuyển dụng.

## Nguồn

1. Campion, M. A., Palmer, D. K., & Campion, J. E. (1997). *A review of structure in the selection interview*. Personnel Psychology, 50(3), 655–702. [DOI](https://doi.org/10.1111/j.1744-6570.1997.tb00709.x). Bài tổng quan các thành phần cấu trúc phỏng vấn; nhóm tham khảo nguyên tắc xác định tiêu chí và cách đánh giá trước.
2. Levashina, J., Hartwell, C. J., Morgeson, F. P., & Campion, M. A. (2014). *The structured employment interview: Narrative and quantitative review of the research literature*. Personnel Psychology, 67(1), 241–293. [DOI](https://doi.org/10.1111/peps.12052). Thảo luận rubric có anchor, probe trung lập được chuẩn bị trước và nhất quán giữa ứng viên. Câu hỏi thích ứng có thể làm giảm tính so sánh; cần kiểm chứng trong bối cảnh dự án.
3. Patel, R. D., Powell, D. M., Roulin, N., & Spence, J. R. (2025). *Tell me more! Examining the benefits of adding structured probing in asynchronous video interviews*. International Journal of Selection and Assessment, 33(1), e12514. [DOI](https://doi.org/10.1111/ijsa.12514). Hai thí nghiệm về phỏng vấn video bất đồng bộ xem xét tác động của structured probing đến trải nghiệm ứng viên và điểm đánh giá; không kiểm định graph LLM, step-down hay khả năng dự báo hiệu quả công việc.
4. Thakur, A. S., Choudhary, K., Ramayapally, V. S., Vaidyanathan, S., & Hupkes, D. (2025). *Judging the judges: Evaluating alignment and vulnerabilities in LLMs-as-judges*. Proceedings of the Fourth Workshop on Generation, Evaluation and Metrics, 404–430. [ACL Anthology](https://aclanthology.org/2025.gem-1.33/). Nghiên cứu LLM đánh giá câu trả lời của model khác, không phải ứng viên; được dùng làm căn cứ thận trọng với LLM evaluator, không xác nhận evaluator này chính xác.

## Phần do nhóm đề xuất

Node, cạnh graph, thứ tự router, cách tổng hợp evidence, prompt, action, giới hạn lượt và câu hỏi Java đều là đề xuất để team review. Chưa có dữ liệu so sánh với hệ thống hiện tại, chưa chạy thử prompt trên ứng viên và chưa xác thực rubric. Quote đúng cũng không đảm bảo nhận định hoặc rating đúng. Cần chuyên gia duyệt câu hỏi/rubric, kiểm thử graph và so sánh kết quả với người đánh giá trước khi dùng trong tuyển dụng.

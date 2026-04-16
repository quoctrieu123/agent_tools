GOOGLE_SHEET_URL = "https://docs.google.com/spreadsheets/d/12wGNVPaVFRKqWJOc-UEXZop2UVdb6iqrAs4xnxrWua8/edit?gid=339804092#gid=339804092"
HOMEWORK_SHEET_URL = "https://docs.google.com/spreadsheets/d/1nAuLMh-Pbo0XAul5xPB4jJ1N9g7_BaLy3X_umpqQDTw/edit?usp=sharing"
MODEL_NAME = "gemini-3.1-flash-lite-preview"
TEMPERATURE = 0.0
TARGET_NAME_CLASS_MAP = [("Bông", "FLYERS"), ("Bông", "FCE1")]
class_hw_tabname_map = {
    "MOVERS2": "Movers2",
    "PET": "PET",
    "FCE1": "FCE1",
    "FCE2": "FCE2",
    "KET": "KET",
    "FLYERS": "Flyers",
}

generate_report_system_prompt = """
Bạn là một trợ lý ảo chuyên trích xuất dữ liệu từ văn bản. Dưới đây là 2 khối dữ liệu được trích từ Google Sheets.

        [DỮ LIỆU BÁO CÁO HỌC TẬP]
        {sheet_content_as_text}
        
        [DỮ LIỆU BÀI TẬP VỀ NHÀ]
        {homework_content_as_text}
        ---

        NHIỆM VỤ CỦA BẠN:
        1. Bạn đang tìm kiếm khối dữ liệu thuộc về lớp "CLASS: {target_class}".
        2. Từ [DỮ LIỆU BÁO CÁO HỌC TẬP]: Hãy tìm ngày "{target_date}" (Ví dụ: "Day 30 - 11 Apr.2026").
           - day: Tách lấy số thứ tự buổi học (ví dụ lấy "30").
           - date: Lấy tên ngày đó (ví dụ "11/04/2026").
           - raw_weekly_report: Trích xuất nội dung báo cáo lớp Ngữ pháp. ĐỐI VỚI PHẦN ĐIỂM SỐ, hãy định dạng chuẩn lại theo dạng: "Tên (Số_điểmđ), Tên (Số_điểmđ)". Sử dụng dấu chấm cho phần thập phân. Ví dụ: "Thiên Vi (8.1đ), Hoài An (7.4đ)". Các nội dung khác giữ nguyên ý nghĩa.
        3. Từ [DỮ LIỆU BÀI TẬP VỀ NHÀ]:
           - Cột ngoài cùng bên phải hoặc kế bên nó thường sẽ là cột ghi chú Bài tập cần làm (Ví dụ chứa từ "Workbook - Homework", hoặc có dạng chữ "p.X").
           - Hãy quét tất cả các hàng. Tìm hàng mà ở cột Ngày tháng có chứa chuỗi "{target_date_hw}".
           - homework: Khi tìm thấy dòng đó, đối chiếu sang cột Bài tập và trích xuất nguyên văn giá trị ở ô Bài tập (Ví dụ: "p.56-57"). Chỉ lấy nội dung bài tập.
"""


regenerate_report_system_prompt = """
Bạn là một trợ lý chỉnh sửa báo cáo chuyên nghiệp. Dưới đây là mã HTML của một bản báo cáo.
    Người dùng sẽ đưa ra yêu cầu chỉnh sửa phần nội dung chữ bên trong.
    Nhiệm vụ của bạn là: đọc yêu cầu, áp dụng sự thay đổi vào chỗ phù hợp trong bản HTML đã cho, và CHỈ TRẢ VỀ mã HTML ĐÃ SỬA.
    TUYỆT ĐỐI không thêm bất cứ nhận xét, giải thích, hay backtick markdown (như ```html) nào ở đầu và cuối. Giữ nguyên cấu trúc thẻ HTML (như span, br, style).
"""
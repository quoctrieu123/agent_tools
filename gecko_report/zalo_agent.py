import asyncio
import gspread
import datetime
import google.generativeai as genai
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from playwright.async_api import async_playwright
from pydantic import BaseModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from dotenv import load_dotenv
import os
import config
load_dotenv()


class Response(BaseModel):
    raw_weekly_report: str
    homework: str
    day: str
    date: str

GOOGLE_SHEET_URL = config.GOOGLE_SHEET_URL
HOMEWORK_SHEET_URL = config.HOMEWORK_SHEET_URL
MODEL_NAME = config.MODEL_NAME
TEMPERATURE = config.TEMPERATURE
GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE")
GOOGLE_GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
AUTHORIZED_USER_FILE = os.getenv("AUTHORIZED_USER_FILE")
ZALO_TARGETS = config.TARGET_NAME_CLASS_MAP
GENERATE_REPORT_SYSTEM_PROMPT = config.generate_report_system_prompt

REGENERATE_REPORT_SYSTEM_PROMPT = config.regenerate_report_system_prompt

model = ChatGoogleGenerativeAI(model= MODEL_NAME, temperature= TEMPERATURE, api_key = GOOGLE_GEMINI_API_KEY) #type: ignore
model_report = model.with_structured_output(Response)

class_hw_tabname_map = config.class_hw_tabname_map
def get_last_saturday_dates():
    """Tính ngày Thứ 7 gần nhất, trả về 2 định dạng cho 2 sheet khác nhau"""
    today = datetime.date.today()
    days_since_sat = (today.weekday() - 5) % 7
    last_sat = today - datetime.timedelta(days=days_since_sat)
    
    # Format 1: Cho sheet báo cáo (VD: 11 Apr.2026)
    date_format_1 = last_sat.strftime("%d %b.%Y")
    # Format 2: Cho sheet bài tập (VD: 11.04.2026)
    date_format_2 = last_sat.strftime("%d.%m.%Y")
    
    return date_format_1, date_format_2

async def get_report_content(target_class):
    print(f"--- LLM ĐANG QUÉT TRỰC TIẾP DỮ LIỆU SHEET CHO LỚP {target_class} ---")
    target_date, target_date_hw = get_last_saturday_dates() 
    
    try:
        gc = gspread.oauth(
            credentials_filename=GOOGLE_CREDENTIALS_FILE, #type: ignore
            authorized_user_filename= AUTHORIZED_USER_FILE #type: ignore
        )
        sh = gc.open_by_url(GOOGLE_SHEET_URL)
        worksheet = sh.worksheet("Attendance Record")
        
        all_values = worksheet.get_all_values()
        
        sheet_content_as_text = ""
        for row in all_values:
            sheet_content_as_text += " | ".join(row) + "\n"
            
        print(f"--- ĐANG LẤY BÀI TẬP VỀ NHÀ TỪ SHEET ---")
        hw_sh = gc.open_by_url(HOMEWORK_SHEET_URL)
        
        hw_tab_name = class_hw_tabname_map.get(target_class.upper(), "")
            
        hw_worksheet = None
        if hw_tab_name:
            try:
                hw_worksheet = hw_sh.worksheet(hw_tab_name)
            except Exception as e:
                print(f"Lỗi: Không tìm thấy tab '{hw_tab_name}' trong Sheet Bài tập về nhà.")
                
        homework_content_as_text = ""
        if hw_worksheet:
            hw_values = hw_worksheet.get_all_values()
            for row in hw_values:
                homework_content_as_text += " | ".join(row) + "\n"
        else:
            print(f"Cảnh báo: Không tìm thấy tab nào chứa tên '{target_class}' trong Sheet Bài tập về nhà.")
            homework_content_as_text = "[KHÔNG TÌM THẤY SHEET BÀI TẬP]"
    

        system_prompt = GENERATE_REPORT_SYSTEM_PROMPT.format(
            sheet_content_as_text=sheet_content_as_text,
            homework_content_as_text=homework_content_as_text,
            target_class=target_class,
            target_date=target_date,
            target_date_hw=target_date_hw
        )

    
        sys_msg = SystemMessage(content=system_prompt)
        hum_msg = HumanMessage(content=f"Hãy trích xuất thông tin báo cáo học tập (ngày {target_date}) và bài tập về nhà (ngày {target_date_hw}) cho lớp {target_class} rồi lưu vào cấu trúc Response.")
        
        print("Đang gửi yêu cầu cho AI phân tích dữ liệu (quá trình này có thể mất 15-30 giây)...")
        response: Response = await model_report.ainvoke([sys_msg, hum_msg]) #type: ignore
        print("Đã nhận được kết quả từ AI, đang mở Zalo...")
        
        if not response:
            return f"Lỗi: AI không thể trích xuất do dữ liệu Sheet không khớp định dạng mong muốn cho lớp {target_class} ngày {target_date}."

        raw_weekly_report = response.raw_weekly_report
        if raw_weekly_report:
            raw_weekly_report = raw_weekly_report.strip().strip('"').strip("'")
        homework = response.homework
        date = response.date
        day = response.day
        
   
        if homework and "không" not in homework.lower():
            if "p." in homework:
                homework = homework.replace("p.", "Workbook trang ")
            homework = homework.replace("-", ">")
            

            if "Workbook trang" not in homework and "trang" not in homework.lower():
                homework = f"Workbook trang {homework}"
        
        html_lines = []
        for line in raw_weekly_report.split('\n'):
            line = line.strip()
            if not line:
                continue
            if "Lớp Ngữ pháp" in line:
                html_lines.append(f"<span style='font-weight: 600;'>{line}</span><br>")
            else:
                html_lines.append(f"<span>{line}</span><br>")
        
        raw_weekly_report_html = "".join(html_lines)
        
        report_final = f"""<span style='font-weight: 600; text-decoration: underline;'>[Weekly Report/ Cập nhật tình hình học tập lớp {target_class} - Day {day} - {date}]</span><br>
{raw_weekly_report_html}<br>
<span style='font-weight: 600;'>- Lớp Giao tiếp cô Laura:</span><br>
<span style='color: rgb(0, 176, 80);'>+ Bài tập về nhà: {homework}.</span>"""

        if not raw_weekly_report or len(raw_weekly_report) < 20:
            return f"Lỗi: Gemini không tìm thấy dữ liệu phù hợp cho {target_class} ngày {target_date}."

        return report_final

    except Exception as e:
        return f"Lỗi trong quá trình quét dữ liệu: {str(e)}"

async def regenerate_report(current_report_html, user_feedback):
    print(f"--- ĐANG YÊU CẦU AI SỬA LẠI BÁO CÁO THEO GÓP Ý: {user_feedback} ---")
    system_prompt = REGENERATE_REPORT_SYSTEM_PROMPT
    
    hum_msg = HumanMessage(content=f"[BÁO CÁO CŨ]:\n{current_report_html}\n\n[YÊU CẦU SỬA MỚI]:\n{user_feedback}")
    
    response = await model.ainvoke([SystemMessage(content=system_prompt), hum_msg]) #type: ignore
    new_report = response.content.strip() #type: ignore
    if new_report.startswith("```html"):
        new_report = new_report[7:]
    if new_report.startswith("```"):
        new_report = new_report[3:]
    if new_report.endswith("```"):
        new_report = new_report[:-3]
    return new_report.strip()

async def run_zalo_workflow():
    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir="./zalo_session",
            headless=False,
            permissions=["clipboard-read", "clipboard-write"]
        )
        page = await context.new_page()
        await page.goto("https://chat.zalo.me/")
        
        search_input = "#contact-search-input"
        await page.wait_for_selector(search_input, timeout=60000)
        
        for target_name, target_class in ZALO_TARGETS:
            print(f"\n=======================================================")
            print(f"BẮT ĐẦU XỬ LÝ: LỚP {target_class} -> GỬI CHO: {target_name}")
            print(f"=======================================================")
            
            report_text = await get_report_content(target_class)
            if "Lỗi" in report_text:
                print(f"Bỏ qua lớp {target_class} vì: {report_text}")
                continue

            approved = False

            while True:
                print("Đang mở Cloud của tôi...")
                await page.click(search_input, click_count=3)
                await page.press(search_input, "Backspace")
                await page.fill(search_input, "Cloud của tôi")
                await page.wait_for_timeout(2000)
                await page.press(search_input, "ArrowDown")
                await page.press(search_input, "Enter")
                await page.wait_for_timeout(1000)

                await page.click("div[id^='richInput']")
                await page.wait_for_timeout(500)
            
                await page.keyboard.press("Control+Shift+X")
                await page.wait_for_timeout(500)
            
                await page.evaluate('''async (html) => {
                const blobHtml = new Blob([html], { type: 'text/html' });
                let plain = html.replace(/<br\\s*\\/?>/gi, '\\n').replace(/<[^>]*>?/gm, '').replace(/&gt;/g, '>');
                const blobText = new Blob([plain], { type: 'text/plain' });
                const data = [new ClipboardItem({ 
                    'text/html': blobHtml,
                    'text/plain': blobText
                })];
                await navigator.clipboard.write(data);
                }''', f"{report_text}")
            
                await page.keyboard.press("Control+V")
                await page.wait_for_timeout(1000)
            
                await page.keyboard.press("Enter")
                await page.wait_for_timeout(1000)
            
                await page.keyboard.press("Control+Shift+X")
                await page.wait_for_timeout(500)

                anchor_text = f"HỆ THỐNG: ĐANG CHỜ PHÊ DUYỆT BÁO CÁO LỚP {target_class}"
                instruction = f"{anchor_text}\n(Gõ 'Tôi đồng ý' => Gửi / 'Hủy' => Hủy bỏ / Nhập lệnh khác => Yêu cầu AI sửa lại)"
            
                await page.click("div[id^='richInput']")
                await page.keyboard.insert_text(instruction)
                await page.wait_for_timeout(500)
                await page.keyboard.press("Enter")
            
                approved = False
                cancelled = False
                feedback_text = ""
                print(f"Tôi đang đợi bạn duyệt hoặc yêu cầu chỉnh sửa cho lớp {target_class}...")
            
                for i in range(120):
                    await asyncio.sleep(5)
                    elapsed = (i + 1) * 5
                
                    chat_container = await page.query_selector("#chatViewContainer")
                
                    if chat_container:
                        full_text = await chat_container.inner_text()
                    
                        if anchor_text in full_text:
                            parts = full_text.split(anchor_text)
                            after_anchor = parts[-1].strip()
                        
                            input_locator = page.locator("div[id^='richInput']")
                            draft_text = ""
                            if await input_locator.count() > 0:
                                draft_text = (await input_locator.first.inner_text()).strip().lower()

                            lines = [l.strip().lower() for l in after_anchor.split('\n') if l.strip()]
                        
                            filtered_lines = []
                            for l in lines:
                                if "hệ thống:" in l or "xác nhận" in l or "gõ 'tôi đồng ý'" in l or "thay đổi:" in l:
                                    continue
                                if draft_text and l == draft_text:
                                    continue
                                if l in ["đã gửi", "đã nhận", "đã xem", "đang soạn tin..."]:
                                    continue
                                if len(l) <= 5 and ":" in l:
                                    continue
                                if l.startswith("/-") or l.startswith("[") or l.startswith("("):
                                    continue
                                filtered_lines.append(l)
                        
                            if filtered_lines:
                                latest_sent = filtered_lines[-1]
                                print(f"[{elapsed}s] Tin nhắn đã gửi cuối cùng: '{latest_sent}'")
                            
                                if latest_sent == "tôi đồng ý":
                                    approved = True
                                    print(f">>> [XÁC NHẬN THÀNH CÔNG] Gửi báo cáo lớp {target_class}!")
                                    break
                                elif latest_sent == "hủy":
                                    cancelled = True
                                    print(f">>> [HỦY BỎ] Hủy lệnh gửi báo cáo lớp {target_class}.")
                                    break
                                else:
                                    feedback_text = latest_sent
                                    break
                        else:
                            pass
                    else:
                        pass
            
                if approved:
                    break 
                elif cancelled:
                    break 
                elif feedback_text:
                    print(f">>> [SỬA LẠI] Người dùng yêu cầu thay đổi: '{feedback_text}'")
                    report_text = await regenerate_report(report_text, feedback_text)
                    continue 
                else:
                    print(f"Hết thời gian phê duyệt báo cáo lớp {target_class}.")
                break
                
            if approved:
                print(f"Đang tiến hành gửi báo cáo cuối cùng cho: {target_name}")
                
                await page.click(search_input, click_count=3)
                await page.press(search_input, "Control+A")
                await page.press(search_input, "Backspace")
                
                await page.fill(search_input, target_name)
                await page.wait_for_timeout(3000)
                await page.press(search_input, "ArrowDown")
                await page.press(search_input, "Enter")
                
                await page.wait_for_selector("div[id^='richInput']", timeout=10000)
                await page.click("div[id^='richInput']")
                await page.wait_for_timeout(500)
                
                await page.keyboard.press("Control+Shift+X")
                await page.wait_for_timeout(500)
                
                await page.evaluate('''async (html) => {
                    const blobHtml = new Blob([html], { type: 'text/html' });
                    let plain = html.replace(/<br\\s*\\/?>/gi, '\\n').replace(/<[^>]*>?/gm, '').replace(/&gt;/g, '>');
                    const blobText = new Blob([plain], { type: 'text/plain' });
                    const data = [new ClipboardItem({ 
                        'text/html': blobHtml,
                        'text/plain': blobText
                    })];
                    await navigator.clipboard.write(data);
                }''', report_text)
                
                await page.keyboard.press("Control+V")
                await page.wait_for_timeout(1000)
                
                await page.keyboard.press("Enter")
                await page.wait_for_timeout(1000)
                
                await page.keyboard.press("Control+Shift+X")
                await page.wait_for_timeout(500)
                
                await page.click(search_input, click_count=3)
                await page.press(search_input, "Backspace")
                await page.fill(search_input, "Cloud của tôi")
                await page.wait_for_timeout(2000)
                await page.press(search_input, "ArrowDown")
                await page.press(search_input, "Enter")
                
                success_msg = f"Đã gửi Weekly Report lớp {target_class} tới {target_name} thành công lúc {datetime.datetime.now().strftime('%H:%M:%S')}."
                await page.click("div[id^='richInput']")
                await page.keyboard.insert_text(success_msg)
                await page.wait_for_timeout(500)
                await page.keyboard.press("Enter")
                print(f"HOÀN TẤT LỚP {target_class}!")
                
            else:
                print(f"Không nhận được lệnh duyệt hoặc quá thời gian chờ cho lớp {target_class}.")

        print("\\nTOÀN BỘ QUY TRÌNH CHO CÁC LỚP ĐÃ HOÀN TẤT!")
        await context.close()

async def main():
    print("Đang khởi động Trợ lý Zalo...")
    
    print(">>> ĐANG CHẠY THỬ NGAY LẬP TỨC...")
    await run_zalo_workflow() 

if __name__ == "__main__":
    asyncio.run(main())
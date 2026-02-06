# -*- coding: utf-8 -*-
# ==========================================
#  CTC OCR 重新命名工具（Debug）
# ==========================================

APP_VERSION = "1.2.0-debug"

import os
import re
import sys
import numpy as np
import cv2

from pdf2image import convert_from_path
import pytesseract


# --------------------------------------------------
# 基底目錄
# --------------------------------------------------
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

print(f"[INIT] BASE_DIR = {BASE_DIR}")

# --------------------------------------------------
# Tesseract / Poppler
# --------------------------------------------------
tesseract_path = os.path.join(BASE_DIR, "tesseract", "tesseract.exe")
poppler_path = os.path.join(BASE_DIR, "poppler", "bin")

pytesseract.pytesseract.tesseract_cmd = tesseract_path

print(f"[INIT] Tesseract = {tesseract_path}")
print(f"[INIT] Poppler   = {poppler_path}")

# --------------------------------------------------
# 規則與 ROI 設定
# --------------------------------------------------
pattern_code = r"ET\d{3}[A-Z]{2}\d{4}"
pattern_keyword = r"(報告序號|報告編號)"

# 公司類別白名單（可集中新增）
VALID_TYPE_CODES = {
    "AE", "AS", "LSP", "NV", "O", "PT", "SD", "SF", "SS", "SW",
    "WD", "WF", "WG", "WR", "WS", "WW"
}
VALID_TYPE_CODES_2 = {code for code in VALID_TYPE_CODES if len(code) == 2}

# OCR Debug 設定（可集中關閉）
ENABLE_OCR_DEBUG = True
DEBUG_DIR_NAME = "_ocr_debug"

# OCR 失敗記錄檔
ERROR_LOG_NAME = "OCR_Error_Files.txt"


def _normalize_text(text):
    if not text:
        return ""
    return re.sub(r"\s+", "", text)


def _correct_et_candidate(raw):
    if not raw:
        return None

    # 僅允許合理替換的字元校正
    replace_map = {
        "O": "0",
        "U": "0",
        "(": "0",
        "I": "1",
        "L": "1",
        "S": "5",
    }

    cleaned = re.sub(r"[^A-Z0-9]", "", raw.upper())
    if len(cleaned) < 11:
        return None

    # 僅接受連續 11 碼 ET 候選，不做刪補/位移
    match = re.search(r"ET[A-Z0-9]{9}", cleaned)
    if not match:
        return None

    candidate = match.group(0)

    # 逐位校正
    fixed = list(candidate)

    # ET 固定
    if fixed[0] != "E" or fixed[1] != "T":
        return None

    # 3 位數字
    for i in range(2, 5):
        ch = fixed[i]
        if ch in replace_map:
            ch = replace_map[ch]
        if not ch.isdigit():
            return None
        fixed[i] = ch

    # 2 位英文字母（不做任何替換；若不為字母則視為失敗）
    for i in range(5, 7):
        ch = fixed[i]
        if not ch.isalpha():
            return None
        fixed[i] = ch

    # 4 位數字
    for i in range(7, 11):
        ch = fixed[i]
        if ch in replace_map:
            ch = replace_map[ch]
        if not ch.isdigit():
            return None
        fixed[i] = ch

    fixed_code = "".join(fixed)
    if re.fullmatch(pattern_code, fixed_code) and _is_valid_type_code(fixed_code):
        return fixed_code

    return None


def _is_valid_type_code(report_id):
    if not report_id or len(report_id) < 7:
        return False
    type_code = report_id[5:7]
    return type_code in VALID_TYPE_CODES_2


def _extract_type_code_from_text(text):
    if not text:
        return None

    compact = _normalize_text(text)

    found = set()
    for code in VALID_TYPE_CODES_2:
        if code in compact:
            found.add(code)

    if len(found) == 1:
        return next(iter(found))
    if len(found) > 1:
        return None

    # 無合法英文字母類別碼時，才允許中文規則
    if re.search(r"S[\u4e00-\u9fff]", text):
        return "SW"

    water_tokens = ["地下水", "水", "賺", "購", "關", "闆"]
    for token in water_tokens:
        if token in text:
            return "WW"

    return None


def _extract_code_from_text(text):
    if not text:
        return None

    # 將 OCR 輸出標準化，避免空白影響比對
    compact = _normalize_text(text)

    # keyword 僅作為輔助資訊（不作為成功判定）
    kw_match = re.search(
        rf"{pattern_keyword}[：:]*[^A-Z0-9]*",
        compact
    )
    if kw_match:
        print("[OCR][INFO] 偵測到關鍵字：報告序號/報告編號")

    # 僅允許合法 ET 格式且類別碼在白名單作為成功條件
    match = re.search(pattern_code, compact)
    if match:
        code = match.group(0)
        if _is_valid_type_code(code):
            return code
        return None

    # 嚴格取得類別碼（僅英文字母白名單 or 中文規則）
    type_code = _extract_type_code_from_text(text)
    if not type_code:
        return None

    # OCR 後處理校正（僅數字區）
    corrected = _correct_et_candidate(compact)
    if corrected:
        year_code = corrected[2:5]
        serial_code = corrected[7:11]
        rebuilt = f"ET{year_code}{type_code}{serial_code}"
        if re.fullmatch(pattern_code, rebuilt) and _is_valid_type_code(rebuilt):
            return rebuilt

    return None


def _get_roi(img):
    h, w, _ = img.shape

    # 直式 / 橫式 ROI 判斷
    if h >= w:
        # 直式：寬度 8% ~ 48%，高度 0% ~ 35%
        x0 = int(w * 0.49)   # 右邊 51%
        y0 = 0
        x1 = int(w * 0.91)   # 右邊 9%
        y1 = int(h * 0.40)
    else:
        # 橫式：右側 25% + 上方 30%
        x0 = int(w * 0.75)
        y0 = 0
        x1 = w
        y1 = int(h * 0.30)

    return img[y0:y1, x0:x1]


# --------------------------------------------------
def extract_report_id(pdf_path, debug_dir):
    fname = os.path.basename(pdf_path)
    print(f"[OCR] 處理檔案: {fname}")

    try:
        images = convert_from_path(
            pdf_path,
            dpi=300,
            first_page=1,
            last_page=1,
            poppler_path=poppler_path
        )

        if not images:
            print("[OCR][FAIL] PDF 無法轉出影像")
            return None

        img = np.array(images[0])

        # ---------- ROI（直式 / 橫式） ----------
        roi = _get_roi(img)

        # ---------- 前處理 ----------
        gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
        _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)

        # ---------- OCR ----------
        try:
            text = pytesseract.image_to_string(
                thresh,
                lang="chi_tra+eng",
                config="--oem 3 --psm 6",
                timeout=8
            )
        except pytesseract.TimeoutExpired:
            print("[OCR][TIMEOUT]")
            return None

        # ---------- OCR Debug（可集中關閉） ----------
        if ENABLE_OCR_DEBUG:
            os.makedirs(debug_dir, exist_ok=True)
            roi_img_path = os.path.join(debug_dir, fname.replace(".pdf", "_roi.png"))
            cv2.imwrite(roi_img_path, cv2.cvtColor(roi, cv2.COLOR_RGB2BGR))

            txt_path = os.path.join(debug_dir, fname.replace(".pdf", "_ocr.txt"))
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(text)

        # ---------- 擷取報告編號 ----------
        report_id = _extract_code_from_text(text)
        if report_id:
            print(f"[OCR] 取得報告編號: {report_id}")
            return report_id

        print("[OCR][WARN] 未找到報告編號")
        return None

    except Exception as e:
        print(f"[OCR][ERROR] {e}", file=sys.stderr)
        return None


# --------------------------------------------------
def process_pdfs(source_folder, output_folder):
    debug_dir = os.path.join(output_folder, DEBUG_DIR_NAME)
    error_log_path = os.path.join(output_folder, ERROR_LOG_NAME)

    pdf_files = [f for f in os.listdir(source_folder) if f.lower().endswith(".pdf")]
    total = len(pdf_files)

    print(f"[START] 總 PDF 數量: {total}")

    success, errors = [], []

    for i, file in enumerate(pdf_files, start=1):
        print("")
        print(f"[FILE] ({i}/{total}) {file}")

        input_path = os.path.join(source_folder, file)
        report_id = extract_report_id(input_path, debug_dir)

        # 成功條件：必須完全符合 ET 格式，且類別碼在白名單
        if report_id and re.fullmatch(pattern_code, report_id) and _is_valid_type_code(report_id):
            # 依 ET115XX0000 擷取 XX 作為分類資料夾
            type_code = report_id[5:7]
            dest_dir = os.path.join(output_folder, type_code)
            os.makedirs(dest_dir, exist_ok=True)

            # 只保留 ET 編號作為檔名
            new_path = os.path.join(dest_dir, f"{report_id}.pdf")
            os.replace(input_path, new_path)

            success.append(report_id)
            print(f"[MOVE] -> {new_path}")
        else:
            errors.append(file)
            if report_id and re.fullmatch(pattern_code, report_id) and not _is_valid_type_code(report_id):
                print(f"[FAIL] 類別碼不在白名單，保留原檔：{file}")
            else:
                print(f"[FAIL] OCR 失敗，保留原檔：{file}")

        progress = int((i / total) * 100)
        print(f"PROGRESS:{progress}", flush=True)

    # 覆寫輸出 OCR 失敗清單
    try:
        with open(error_log_path, "w", encoding="utf-8") as f:
            f.write("【辨識失敗檔案如下：】" + os.linesep)
            for name in errors:
                f.write(name + os.linesep)
    except Exception as e:
        print(f"[OCR][ERROR] 無法寫入錯誤紀錄: {e}", file=sys.stderr)

    print("")
    print(f"[END] 成功: {len(success)} / 失敗: {len(errors)}")
    print(f"RESULT:{len(success)},{len(errors)}", flush=True)
    return success, errors


# --------------------------------------------------
def main():
    if len(sys.argv) < 3:
        print("0,0", flush=True)
        sys.exit(1)

    process_pdfs(sys.argv[1], sys.argv[2])


if __name__ == "__main__":
    main()

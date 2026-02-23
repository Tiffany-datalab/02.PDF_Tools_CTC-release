# -*- coding: utf-8 -*-
# ==========================================
#  CTC OCR 重新命名工具（Debug）
# ==========================================

APP_VERSION = "1.2.0"

import os
import re
import sys
import numpy as np
import cv2

from pdf2image import convert_from_path
import pytesseract

import time
import shutil
import tempfile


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
pattern_keyword = r"(報告序號|報告編號|案件編號|累件編號)"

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

# OCR 白名單（至少含英數與 ET 常見符號；放寬於後處理前）
OCR_CHAR_WHITELIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789()-/"


def _normalize_text(text):
    if not text:
        return ""
    return re.sub(r"\s+", "", text)


def _preprocess_roi_for_ocr(roi):
    # 1) 灰階
    gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)

    # 2) 提高對比（CLAHE）
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    contrast = clahe.apply(gray)

    # 3) 自適應二值化
    binary = cv2.adaptiveThreshold(
        contrast,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        8
    )

    # 4) 輕微銳化（Unsharp Mask）
    blurred = cv2.GaussianBlur(binary, (0, 0), 1.0)
    sharp = cv2.addWeighted(binary, 1.5, blurred, -0.5, 0)

    # 5) 去除雜訊但保留邊緣
    denoised = cv2.bilateralFilter(sharp, d=5, sigmaColor=35, sigmaSpace=35)
    return denoised


def _preprocess_roi_for_table_fallback(roi):
    # 備援專用：針對表格線條過多的頁面，先做去線條再 OCR
    gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        31,
        10
    )

    h, w = bw.shape
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(20, w // 25), 1))
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, h // 25)))

    horizontal = cv2.morphologyEx(bw, cv2.MORPH_OPEN, h_kernel, iterations=1)
    vertical = cv2.morphologyEx(bw, cv2.MORPH_OPEN, v_kernel, iterations=1)
    line_mask = cv2.bitwise_or(horizontal, vertical)

    no_line = cv2.bitwise_and(bw, cv2.bitwise_not(line_mask))
    cleaned = cv2.medianBlur(no_line, 3)
    return cv2.bitwise_not(cleaned)


def _extract_primary_et_segment(text):
    if not text:
        return None, False

    compact = _normalize_text(text).upper()
    cleaned = re.sub(r"[^A-Z0-9()（）\-]", "", compact)

    start = cleaned.find("ET")
    if start < 0:
        return None, False

    segment = cleaned[start:]
    has_hyphen_suffix = "-" in segment
    if has_hyphen_suffix:
        segment = segment.split("-", 1)[0]

    return segment, has_hyphen_suffix


def _extract_et_segments(text):
    if not text:
        return []
    # 放寬擷取 ET 候選，實際合法性由後處理判斷
    raw_matches = re.findall(r"ET[\sA-Z0-9()（）\-/]{6,40}", text.upper())
    segments = []
    for raw in raw_matches:
        compact = re.sub(r"\s+", "", raw)
        seg, has_hyphen = _extract_primary_et_segment(compact)
        if seg:
            segments.append((seg, has_hyphen))
    return segments


def _is_case_keyword_hint(text):
    if not text:
        return False
    # 中文關鍵字僅作輔助線索，不作硬性判斷
    hint_patterns = [
        r"(報告|案件|累件).{0,3}(編號|序號|綸號|编号|序号)",
        r"[報索紫][告件].{0,2}[編綸序].{0,1}[號号]",
        r"累件.{0,2}[編綸序].{0,1}[號号]",
    ]
    for pat in hint_patterns:
        if re.search(pat, text):
            return True
    return False


def _correct_digit_char(ch):
    # 字元容錯：只在數字欄位使用
    replace_map = {
        "U": "0",
        "O": "0",
        "(": "0",
        "（": "0",
        ")": "",
        "）": "",
        "I": "1",
        "L": "1",
        "S": "5",
    }
    return replace_map.get(ch, ch)


def _normalize_et_candidate(raw):
    if not raw:
        return None

    text = raw.upper()
    if not text.startswith("ET"):
        return None

    # 僅保留 ET 解析必要字元
    text = re.sub(r"[^A-Z0-9()（）]", "", text)

    # 類別碼採白名單比對，取最早可用位置
    type_hits = []
    for code in VALID_TYPE_CODES_2:
        pos = text.find(code, 2)
        if pos >= 0:
            type_hits.append((pos, code))
    if not type_hits:
        return None
    type_pos, type_code = sorted(type_hits, key=lambda x: x[0])[0]

    # ET 與類別碼間視為年份區
    raw_year_part = text[2:type_pos]

    # 先做字元修正
    year_digits = "".join(_correct_digit_char(ch) for ch in raw_year_part)
    year_digits = re.sub(r"[^0-9]", "", year_digits)

    # 位數校正：過長自動裁切為 3 位
    if len(year_digits) >= 3:
        year_code = year_digits[:3]
    else:
        year_code = None

    # 年份採動態三位數，不寫死特定年份
    if year_code and not re.fullmatch(r"\d{3}", year_code):
        year_code = None

    if not year_code:
        return None

    # 類別碼後方視為流水號區
    raw_serial_part = text[type_pos + len(type_code):]
    serial_digits = "".join(_correct_digit_char(ch) for ch in raw_serial_part)
    serial_digits = re.sub(r"[^0-9]", "", serial_digits)
    if len(serial_digits) < 4:
        return None

    # 位數校正：過長自動裁切為 4 位（保留末 4 位）
    if len(serial_digits) > 4:
        serial_digits = serial_digits[-4:]
    else:
        serial_digits = serial_digits[:4]

    rebuilt = f"ET{year_code}{type_code}{serial_digits}"
    if re.fullmatch(pattern_code, rebuilt) and _is_valid_type_code(rebuilt):
        return rebuilt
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
        return None, False, (-1, -1, -1)

    # 將 OCR 輸出標準化，避免空白影響比對
    compact = _normalize_text(text)

    # keyword 僅作為輔助資訊（不作為成功判定）
    kw_match = re.search(
        rf"{pattern_keyword}[：:]*[^A-Z0-9]*",
        compact
    )
    if kw_match:
        print("[OCR][INFO] 偵測到關鍵字：報告序號/報告編號/案件編號/累件編號")

    candidates = []
    lines = [line for line in re.split(r"[\r\n]+", text) if line.strip()]

    hint_line_indexes = set()
    for idx, line in enumerate(lines):
        if _is_case_keyword_hint(line):
            hint_line_indexes.add(idx)

    # 逐行擷取 ET 候選，並標記是否位於語意關鍵字同列/鄰列
    for idx, line in enumerate(lines):
        for seg, has_hyphen_suffix in _extract_et_segments(line):
            raw_complete = 1 if re.fullmatch(pattern_code, seg) and _is_valid_type_code(seg) else 0
            normalized = _normalize_et_candidate(seg)
            if normalized:
                structure_score = 3 if raw_complete else 2
                near_semantic = (
                    idx in hint_line_indexes
                    or (idx - 1) in hint_line_indexes
                    or (idx + 1) in hint_line_indexes
                )
                semantic_score = 1 if near_semantic else 0
                candidates.append((normalized, has_hyphen_suffix, (structure_score, semantic_score, 1), near_semantic))

    # 文字無換行時，補一次全文掃描作為候選來源
    if not candidates:
        for seg, has_hyphen_suffix in _extract_et_segments(compact):
            raw_complete = 1 if re.fullmatch(pattern_code, seg) and _is_valid_type_code(seg) else 0
            normalized = _normalize_et_candidate(seg)
            if normalized:
                structure_score = 3 if raw_complete else 2
                candidates.append((normalized, has_hyphen_suffix, (structure_score, 0, 1), False))

    if not candidates:
        # 嚴格取得類別碼（僅英文字母白名單 or 中文規則）作為最後兜底
        segment, has_hyphen_suffix = _extract_primary_et_segment(compact)
        if not segment:
            return None, False, (-1, -1, -1)
        type_code = _extract_type_code_from_text(text)
        if not type_code:
            return None, has_hyphen_suffix, (-1, 0, 0)
        corrected = _normalize_et_candidate(f"{segment}{type_code}")
        if corrected:
            return corrected, has_hyphen_suffix, (2, 0, 1)
        return None, has_hyphen_suffix, (-1, 0, 0)

    # 語意定位約束：
    # 1) 優先只採用關鍵字同列/鄰列候選
    # 2) 僅在語意候選全無時，才回退全部候選
    semantic_candidates = [item for item in candidates if item[3]]
    active_candidates = semantic_candidates if semantic_candidates else candidates

    # 最終選擇層（含一致性規則）：
    # 1) 若有任一 ET 在同頁重複 >= 2 次，優先選該組
    # 2) 只有全部都只出現 1 次時，才用原本結構分數規則
    normalized_counts = {}
    for item in active_candidates:
        code = item[0]
        normalized_counts[code] = normalized_counts.get(code, 0) + 1

    max_repeat = max(normalized_counts.get(item[0], 0) for item in active_candidates)
    if max_repeat >= 2:
        best = max(
            active_candidates,
            key=lambda item: (normalized_counts.get(item[0], 0), item[2])
        )
    else:
        # 優先序：
        # 1) 結構完整度（原始完整 > 修正完整）
        # 2) 是否靠近案件/報告關鍵字
        # 3) 經修正後仍可合法
        best = max(active_candidates, key=lambda item: item[2])
    return best[0], best[1], best[2]


def _extract_report_id_fallback_for_table(roi):
    # 僅在主流程失敗時使用，不影響既有成功案例
    fallback_img = _preprocess_roi_for_table_fallback(roi)
    best_id = None
    best_hyphen = False
    best_score = (-1, -1, -1)
    last_text = ""

    fallback_configs = [
        "--oem 3 --psm 11",
        "--oem 3 --psm 12",
    ]
    for cfg in fallback_configs:
        try:
            text = pytesseract.image_to_string(
                fallback_img,
                lang="chi_tra+eng",
                config=cfg,
                timeout=8
            )
        except pytesseract.TimeoutExpired:
            print("[OCR][FALLBACK][TIMEOUT]")
            continue

        last_text = text
        cand_id, cand_hyphen, cand_score = _extract_code_from_text(text)
        if cand_id and cand_score > best_score:
            best_id = cand_id
            best_hyphen = cand_hyphen
            best_score = cand_score

    return best_id, best_hyphen, fallback_img, last_text


def _get_roi(img):
    h, w, _ = img.shape

    # 直式 / 橫式 ROI 判斷
    if h >= w:
        # 直式：寬度 8% ~ 48%，高度 0% ~ 35%
        x0 = int(w * 0.50)   # 右邊 50%
        y0 = 0
        x1 = int(w * 0.95)   # 右邊 5%
        y1 = int(h * 0.50)
    else:
        # 橫式：右側 30% + 上方 40%
        x0 = int(w * 0.70)
        y0 = 0
        x1 = w
        y1 = int(h * 0.40)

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
            return None, False

        img = np.array(images[0])

        # ---------- ROI（直式 / 橫式） ----------
        roi = _get_roi(img)

        # ---------- 前處理 ----------
        preprocessed = _preprocess_roi_for_ocr(roi)

        # ---------- OCR（單行優先，單區塊備援） ----------
        text = ""
        best_text = ""
        report_id = None
        has_hyphen_suffix = False
        best_score = (-1, -1, -1)
        # OCR 採先寬鬆後收斂：
        # 1) psm 6 無白名單
        # 2) psm 6 加白名單
        # 3) psm 7 無白名單
        # 注意：避免 psm 7 + whitelist，降低英文化亂碼
        ocr_configs = [
            "--oem 3 --psm 6",
            f"--oem 3 --psm 6 -c tessedit_char_whitelist={OCR_CHAR_WHITELIST}",
            "--oem 3 --psm 7",
        ]
        for cfg in ocr_configs:
            try:
                candidate_text = pytesseract.image_to_string(
                    preprocessed,
                    lang="chi_tra+eng",
                    config=cfg,
                    timeout=8
                )
            except pytesseract.TimeoutExpired:
                print("[OCR][TIMEOUT]")
                continue

            text = candidate_text
            cand_id, cand_hyphen, cand_score = _extract_code_from_text(candidate_text)
            if cand_id and cand_score > best_score:
                report_id = cand_id
                has_hyphen_suffix = cand_hyphen
                best_score = cand_score
                best_text = candidate_text

                # ---------- OCR Debug（開發用，正式版關閉） ----------
        # 說明：
        # 這段為 OCR 除錯用途，會輸出 ROI / 前處理影像 / OCR 原始文字
        # 正式給使用者使用時不需要，先整段封印
        # 若未來需除錯，只要將 if False 改為 if ENABLE_OCR_DEBUG 即可

        if False:
            os.makedirs(debug_dir, exist_ok=True)

            roi_img_path = os.path.join(debug_dir, fname.replace(".pdf", "_roi.png"))
            cv2.imwrite(roi_img_path, cv2.cvtColor(roi, cv2.COLOR_RGB2BGR))

            pre_img_path = os.path.join(debug_dir, fname.replace(".pdf", "_pre.png"))
            cv2.imwrite(pre_img_path, preprocessed)

            txt_path = os.path.join(debug_dir, fname.replace(".pdf", "_ocr.txt"))
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(text)

        # ---------- 擷取報告編號（主流程） ----------
        if report_id:
            print(f"[OCR] 取得報告編號: {report_id}")
            return report_id, has_hyphen_suffix

        # ---------- 主流程失敗時，才啟用表格頁備援 OCR ----------
        fallback_id, fallback_hyphen, fallback_img, fallback_text = \
            _extract_report_id_fallback_for_table(roi)

        if fallback_id:
            # ---------- Fallback OCR Debug（開發用，正式版關閉） ----------
            # 說明：
            # 僅用於除錯表格頁 OCR，正式版不輸出任何檔案
            # 若未來需除錯，可與上方同步解封

            if False:
                os.makedirs(debug_dir, exist_ok=True)

                fallback_img_path = os.path.join(
                    debug_dir,
                    fname.replace(".pdf", "_fallback_pre.png")
                )
                cv2.imwrite(fallback_img_path, fallback_img)

                fallback_txt_path = os.path.join(
                    debug_dir,
                    fname.replace(".pdf", "_fallback_ocr.txt")
                )
                with open(fallback_txt_path, "w", encoding="utf-8") as f:
                    f.write(fallback_text)

            print(f"[OCR][FALLBACK] 取得報告編號: {fallback_id}")
            return fallback_id, fallback_hyphen

        print("[OCR][WARN] 未找到報告編號")
        return None, False
    except Exception as e:
        print(f"[OCR][ERROR] 處理失敗: {e}", file=sys.stderr)
        return None, False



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
        report_id, has_hyphen_suffix = extract_report_id(input_path, debug_dir)

        # 成功條件：必須完全符合 ET 格式，且類別碼在白名單
        if report_id and re.fullmatch(pattern_code, report_id) and _is_valid_type_code(report_id):
            # 依 ETYYYXX0000 擷取 XX 作為分類資料夾（YYY 為動態三位年度）
            type_code = report_id[5:7]
            dest_dir = os.path.join(output_folder, type_code)
            os.makedirs(dest_dir, exist_ok=True)

            # 若 OCR 有辨識到減號後綴，檔名追加 ()
            filename_id = f"{report_id}()" if has_hyphen_suffix else report_id
            new_path = os.path.join(dest_dir, f"{filename_id}.pdf")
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

# ----------刪除"AppData\Local\Temp\_MEI"資料夾-----------
def get_base_path():
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def cleanup_old_mei_dirs(days=30):
    temp_dir = tempfile.gettempdir()
    now = time.time()
    expire_seconds = days * 24 * 60 * 60

    current_mei = None
    if getattr(sys, 'frozen', False):
        current_mei = os.path.abspath(sys._MEIPASS)

    for name in os.listdir(temp_dir):
        if not name.startswith("_MEI"):
            continue

        path = os.path.join(temp_dir, name)
        if not os.path.isdir(path):
            continue

        if current_mei and os.path.abspath(path) == current_mei:
            continue

        try:
            if now - os.path.getmtime(path) > expire_seconds:
                shutil.rmtree(path, ignore_errors=True)
        except Exception:
            pass

# --------------------------------------------------
def main():
    if len(sys.argv) < 3:
        print("0,0", flush=True)
        sys.exit(1)

    process_pdfs(sys.argv[1], sys.argv[2])


if __name__ == "__main__":
    cleanup_old_mei_dirs(days=10) # 啟動時清理 10 天前的舊 MEI 資料夾
    main()

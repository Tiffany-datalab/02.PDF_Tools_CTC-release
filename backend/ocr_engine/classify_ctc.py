# -*- coding: utf-8 -*-
# ==========================================
#  CTC PDF 分類工具
# ==========================================

import os
import re
import sys


ERROR_LOG_NAME = "Classify_Error_Files.txt"
PATTERN_CODE = re.compile(r"ET\d{3}([A-Z]{2})\d{4}")

VALID_TYPE_CODES = {
    "AE", "AS", "LSP", "NV", "O", "PT", "SD", "SF", "SS", "SW",
    "WD", "WF", "WG", "WR", "WS", "WW"
}
VALID_TYPE_CODES_2 = {code for code in VALID_TYPE_CODES if len(code) == 2}


def _list_pdfs(folder):
    try:
        return [f for f in os.listdir(folder) if f.lower().endswith(".pdf")]
    except Exception:
        return []


def _extract_type_code_from_filename(filename):
    match = PATTERN_CODE.search(filename.upper())
    if not match:
        return None
    type_code = match.group(1)
    if type_code in VALID_TYPE_CODES_2:
        return type_code
    return None


def process_pdfs(source_folder, output_folder):
    error_log_path = os.path.join(output_folder, ERROR_LOG_NAME)

    pdf_files = _list_pdfs(source_folder)
    total = len(pdf_files)

    print(f"[START] 總 PDF 數量: {total}")

    success, errors = [], []

    for i, file in enumerate(pdf_files, start=1):
        print("")
        print(f"[FILE] ({i}/{total}) {file}")

        type_code = _extract_type_code_from_filename(file)
        if not type_code:
            errors.append(file)
            print(f"[FAIL] 檔名無法解析類別碼，保留原檔：{file}")
        else:
            try:
                dest_dir = os.path.join(output_folder, type_code)
                os.makedirs(dest_dir, exist_ok=True)

                src_path = os.path.join(source_folder, file)
                dest_path = os.path.join(dest_dir, file)
                os.replace(src_path, dest_path)
                success.append(file)
                print(f"[MOVE] -> {dest_path}")
            except Exception:
                errors.append(file)
                print(f"[FAIL] 搬移失敗，保留原檔：{file}")

        progress = int((i / total) * 100) if total > 0 else 0
        print(f"PROGRESS:{progress}", flush=True)

    # 覆寫輸出分類失敗清單
    try:
        os.makedirs(output_folder, exist_ok=True)
        with open(error_log_path, "w", encoding="utf-8") as f:
            f.write("【分類失敗檔案如下：】" + os.linesep)
            for name in errors:
                f.write(name + os.linesep)
    except Exception as e:
        print(f"[ERROR] 無法寫入錯誤紀錄: {e}", file=sys.stderr)

    print("")
    print(f"[END] 成功: {len(success)} / 失敗: {len(errors)}")
    print(f"RESULT:{len(success)},{len(errors)}", flush=True)
    return success, errors


def main():
    if len(sys.argv) < 3:
        print("0,0", flush=True)
        sys.exit(1)

    process_pdfs(sys.argv[1], sys.argv[2])


if __name__ == "__main__":
    main()

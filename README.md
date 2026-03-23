<<<<<<< HEAD
# PDF小工具 (PDF Tools CTC)

## 專案簡介

PDF小工具是一套桌面應用程式，提供 PDF 檔案的自動辨識、重新命名與分類功能。
本專案整合 OCR 技術與桌面應用架構，讓使用者在不需安裝額外軟體的情況下，即可完成批次處理。

本工具以 Electron 作為桌面框架，搭配 Python 執行 OCR 與分類邏輯，並將 Tesseract 與 Poppler 一併封裝於安裝檔中，確保使用者環境零依賴。

---

## 核心功能

1. 批次讀取資料夾內 PDF
2. 使用 OCR 解析內容
3. 自動重新命名檔案
4. 檔案分類整理
5. 執行進度回報
6. 自動更新機制（Electron Updater）

---

## 技術架構

### 前端

* Vue 3
* Vite

### 桌面應用

* Electron
* electron-builder
* NSIS Installer

### 後端處理

* Python
* PyInstaller (onefile)
* Tesseract OCR
* Poppler

---

## 專案結構

```
root/
│
├─ electron/                # Electron 主程序
├─ dist/web/                # 前端建置輸出
├─ backend/
│   └─ ocr_engine/
│       ├─ dist/
│       │   ├─ ocr_rename_ctc.exe
│       │   ├─ classify_ctc.exe
│       │   ├─ tesseract/
│       │   └─ poppler/
│       ├─ ocr_rename_ctc.py
│       └─ classify_ctc.py
│
├─ package.json
└─ README.md
```

---

## 使用者安裝方式

1. 前往 GitHub Releases
2. 下載 `pdf_tools_ctc-setup-x.x.x.exe`
3. 執行安裝檔
4. 安裝完成後即可使用

本應用程式已內建：

* Tesseract
* Poppler
* Python 執行環境

使用者無需額外安裝任何套件。

---

## 開發環境執行

安裝依賴：

```
npm install
```

啟動開發模式：

```
npm run dev
```

---

## 打包流程

### 1. 重新打包 Python 執行檔

於 `backend/ocr_engine` 目錄下：

```
pyinstaller --onefile --clean --name ocr_rename_ctc ocr_rename_ctc.py
pyinstaller --onefile --clean --name classify_ctc classify_ctc.py
```

確認產出於：

```
backend/ocr_engine/dist/
```

並確保 `dist/` 內包含：

* tesseract/
* poppler/

---

### 2. 建立本地安裝檔

於專案根目錄執行：

```
npm run build
```

產出於：

```
dist/
```

---

### 3. 發佈至 GitHub Release

確認版本號已更新後：

```
npm run dist
```

此指令會：

* 建立安裝檔
* 上傳至 GitHub Release
* 觸發自動更新機制

---

## 自動更新

本專案使用 electron-updater。
當 GitHub Release 建立新版本後，已安裝的用戶端將自動偵測更新。

---

## 關於 _MEI 資料夾

Python 執行檔採用 PyInstaller onefile 模式。
執行時可能在系統暫存資料夾產生 `_MEIxxxxx` 目錄。

本專案已實作清理機制，定期移除舊的暫存資料夾，不影響使用。

---

## 授權

本專案僅供內部或指定用途使用。
請依實際使用需求自行補充授權條款。

---

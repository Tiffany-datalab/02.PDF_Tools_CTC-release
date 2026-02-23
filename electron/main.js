/* Made by Tiffany-datalab */

import { app, BrowserWindow, Menu, ipcMain, dialog } from "electron";
import pkg from "electron-updater";
const { autoUpdater } = pkg;

import path from "path";
import { fileURLToPath } from "url";
import { spawn } from "child_process";
import fs from "fs";
import log from "electron-log";

/* ======================
   Log 設定
====================== */
autoUpdater.logger = log;
autoUpdater.logger.transports.file.level = "info";
log.transports.console.level = false;

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

let mainWindow = null;

/* ======================
   建立主視窗
====================== */
function createWindow() {
  log.info("[INIT] createWindow: 建立主視窗");

  mainWindow = new BrowserWindow({
    width: 1000,
    height: 700,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  if (!app.isPackaged) {
    mainWindow.loadURL("http://localhost:1420");
  } else {
    mainWindow.loadFile(path.join(__dirname, "../dist/web/index.html"));
  }

  mainWindow.webContents.once("did-finish-load", () => {
    if (app.isPackaged) {
      autoUpdater.checkForUpdatesAndNotify();
    }
  });

  /* ===== [取代原本的 Menu] 自訂選單 ===== */
  const menu = Menu.buildFromTemplate([
    {
      label: "功能選單",
      submenu: [
        {
          label: "1. 報告命名",
          click: () => {
            const win = BrowserWindow.getFocusedWindow();
            if (win) win.webContents.send("menu:navigate", { screen: "rename" });
            mainWindow.setTitle("PDF Tools - 報告命名");
          },
        },
        {
          label: "2. 報告分類",
          click: () => {
            const win = BrowserWindow.getFocusedWindow();
            if (win) win.webContents.send("menu:navigate", { screen: "classify" });
            mainWindow.setTitle("PDF Tools - 報告分類");
          },
        },
      ],
    },
    {
      label: "開發者工具",
      click: () => {
        const win = BrowserWindow.getFocusedWindow();
        if (win) win.webContents.toggleDevTools();
      },
    },
  ]);
  Menu.setApplicationMenu(menu);
}

/* ======================
   自動更新事件
====================== */
autoUpdater.on("error", (err) => {
  log.error("自動更新錯誤:", err);
});
autoUpdater.on("update-downloaded", () => {
  log.info("更新下載完成，將在下次啟動時安裝");
});

/* ======================
   單一實例
====================== */
const gotTheLock = app.requestSingleInstanceLock();
if (!gotTheLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(createWindow);
}

/* ======================
   Python 執行器
====================== */
function runPythonExe(baseName, args) {
  return new Promise((resolve, reject) => {
    const exePath = app.isPackaged
      ? path.join(process.resourcesPath, "backend", "ocr_engine", "dist", `${baseName}.exe`)
      : path.join(__dirname, "../backend/ocr_engine", `${baseName}.py`);

    const command = app.isPackaged ? exePath : "py";
    const spawnArgs = app.isPackaged ? args : [exePath, ...args];

    log.info(`[PY] ${command} ${spawnArgs.join(" ")}`);

    let totalCount = null;
    if (baseName === "ocr_rename_ctc" && Array.isArray(args) && args[0]) {
      try {
        const entries = fs.readdirSync(args[0], { withFileTypes: true });
        totalCount = entries.filter(
          (entry) =>
            entry.isFile() && entry.name.toLowerCase().endsWith(".pdf")
        ).length;
      } catch (err) {
        log.error("[PDF][COUNT][ERR]", err);
      }
    }

    const py = spawn(command, spawnArgs);
    let output = "";
    let finalResult = null;

    py.stdout.on("data", (data) => {
      const lines = data
        .toString()
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter(Boolean);

      for (const line of lines) {
        log.info("[PY]", line);

        // 進度：由 [FILE] (i/total) 解析
        const fileMatch = line.match(/^\[FILE\]\s+\((\d+)\/(\d+)\)\s+/);
        if (fileMatch) {
          const current = parseInt(fileMatch[1], 10);
          const total =
            totalCount && totalCount > 0
              ? totalCount
              : parseInt(fileMatch[2], 10);
          const value = total > 0 ? Math.floor((current / total) * 100) : 0;
          mainWindow?.webContents.send("progress", { current, total, percent: value });
          continue;
        }

        const resultMatch = line.match(/^RESULT:(\d+),(\d+)$/);
        if (resultMatch) {
          finalResult = {
            success: parseInt(resultMatch[1], 10) || 0,
            fail: parseInt(resultMatch[2], 10) || 0,
          };
          continue;
        }

        output += `${line}\n`;
      }
    });

    py.stderr.on("data", (data) => {
      log.error("[PY][ERR]", data.toString());
    });

    py.on("error", reject);

    py.on("close", () => {
      if (finalResult) {
        resolve(finalResult);
        return;
      }

      try {
        const match = output.match(/(\d+)\s*,\s*(\d+)\s*$/m);
        if (!match) throw new Error("Missing result line");
        resolve({
          success: parseInt(match[1], 10) || 0,
          fail: parseInt(match[2], 10) || 0,
        });
      } catch (err) {
        log.error("無法解析結果:", output);
        reject(err);
      }
    });
  });
}

/* ======================
   IPC：OCR 重新命名
====================== */
ipcMain.handle("ocr-rename", async (_event, inputFolder, outputFolder) => {
  return runPythonExe("ocr_rename_ctc", [inputFolder, outputFolder]);
});

/* ======================
   [新增] IPC：報告分類（mock）
====================== */
ipcMain.handle("report-classify", async (_event, inputFolder, outputFolder) => {
  return runPythonExe("classify_ctc", [inputFolder, outputFolder]);
});

/* ======================
   IPC：選擇資料夾
====================== */
ipcMain.handle("select-folder", async () => {
  const result = await dialog.showOpenDialog({
    properties: ["openDirectory"],
  });
  if (result.canceled) return null;
  return result.filePaths[0];
});

/* ======================
   App lifecycle
====================== */
app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

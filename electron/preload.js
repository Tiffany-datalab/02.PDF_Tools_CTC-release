import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("electronAPI", {
  // 選單動作事件
  onMenuAction: (callback) => ipcRenderer.on("menu-action", callback),

  // 選單切換畫面事件
  onMenuNavigate: (callback) => ipcRenderer.on("menu:navigate", callback),

  // OCR 進度回報事件
  onProgress: (callback) => ipcRenderer.on("progress", callback),

  // 選擇資料夾
  selectFolder: () => ipcRenderer.invoke("select-folder"),

  // 選擇檔案
  selectFile: () => ipcRenderer.invoke("select-file"),

  // 通用 IPC 呼叫
  invoke: (channel, ...args) => ipcRenderer.invoke(channel, ...args)
});

<template>
  <div class="container">
    <!--- [修改] 標題區塊改為 header container --->
    <div class="header">
      <img class="logo" src="/CTC.png" alt="CTC Logo" />
      <h1>PDF Tools</h1>
    </div>

    <!-- OCR 區塊 -->
    <div v-if="currentScreen === 'rename'" class="form-box">
      <h2>1. 報告命名</h2>

      <div class="form-row">
        <label>來源資料夾</label>
        <input v-model="inputFolder" type="text" />
        <button class="btn-blue" @click="chooseFolder('input')">Browser</button>
      </div>

      <div class="form-row">
        <label>輸出資料夾</label>
        <input v-model="outputFolder" type="text" />
        <button class="btn-blue" @click="chooseFolder('output')">Browser</button>
      </div>

      <button class="btn-green" @click="runOcr">開始處理</button>

      <div class="progress-box">
        <progress :value="progress" max="100"></progress>
        <span>{{ progressText }}</span>
      </div>
    </div>

    <!-- [新增] 報告分類 -->
    <div v-else-if="currentScreen === 'classify'" class="form-box">
      <h2>2. 報告分類</h2>

      <div class="form-row">
        <label>來源資料夾</label>
        <input v-model="classifyInputFolder" type="text" />
        <button class="btn-blue" @click="chooseFolder('classifyInput')">Browser</button>
      </div>

      <div class="form-row">
        <label>輸出資料夾</label>
        <input v-model="classifyOutputFolder" type="text" />
        <button class="btn-blue" @click="chooseFolder('classifyOutput')">Browser</button>
      </div>

      <button class="btn-green" @click="runClassify">開始分類</button>

      <div class="progress-box">
        <progress :value="progress" max="100"></progress>
        <span>{{ progressText }}</span>
      </div>
    </div>

    <!-- 結果彈窗 -->
    <div v-if="showResult" class="modal-overlay">
      <div class="modal">
        <h3>處理完成</h3>
        <p><b>成功數量：</b>{{ result.success }} 筆</p>
        <p class="error-text"><b>失敗數量：</b>{{ result.fail }} 筆</p>
        <button class="btn-green" @click="showResult = false">關閉</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from "vue";

/* =========================
   狀態
========================= */
const inputFolder = ref("");
const outputFolder = ref("");
// [新增] 分類資料夾狀態
const classifyInputFolder = ref("");
const classifyOutputFolder = ref("");
const progress = ref(0);
const current = ref(0);
const total = ref(0);
const currentScreen = ref("");

const showResult = ref(false);
const result = ref({ success: 0, fail: 0 });

const progressText = computed(() => {
  const pct = Math.round(progress.value);
  if (total.value > 0) {
    return `Processing ${current.value} / ${total.value} (${pct}%)`;
  }
  return `Processing ${pct}%`;
});

/* =========================
   掛載事件
========================= */
onMounted(() => {
  if (window.electronAPI) {
    window.electronAPI.onProgress((_event, payload) => {
      if (payload && typeof payload === "object") {
        if (Number.isFinite(payload.percent)) progress.value = payload.percent;
        if (Number.isFinite(payload.current)) current.value = payload.current;
        if (Number.isFinite(payload.total)) total.value = payload.total;
        return;
      }
      if (typeof payload === "number") {
        progress.value = payload;
      }
    });

    window.electronAPI.onMenuNavigate((_event, payload) => {
      if (payload && (payload.screen === "rename" || payload.screen === "classify")) {
        currentScreen.value = payload.screen;
      }
    });
  }

  inputFolder.value = localStorage.getItem("inputFolder") || "";
  outputFolder.value = localStorage.getItem("outputFolder") || "";
  classifyInputFolder.value = localStorage.getItem("classifyInputFolder") || "";
  classifyOutputFolder.value = localStorage.getItem("classifyOutputFolder") || "";
});

/* =========================
   OCR 執行
========================= */
async function runOcr() {
  if (!inputFolder.value || !outputFolder.value) {
    alert("請先選擇來源與輸出資料夾");
    return;
  }

  progress.value = 0;
  current.value = 0;
  total.value = 0;

  try {
    const data = await window.electronAPI.invoke(
      "ocr-rename",
      inputFolder.value,
      outputFolder.value
    );

    progress.value = 100;

    result.value = {
      success: data.success || 0,
      fail: data.fail || 0,
    };
    showResult.value = true;
  } catch (err) {
    alert("OCR 執行失敗，請確認 ocr_rename_ctc.exe");
    console.error(err);
  }
}

/* =========================
   [新增] 報告分類（Mock）執行
========================= */
async function runClassify() {
  if (!classifyInputFolder.value || !classifyOutputFolder.value) {
    alert("請先選擇來源與輸出資料夾");
    return;
  }

  progress.value = 0;
  current.value = 0;
  total.value = 0;

  try {
    const data = await window.electronAPI.invoke(
      "report-classify",
      classifyInputFolder.value,
      classifyOutputFolder.value
    );

    progress.value = 100;

    result.value = {
      success: data.success || 0,
      fail: data.fail || 0,
    };
    showResult.value = true;
  } catch (err) {
    alert("報告分類執行失敗");
    console.error(err);
  }
}

/* =========================
   選擇資料夾
========================= */
async function chooseFolder(type) {
  const folder = await window.electronAPI.selectFolder();
  if (!folder) return;

  if (type === "input") {
    inputFolder.value = folder;
    localStorage.setItem("inputFolder", folder);
  } else if (type === "output") {
    outputFolder.value = folder;
    localStorage.setItem("outputFolder", folder);
  } else if (type === "classifyInput") {
    classifyInputFolder.value = folder;
    localStorage.setItem("classifyInputFolder", folder);
  } else if (type === "classifyOutput") {
    classifyOutputFolder.value = folder;
    localStorage.setItem("classifyOutputFolder", folder);
  }
}
</script>

<style>
/* === 標題樣式 === */
h1 {
  font-family: 'Roboto', sans-serif;
  font-size: 45px;
  font-weight: 900;
  color: #0c497a; /* 深藍色 */
  letter-spacing: 0.5px; /* 字距稍微拉開 */
  margin: 20px 0;
}
.header {
  position: relative;
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
}

.logo {
  position: fixed;
  top: 12px;
  left: 12px;

  width: 180px;      /* 840 / 2.5 = 336，整數比例縮放 */
  height: auto;     /* 一定要 auto */

  image-rendering: -webkit-optimize-contrast;
}

h2 {
  font-family: 'Roboto', sans-serif;
  font-weight: 600;
  font-size: 26px;
  text-align: center;

  margin-top: -6px;
  margin-bottom: 18px;

  color: #2f6fa3;

  display: inline-block;          /* 讓底線只跟著文字寬度 */
  padding-bottom: 6px;
  border-bottom: 2px solid #cce4fa;
}

.container {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 60px 10px 10px 10px;
}
.form-box {
  border: 1px solid #ccc;
  background: #f9f9f9;
  padding: 30px;
  margin-top: 10px;
  border-radius: 8px;
  width: 600px;
  box-shadow: 0 2px 5px rgba(0, 0, 0, 0.1);
}
.form-row {
  display: flex;
  align-items: center;
  margin-bottom: 12px;
  white-space: nowrap;
}
.form-row label {
  flex: 0 0 140px;
}
.form-row input{
  flex: 1;
  margin-right: 10px;
  padding: 6px 8px;
  border: 1px solid #ccc;
  border-radius: 4px;
}

.form-row select {
  flex: unset;
  width: auto;
  height: 25px;
  border: #bbb4b4 solid 1px;
  min-width: 200px;   /* 避免下拉框過短 */
}

.btn-blue {
  background-color: #125993;
  color: #fff;
  border: none;
  padding: 6px 12px;
  border-radius: 4px;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: 0 4px 6px #00000033;
  transition: all 0.2s ease;
}
.btn-blue:hover {
  background-color: #0056b3;
  box-shadow: 0 6px 10px rgba(0, 0, 0, 0.3); /* hover 陰影 */
}
.btn-green {
  background-color: #00763E;
  color: #fff;
  border: none;
  padding: 6px 15px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 16px;
  display: block;
  margin: 10px auto 10px auto;
  width: auto;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.2);
  transition: all 0.2s ease;
}
.btn-green:hover {
  background-color: #1e7e34;
  box-shadow: 0 6px 10px rgba(0, 0, 0, 0.3); /* hover 陰影 */
}

/* === 結果彈窗 === */
.modal-overlay {
  position: fixed;
  top: 0; left: 0;
  width: 100%; height: 100%;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  justify-content: center;
  align-items: center;
}
.modal {
  background: #fff;
  border: 1px solid #333;
  padding: 20px;
  border-radius: 6px;
  text-align: center;
  width: 300px;
}
.modal h3 {
  margin-bottom: 15px;
}
.modal p {
  font-size: 18px;
  margin: 10px 0;
}
.modal .error-text {
  color: red;
  font-weight: bold;
}

progress {
  width: 100%;
  height: 20px;
  -webkit-appearance: none; /* Chromium/Electron 樣式 */
  appearance: none;
  border-radius: 10px;
  overflow: hidden; /* 避免圓角被切掉 */
  background-color: #eee; /* 底色 */
}

progress::-webkit-progress-value {
  background-color: #28a745; 
  border-radius: 10px;
}

progress::-webkit-progress-bar {
  background-color: #eee; 
  border-radius: 10px;
}

.progress-box {
  margin-top: 20px;
  text-align: center;
}

.progress-box span {
  color: #f8304b;
  display: block;        /* 讓文字獨立一行 */
  margin-top: 6px;       /* 與進度條間距 */
  font-weight: bold;     /* 加粗 */
  font-size: 20px;       /* 放大 */
}

</style>

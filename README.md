# keeniche-downloads

Keeniche 軟體下載站 (https://dl.keeniche.com) 的網頁原始檔與軟體發佈檔案。頁面上方有「選擇軟體」下拉選單，選定後列出該軟體所有版本供下載。目前提供 K-Pilot。

## 結構

- `site/`：下載頁，Cloudflare Pages 以這個資料夾部署
- `site/catalog.json`：版本清單，由 GitHub Actions 在發佈 Release 時自動更新
- `site/<軟體代號>/latest.json`：給各軟體「Check update」讀取的更新資訊，同樣自動產生（例如 `site/k-pilot/latest.json`）
- `functions/[product]/[file].js`：讓 `https://dl.keeniche.com/<軟體代號>/<檔名>.zip` 從 GitHub Release 取檔（只放行 catalog.json 有登錄的檔案）
- `site/_routes.json`：限制只有必要路徑才會執行 function
- `scripts/update_catalog.py`、`.github/workflows/update-catalog.yml`：自動更新流程

## 客戶端與 K-Pilot 讀取的網址

- 更新資訊：`https://dl.keeniche.com/k-pilot/latest.json`

  ```json
  {
    "version": "1.2.0",
    "filename": "K_Pilot_v1.2.0.zip",
    "download_url": "https://dl.keeniche.com/k-pilot/K_Pilot_v1.2.0.zip"
  }
  ```

- 下載：`https://dl.keeniche.com/k-pilot/K_Pilot_v<版本>.zip`
- 下載頁：`https://dl.keeniche.com`

## 下載頁怎麼運作

- 頁面開啟時預設顯示 `default_product`（目前 `k-pilot`），使用者可用下拉選單切換軟體。
- 選定軟體後，上方顯示最新版，下方「所有版本」表列出全部版本（日期、大小、說明、下載、複製 SHA-256）。
- 可直接指定軟體的網址：`https://dl.keeniche.com/?p=<軟體代號>`，語言：`&lang=en`。
- 只有一個軟體時下拉選單仍會顯示；尚未發佈任何版本的軟體會顯示「即將發布」。

## 新增另一個軟體（只需做一次）

1. 編輯 `site/catalog.json`，在 `products` 陣列加入一個區塊（照 K-Pilot 複製後改）：

   ```json
   {
     "id": "motor-sim",
     "name": { "zh": "馬達模擬器", "en": "Motor Simulator" },
     "summary": { "zh": "一句話簡介。", "en": "One-line summary." },
     "platform": "Windows",
     "note": { "zh": "選填的安裝提醒。", "en": "Optional note." },
     "filename_template": "MotorSim_v{version}.zip",
     "download_base": "https://dl.keeniche.com/motor-sim/",
     "latest": { "version": "", "url": "" },
     "history": []
   }
   ```

   - `id`：只用小寫英文、數字、連字號，會成為網址的一段 (`/motor-sim/`)。
   - `filename_template`：該軟體 zip 的固定命名，`{version}` 會代入版本號，發佈時檔名必須完全一致。
   - `download_base`：固定為 `https://dl.keeniche.com/<id>/`。
2. 之後發佈該軟體的 Release，Tag 用 `<id>-v<版本>`，例如 `motor-sim-v1.0.0`。預設軟體（K-Pilot）的 Tag 仍是 `v1.2.0`，不需前綴。
3. 發佈後自動出現在下拉選單，並產生 `https://dl.keeniche.com/motor-sim/latest.json`。

## 發新版（約 3 分鐘）

1. 開 Releases → Draft a new release。
2. Tag 填版本號，例如 `v1.2.0`（三段式數字）；Title 填 `K-Pilot v1.2.0`。（K-Pilot 以外的軟體，Tag 要加軟體代號前綴，如 `motor-sim-v1.0.0`。）
3. 在說明欄寫更新說明（英文可省略）：

   ```
   ## 中文
   - 新增 XXX 功能
   - 修正 XXX 問題

   ## English
   - Added XXX
   - Fixed XXX
   ```

4. 把 zip 拖進 Attach binaries。**檔名必須是 `K_Pilot_v<版本>.zip`**，版本要和 Tag 一致，例如 Tag `v1.2.0` 就是 `K_Pilot_v1.2.0.zip`，大小寫也要相同。
5. Release label 維持 None，按 Publish release。
6. 到 Actions 分頁確認 `Update catalog on release` 是綠色勾勾。約 1 到 2 分鐘後，下載頁與 latest.json 就會更新為新版。

## 規則

- 每個軟體各自排序：同一軟體中版本號最大者為最新。
- Tag 不是版本號（例如 `beta`）、草稿與 pre-release 會被忽略。
- 版本號最大的會成為該軟體的「最新版本」，其餘列入「歷史版本」；補發舊版不會改變 latest.json。
- 檔名不符時 Actions 會顯示紅色叉叉，錯誤訊息會寫出應有的檔名。

## 修正已發佈的版本

- 說明寫錯：直接編輯該 Release 的說明，儲存後會自動重新產生。
- 手動重建：Actions → Update catalog on release → Run workflow → 輸入 tag。
- 請不要刪除舊版 Release；刪除 Release 不會自動從 catalog.json 移除，下載連結也會失效。

## 其他

- 改產品名稱、簡介、支援信箱：直接編輯 `site/catalog.json` 對應欄位（`latest` 與 `history` 由自動流程管理）。
- 本 repository 為公開，請勿放入未公開的原始碼、授權金鑰、密碼或客戶資料。

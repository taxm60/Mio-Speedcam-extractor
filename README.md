# MiVue 台灣測速照相點位

本專案將 Mio MiVue 5／6／7／C／J 系列的測速照相點更新檔解碼成 CSV，再把台灣範圍內的點位呈現在可縮放的 OpenStreetMap 地圖上。

| 檔案 | 用途 |
| --- | --- |
| [Speedcam_Data_TWN.zip](Speedcam_Data_TWN.zip) | 內含原始 BIN 的壓縮檔。 |
| [Speedcam_Data_TWN.bin](Speedcam_Data_TWN.bin) | MiVue 測速照相點原始二進位檔，本份樣本為 158,716 位元組。 |
| [extract_speedcam.py](extract_speedcam.py) | 讀取二進位索引、驗證紀錄結構、換算經緯度並匯出 CSV。 |
| [Speedcam_Data_TWN_taiwan.csv](Speedcam_Data_TWN_taiwan.csv) | 台灣經緯度範圍內的 3,398 筆紀錄，共 2,903 組不同座標。 |
| [Speedcam_Data_TWN_decoded.csv](Speedcam_Data_TWN_decoded.csv) | 完整解碼結果，共 7,871 筆，包含篩選範圍以外的點位。 |
| [convert-to-html.py](convert-to-html.py) | 讀取台灣 CSV，重建互動地圖。 |
| [Speedcam_Data_TWN_map.html](Speedcam_Data_TWN_map.html) | 內嵌台灣點位資料的獨立互動地圖。 |
| [index.html](index.html) | 同一份地圖的網站首頁版本，可用轉換程式獨立重建。 |

## 更新點位與重建地圖

把新版 `Speedcam_Data_TWN.bin` 放在本目錄。若下載的是 ZIP，先解壓縮。接著在本目錄執行以下指令。兩支程式只使用 Python 3.8 以上的標準函式庫，可離線執行。

```bash
python3 extract_speedcam.py
python3 convert-to-html.py
```

`extract_speedcam.py` 讀取 BIN，將 `_decoded.csv` 和 `_taiwan.csv` 寫到輸入檔所在目錄。`convert-to-html.py` 讀取程式同目錄的台灣 CSV，驗證 `latitude`、`longitude`、`value_16` 三個欄位，並把點位內嵌到 `Speedcam_Data_TWN_map.html`。HTML 樣板內建於程式中，可從 CSV 直接建立新地圖。

兩支程式都可接受來源檔路徑。轉換程式會預設把地圖寫在 CSV 所在目錄，也可用 `-o` 或 `--output` 指定輸出。成功執行時會覆寫同名輸出檔。如果也要更新網站首頁，請另外輸出 `index.html`。

```bash
python3 extract_speedcam.py path/to/Speedcam_Data_TWN.bin
python3 convert-to-html.py path/to/Speedcam_Data_TWN_taiwan.csv -o index.html
```

## 二進位格式與解碼步驟

以下結構是從此 BIN 樣本驗證出的格式。所有多位元組數值皆使用小端序。

1. `block_ranges()` 從檔案偏移 `0x24` 讀取 9 個 32 位元無號整數（`<9I`）。它們是第一層區塊的絕對檔案偏移。下一個區塊的起點就是上一個區塊的結束位置，最後一個第一層區塊以檔案結尾為界。
2. 每個第一層區塊先有 10 位元組標頭（`<5H`），共 5 個 16 位元無號整數，第一個值是區塊內的總紀錄數。接著是同樣由 9 個偏移組成的第二層索引。第二層的最後一個區塊以所在第一層區塊的結尾為界。
3. 每個第二層區塊也有 10 位元組標頭，第一個值是該區塊的紀錄數。程式檢查索引後第一個區塊的起點、所有偏移的順序、每區塊的資料長度是否等於「紀錄數 × 20」，以及第二層紀錄數加總是否等於第一層標頭的數值。內容驗證完成後才會寫出 CSV。
4. `decode()` 以 `<dd4B` 讀取每筆 20 位元組紀錄。前兩個 64 位元 IEEE 754 浮點數依序為緯度與經度，後面是 4 個 8 位元無號整數。

### 座標換算

原始緯度以 `DDMM.mmm…` 儲存，經度以 `DDDMM.mmm…` 儲存。小數點前倒數兩位與小數部分合起來代表十進位分。`decimal_degrees()` 用 `divmod(value, 100)` 拆出度數與分數，檢查分數小於 60 且座標在支援的非負範圍內，再用「度數 + 分數 ÷ 60」換算並取到小數第 6 位。

以偏移 `0x015584` 的紀錄為例，緯度原值 `2259.57478` 是 22 度 59.57478 分，換算為 `22.992913`。經度原值 `12008.67612` 是 120 度 8.67612 分，換算為 `120.144602`。

## CSV 欄位與台灣範圍

兩份 CSV 使用 UTF-8 BOM，經緯度固定輸出 6 位小數。`_taiwan.csv` 從完整結果保留北緯 **21.8–26.4°**、東經 **118.0–122.1°** 的紀錄，兩端皆包含。這是矩形經緯度篩選。同一座標的多筆紀錄會各自保留。

| 欄位 | 內容 |
| --- | --- |
| `offset` | 該紀錄在 BIN 中的起始位移，以十六進位表示，從檔案開頭的第 0 位元組起算。 |
| `latitude`、`longitude` | 換算後的十進位緯度與經度。 |
| `value_16` | 紀錄內從 0 起算的偏移 16 處的原始值。數值與抽查點位的公告速限吻合，推定單位為 km/h。 |
| `value_17`、`value_18`、`value_19` | 偏移 17 至 19 的原始值，欄位用途尚未確認。 |

## 互動地圖

直接用支援 WebGL 的瀏覽器開啟 [Speedcam_Data_TWN_map.html](Speedcam_Data_TWN_map.html)。頁面透過 CDN 載入 MapLibre GL JS 5.6.2，並從 OpenFreeMap 載入 Liberty 樣式及 OpenStreetMap 圖磚。這些資源需要網路連線。[OpenFreeMap 使用說明](https://openfreemap.org/quick_start/)

- **點位資料**。HTML 內的 `camera-data` JSON 來自台灣 CSV。產製地圖時，先依完全相同的經緯度合併，再將每組資料存成 `[緯度, 經度, [各筆推定速限]]`。保留速限陣列中的重複值，才能計算同座標的紀錄數。
- **地圖渲染**。瀏覽器將每組資料轉成一個 GeoJSON Point，按 GeoJSON 規則以 `[經度, 緯度]` 傳入。初始視野會涵蓋全部點位。在地圖縮放層級 0–14，MapLibre 會把相近點位聚合。綠色群組上的數字表示不同座標數，橘色標記代表單一座標。
- **地圖操作**。拖曳可平移，使用滾輪、右上角的 `＋／−` 或手機雙指可縮放。左下角顯示公制比例尺。點綠色群組會移到該群組並放大。
- **點位詳情與外部地圖**。點橘色標記可查看經緯度、不同的推定速限和紀錄筆數。點經緯度會在新分頁開啟附近可用的 Google 街景。點「在 OpenStreetMap 查看」可另開該座標的 OpenStreetMap 頁面。
- **地點搜尋**。輸入行政區或道路名稱，例如「高雄市左營區」或「台北市信義路一段」，按 Enter 或「搜尋」，再選擇結果。地圖會移到該地點並加上藍色標記。按 Esc 或點搜尋區以外的位置可收起結果。送出的關鍵字會交給 Photon 查詢台灣的 OpenStreetMap 地點，搜尋需要網路連線。[Photon API 文件](https://github.com/komoot/photon/blob/master/docs/api-v1.md)

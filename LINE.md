# 晨盤｜本人專用 LINE 早報

## 通知內容與範圍

每天臺北時間 08:00 觸發一次，包含週末及休市日。只通知已在指定官方帳號私訊訂閱的本人，全部股票合成一則文字訊息。每檔列出公司、代號、可取得的收盤日期與價格、最近七個完整臺北日內最新相符新聞的日期、媒體及標題。附原網站查詢連結和退訂方式。無法取得行情或新聞時明示缺漏，不填入樣本。來源只提供最近收盤，尚無交易日曆判定或歷史回補。連結指向查詢首頁，不是持久化報告。

僅採用既有市場來源，不呼叫 AI 或發送推論。三模型分析仍待獨立授權、當日快照持久化與來源使用驗證。網頁自選股保存在瀏覽器，不會自動上傳至 LINE。此版本不開放其他會員。

## 啟用順序

1. 在 [LINE Developers](https://developers.line.biz/console/) 核對本人現有官方帳號、Messaging API Channel 及免費方案。確認可推送額度和資料展示授權。不要開啟付費或加購。以本人 LINE 加官方帳號好友。
2. 在同一個受控雲端 PostgreSQL 套用 line_schema.sql，使用加密連線及僅限兩張表必要操作的角色。兩個函式必須共用相同資料庫。不可刪除傳送紀錄以重試。若沒有已授權的免費資料庫，保持關閉。
3. Vercel Production 伺服器端設定 .env.example 所列 LINE 變數。LINE_OWNER_USER_ID 為同一 Channel 的 Basic settings 內 Your user ID。LINE_BOT_USER_ID 為官方帳號的 bot userId，可由官方 GET /v2/bot/info 確認。兩者皆為 U 開頭的 ID。若沒有 LINE_BOT_USER_ID，可留空並將官方帳號的 @ 開頭基本 ID 填入 LINE_BOT_BASIC_ID，由伺服器向 LINE 核對取得。LINE_CHANNEL_SECRET 用於驗簽，LINE_CHANNEL_ACCESS_TOKEN 用於推播，DATABASE_URL 為 PostgreSQL 連線資訊。金鑰不得出現在對話、前端、Git 或截圖。
4. LINE_VERIFIED_FREE_LIMIT 僅可填正式確認的免費月額，不能填付費方案上限。額度型態不符、用量未知或剩餘不到保留量時停止。每次推送前比對官方 quota 與 consumption，預留 10%。此檢查無法代替免費方案核對，也不涵蓋其他系統的同時發送。
5. 部署至原專案，設定 Webhook URL 為 https://morning-desk-iota.vercel.app/api/line_bot ，執行 Verify，再開啟 Use webhook。驗簽使用原始請求內容。Verify 只測連線，不代表已推送。建議關閉對同一指令的自動回應以免混淆。
6. 單次測試期間將 LINE_TEST_ENABLED 設為 1。本人私訊「測試推播」，只可傳一次「晨盤｜LINE 推播連線測試」。回覆「取消測試」可停止尚未執行的測試。確認手機實收後將開關改回 0，保留一次性紀錄。
7. 將 LINE_DAILY_ENABLED 設為 1，LINE_CRON_SECRET 設為至少 32 字元的隨機秘密，僅存於 Vercel 與排程端。重新部署後本人私訊「訂閱 2330 2317」即可選兩檔，改清單重新送完整指令。支援 2330、2317、2454、2603、2881、2308。代號以半形空格分開，未支援的輸入不會更新。驗收時查 morning_line_owner.symbols。指令不另傳確認訊息。
8. 核對 Cloudflare Workers 免費方案。在 scheduler 目錄的 Worker 專案安全設定同一個 LINE_CRON_SECRET，部署 clock.js 與 wrangler.toml。UTC cron 為 0 0 * * *，對應臺北每天 08:00。只開一組排程。不要使用整點精度不足的排程重複觸發。排程只傳送驗證標頭，LINE 憑證保留在後端。
9. 以次日手機實收、伺服器紀錄和資料表比對驗收。查詢 SELECT id,state,updated_at FROM morning_line_once ORDER BY updated_at DESC LIMIT 10。accepted 表示平台受理，未保證收件。unknown、reserved 或 sending 可能已送出，先人工核對，不自動重送。rejected 檢查權杖、額度和收件資格。未訂閱或預檢阻擋不會新增發送紀錄，查 line_daily 函式紀錄。
10. 回覆「退訂」「停止推播」或封鎖官方帳號會清空訂閱；已交給平台的訊息無法撤回。緊急停用時先停 Cloudflare Cron，再將兩個開關改為 0 並重新部署。

## 驗收邊界

每天 08:00 觸發，允許 08:00–08:04 的排程延遲，超過時間不補傳。一天最多嘗試一次，網路、來源或額度異常可能收不到。PostgreSQL 以日期唯一鍵保留發送權，LINE 使用固定重試鍵。測試指令與每日訊息分開計算。測試環境使用 Python 標準庫、SQLite 相容測試及模擬 HTTP，不代表已接通正式 PostgreSQL 或 LINE。

執行 python -m unittest discover -s tests 及 node --input-type=module --check < scheduler/clock.js。正式驗收另測簽章、本人私訊、實際免費額度、一次性測試、排程、手機實收與退訂。

[LINE API](https://developers.line.biz/en/reference/messaging-api/) · [Webhook 驗簽](https://developers.line.biz/en/docs/messaging-api/verify-webhook-signature/) · [Cloudflare 排程](https://developers.cloudflare.com/workers/configuration/cron-triggers/)

# 晨盤｜雲端免費 AI 模組

本文件取代舊交接文件 B07 的本機推論與 AI 金鑰規劃。AI 僅使用 Cloudflare Workers AI 的雲端 REST API。沒有本機模型、付費備援、模型下載或自動升級。現階段是可供後端呼叫的新聞主題比較模組，尚未接上公開網頁或排程。

## 模型與資料

同一份公開行情與新聞輸入，依序交給 Qwen 3.8 27B、Llama 3.3 70B Instruct 及 Mistral Small 3.1 24B。三個模型共用同一供應商和額度。僅傳代號、截止日、收盤資料、標題、媒體和時間。來源連結留在後端。先確認資料允許第三方處理，勿傳入個人資料或私人清單。

每個模型回傳一個主題和最多三筆新聞編號，或標示證據不足。程式拒絕未知編號和不合格式的結果。shared_topics 只彙整至少兩個模型選中的主題，沒有查證標題真假或判斷漲跌成因。完整六維分析仍待整合。

## 免費保障及限制

- 只准使用已確認為 Workers Free 的帳號。三模型共享每日 10,000 Neurons，其他工作也會消耗額度。此數量不等於請求數。以[官方費率](https://developers.cloudflare.com/workers-ai/platform/pricing/)及當天帳號為準。
- 真正的超額阻擋依賴供應商的 Free 方案。程式無法自行核實帳單，若填錯帳號、方案變更或改為 Paid，仍可能產生費用。任何不確定情況均維持關閉。
- .env.example 僅為欄位清單。只在受控的雲端後端設定，勿放入瀏覽器。CLOUDFLARE_ACCOUNT_ID 與 CLOUDFLARE_API_TOKEN 使用同一免費帳號的最低必要權限。依[官方 REST 文件](https://developers.cloudflare.com/workers-ai/get-started/rest-api/)管理憑證。
- 取得真實外部呼叫授權並核對方案後，DESK_VERIFIED_FREE 填入帳號 ID、斜線和當日 UTC 日期，格式為 ACCOUNT_ID/YYYY-MM-DD。不可用排程自動填入。DESK_CLOUD_AI 預設為 0，經授權才可設為 1。到 UTC 換日即失效，臺北時間為 08:00，跨時批次下一次請求會停止。
- 每檔每次最多三個請求。遇到 HTTP 錯誤、額度不足、逾時或重新導向時終止該批次，禁止自動重試。部分成功只呈現有效結果。沒有新聞就不呼叫模型。尚未實作跨批次用量帳本、去重及自動核驗方案，勿開放公眾觸發。
- 在雲端工作環境從倉庫根目錄以 python -m worker.free_ai 2330 執行單檔，或由受控工作程序將既有行情端點的可信結果交給 worker.free_ai.analyze。即使沒有 AI 金鑰，原公開行情查詢仍可獨立運作。
- 測試使用 python -m unittest discover -s tests -p test_cloud_ai.py，完全隔離外部呼叫。正式驗收另需三個實際回應、來源核對、用量前後紀錄與帳單確認。測試資料不得發佈。

[Qwen](https://developers.cloudflare.com/workers-ai/models/qwen3.8-27b/) · [Llama](https://developers.cloudflare.com/workers-ai/models/llama-3.3-70b-instruct-fp8-fast/) · [Mistral](https://developers.cloudflare.com/workers-ai/models/mistral-small-3.1-24b-instruct/)

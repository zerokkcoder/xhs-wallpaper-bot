# xhs-wallpaper-bot

## 目录结构
```
xhs-wallpaper-bot/
├── .env.example          # 环境变量模板（存放免费 LLM API Key）
├── requirements.txt      # Python 依赖包列表
├── history.json          # 自动生成的历史主题去重记录（初始可不建，脚本会自动创建）
├── trend_engine.py       # 模块1：动态爆款风格发掘 + 9组Prompt与小红书文案生成
├── image_studio.py       # 模块2：免费生图 + iPhone锁屏预览图 + 九宫格首图海报排版
└── main.py               # 主入口：串联全流程执行
```
## 海外站的 Waffo 发布

GitHub Release 发布中英文封面、单张预览、商品图和两个独立 ZIP。`*_Preview_Pack.zip` 包含两张封面和 9 张样机预览，`*_4K_Pack.zip` 包含 9 张原图。英文九宫格封面优先用于生成 1200 × 1200 的 Waffo 商品图。原图 ZIP 留在 Release，供 wallpapercat 在确认付款后跳转下载，也可以从飞书通知下载用于百度网盘交付。公开 Release 的访问者可以直接下载 ZIP。

Release 文件上传完成后，Bot 用 `@waffo/pancake-ts` 创建对应环境的一次性商品。商品创建成功才更新配置仓库的 `catalog.json`，记录 `waffo_product_id`、`waffo_environment`（`test_mode` 或 `live_mode`）、`price_cents` 和 `currency`，并发送飞书通知。测试商品的飞书通知带【Waffo 测试】标记，网站首页也会标注 Test mode。公开目录和公开元数据保留封面和预览链接。

本地使用 Node.js 22 或更新版本，先在项目目录运行 `npm ci` 和 `pip install -r requirements.txt`，再运行 `python main.py`。本地变量写入已忽略的 `.env`。GitHub Actions 使用同名的仓库 Secrets。

- `WAFFO_ENVIRONMENT` 可设为 `test_mode`（默认）或 `live_mode`。在 GitHub Actions 的仓库 Variables（或同名 Secret）中设置。
- `WAFFO_MERCHANT_ID` 和 `WAFFO_PRIVATE_KEY` 使用 Waffo 后台 API 与开发中对应环境的凭据。Waffo 根据私钥实际选择 API 环境，切换模式时同步更换私钥。
- 只有一个活跃店铺时自动选择。多个活跃店铺时配置 `WAFFO_STORE_ID`。
- `WAFFO_WALLPAPER_PRICE_CENTS` 可选，填写 USD 美分的正整数，默认 `299`（US$2.99）。
- `GH_ASSET_REPO` 设为 wallpapercat 使用的 Release 和目录仓库 `zerokkcoder/wallpaper-assets`。

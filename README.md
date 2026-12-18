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
## 海外站的 Dodo 交付

每个壁纸包的 4K 原图 ZIP 上传到独立的 Dodo Digital Files 权益，再创建绑定该权益的单次购买商品。发布时还会把英文九宫格封面等比放进 1200 × 1200 的 JPG，上传为 Dodo 商品图。GitHub Release 归档中英文封面、单张预览、两个独立的 ZIP 和公开元数据。`*_Preview_Pack.zip` 包含两张封面和 9 张样机预览。`*_4K_Pack.zip` 包含 9 张原图，下载后可单独从 Release 删除，再用于百度网盘交付。在删除之前，公开 Release 的访问者也能下载原图 ZIP。公开目录在 Dodo 商品创建成功后才更新，新增条目记录 `dodo_product_id` 和 `dodo_environment`，并将 Dodo 返回的实际价格写入 `price_cents`（最小货币单位）和 `currency`。

- Actions Secret 使用 `DODO_PAYMENTS_API_KEY`。
- `DODO_WALLPAPER_PRICE_CENTS` 使用仓库的 Actions Secret。填写实际售价对应的 USD 美分正整数，例如 `299`。
- `DODO_PAYMENTS_ENVIRONMENT` 使用仓库的 Actions Secret。可设为 `test_mode` 使用测试密钥。两种模式都发布到配置的 GitHub 仓库并发送飞书通知。测试商品创建在 Dodo 测试环境，目录会记录商品环境，飞书卡片会标注【Dodo 测试】。默认模式为 `live_mode`。
- 新目录同步会清理旧的下载字段。历史 Release 文件需要单独处理。

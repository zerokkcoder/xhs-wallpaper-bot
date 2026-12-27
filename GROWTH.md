# Pocket Fresco 部署和运营

## 新品与历史订单

先部署 wallpaper-assets 的网站和 Worker，再推送生产仓库。原有商品 ID 及网址长期不变。新商品按编号复用 GitHub Release，例如 `wallpapers-0001`。每套正常上传 16 个文件，达到 50 套或再加 16 个将超过 800 个附件时切换编号。额外容量用于补传。保留现有标签、Release 及附件，旧订单依赖它们。

每套上传 9 张 WebP 样机、2 张 JPEG 封面、1 张 1080×1920 JPEG 免费样图、1 张商品图、2 个 ZIP 和 1 份元数据。样图源为第一张已通过审核的 4K 作品。公开 Release 仍可直接下载付费 ZIP。免费样图异常时继续上架。用 `python repair_sample.py pack-YYYYMMDD-HHMMSS path/to/4K_Wallpaper_01.jpg` 补传缺失样图并更新目录，需使用该套第一张 4K 原图。

## 如何找到 Google 参数

- [GA4](https://analytics.google.com/) 左下角「管理」→「数据收集和修改」→「数据流」→ 网站数据流。进入后可见 G- 开头的衡量 ID。在同一页的「Measurement Protocol API 密钥」中新建 Secret。
- GA4「管理」→「媒体资源设置」→「媒体资源详情」查看纯数字的媒体资源 ID。尚未创建时先创建媒体资源，添加网站数据流。
- [Search Console](https://search.google.com/search-console) 左上角选择或添加资源，选「网址前缀」，填写带末尾斜杠的站点网址。选择 HTML 标记，复制 content 引号内的字符串作为验证值，部署后点击「验证」。已通过 DNS 验证时跳过这一步。
- [Cloudflare](https://dash.cloudflare.com/) → Workers & Pages → 对应生产 Worker → Settings。站点公开变量放在 Build 的 Variables and secrets，Worker 运行配置放在 Variables and Secrets。两处需要分别设置。
- [GitHub Actions 配置](https://github.com/zerokkcoder/xhs-wallpaper-bot/settings/secrets/actions) 的 Secrets 和 Variables 两个选项卡对应下方的周报设置。Google 服务账号在 [Google Cloud](https://console.cloud.google.com/iam-admin/serviceaccounts) 创建。

## Cloudflare Workers

正式构建在 `site/astro.config.mjs` 中设置默认衡量 ID，Worker 的同一数据流在 `site/wrangler.jsonc` 设置。若要切换数据流，请同时更新两处及对应的 API Secret。生产仓库的 GitHub Actions 变量 `GA4_PROPERTY_ID` 已配置。仅凭这两个 ID 无法读取 Google 私有报表。

| 位置 | 名称 | 用途 |
| --- | --- | --- |
| 网站构建变量 | PUBLIC_GA4_MEASUREMENT_ID | 可覆盖正式构建默认值。显式设为空字符串可关闭前端统计 |
| 网站构建变量 | PUBLIC_GSC_VERIFICATION | Search Console 网址前缀属性验证标签的 content，DNS 验证可省略 |
| 网站构建变量 | PUBLIC_SAMPLE_MODE | 默认 all，off 隐藏入口，experiment 仅对同意统计者随机分组 |
| Worker 运行变量 | GA4_MEASUREMENT_ID | 同一网页数据流 ID |
| Worker 运行 Secret | GA4_API_SECRET | 同一数据流的 Measurement Protocol 密钥，不能设为 PUBLIC |

修改构建变量后重新构建。网站仅在同意后加载 GA4。注册两个事件范围的自定义维度 `pack_id` 和 `sample_group`。在 GA4 实时报告核对 view_item_list、select_item、view_item、preview_wallpaper、sample_impression、download_sample_click、begin_checkout。样图按钮点击和 download_pack_click 代表点击或下载请求，无法证明已保存到手机。

已同意且结账时能取得 GA 会话 ID 的正式订单，在收到签名验证通过的 order.completed 后提交 purchase。重复回调和刷新不重复发送。未同意、广告拦截、会话信息缺失、缺少付款金额或统计服务异常都可能漏报。统计请求不重试，财务以 Waffo 账单为准。退款未冲销。不能将某个搜索词直接关联到个人订单。

## 搜索与私有报告

1. 在 [Search Console](https://search.google.com/search-console) 验证 `https://wallpaper.starrudder.cc/` 并提交 [sitemap.xml](https://wallpaper.starrudder.cc/sitemap.xml)。分别检查网页和图片的索引、曝光、点击。GitHub Release 的跨域图片能否收录取决于实际抓取。
2. 启用 Google Search Console API 和 Google Analytics Data API，给同一个服务账号授予站点只读访问及 GA4 查看者权限。将完整 JSON 密钥存入生产仓库 Actions Secret `GOOGLE_SERVICE_ACCOUNT_JSON`。切勿上传到 Git。
3. 设置 Actions Variables `GSC_SITE`（默认上述网址，域名属性使用 sc-domain:域名）和 `GA4_PROPERTY_ID`（纯数字，留空只读取搜索数据）。
4. 如需私有周报，用 `pip install -r requirements-growth.txt` 安装依赖，在可信本机运行 `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`，将输出保存到密码管理器与 Actions Secret `GROWTH_REPORT_KEY`。公开仓库只上传加密附件。缺少密钥时只保存精简选题池。
5. 手动运行 Weekly search and conversion review 检查，之后每周一北京时间 04:15 更新。下载该次 growth-report，解压 growth.enc 到 output 目录，在本地设置同名密钥环境变量，执行以下命令。

```sh
python -c "from pathlib import Path; import os; from cryptography.fernet import Fernet; Path('output/growth.json').write_bytes(Fernet(os.environ['GROWTH_REPORT_KEY'].encode()).decrypt(Path('output/growth.enc').read_bytes()))"
```

周报使用截至三天前的滚动 28 天，包含按页面、日期和搜索类型划分的查询数据及 GA4 渠道、商品、分类、实验组统计。公开 keyword_pool.json 只含日期、标准化视觉主题和达到续作条件的商品 ID。至少两个日期有曝光、曝光加五倍点击达到 10 分才候选，最近 35 套同主题冷却。新商品达到 100 次详情浏览、3 次购买后按每百次浏览收入排序，只有保留在历史中的原创且符合冷却规则才能续作。这些阈值是首版运营假设。

每天北京时间 08:30、11:30 分别尝试单一视觉词与多词组合，14:30 季节，17:30 原创，20:30 续作。数据缺失或超过 14 天时回退。手动创意优先。周任务不生成壁纸。

## Pinterest 与试验

执行 `python pinterest_drafts.py ../wallpaper-assets/catalog.json` 生成本机 output/pinterest-drafts.csv。每天选 2～3 张，检查四边和小屏可读性，在 Pinterest 手动上传对应预览图，使用 CSV 中带 UTM 的商品页链接。脚本不会自动发帖。

先用 all 收集基线，再切换 experiment。固定同一浏览器的分组，已同意者中约一半看到样图。比较 sample 和 control 的 revenue_usd_per_100_views、purchase_per_100_views、download_sample_click_per_100_views，同时检查渠道构成和样本量。分母是详情页浏览次数，不能当作独立访客。实验期间不在图片 Sitemap 列出样图。流量少时保留数据，不据此判定胜负。

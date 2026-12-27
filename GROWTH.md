# Pocket Fresco 部署和运营

## 新品与历史订单

先部署 wallpaper-assets 的网站和 Worker，再推送生产仓库。原有商品 ID 及网址长期不变。新商品按编号复用 GitHub Release，例如 `wallpapers-0001`。每套正常上传 16 个文件，达到 50 套或再加 16 个将超过 800 个附件时切换编号。额外容量用于补传。保留现有标签、Release 及附件，旧订单依赖它们。

每套上传 9 张 WebP 样机、2 张 JPEG 封面、1 张 1080×1920 JPEG 免费样图、1 张商品图、2 个 ZIP 和 1 份元数据。样图源为第一张已通过审核的 4K 作品。公开 Release 仍可直接下载付费 ZIP。免费样图异常时继续上架。用 `python repair_sample.py pack-YYYYMMDD-HHMMSS path/to/4K_Wallpaper_01.jpg` 补传缺失样图并更新目录，需使用该套第一张 4K 原图。

## 每周 AI 市场调研

北京时间每周一 04:15，Weekly AI wallpaper research 运行一次。复用现有 LLM_API_KEY、LLM_BASE_URL 和 LLM_MODEL。可手动触发该工作流或本地运行 `python market_analyst.py`。只调用文字模型，不生图、建商品或读取访客信息。

1. 从 Bing 的英语地区搜索建议、Wallpapers.com 手机壁纸列表和 WallpapersCraft 下载排序分类提取视觉词。网页接口可能变化，单个来源不可用时继续尝试其他来源。
2. 程序只保留可用的视觉词，去掉重复组合。模型从候选编号中挑选并排序，不把网页原文交给生图系统。每组至少 7 个有效候选才更新 `keyword_pool.json`，不足时保留上次结果。
3. `signals` 记录来源及去重后的词组合出现次数。搜索建议反映联想词，公开图库反映供给和分类，不能当作真实搜索量、销售额或付费意向。季节档将 `observed` 观察词与南北半球当季主题结合，完整短语属于创意假设。
4. 选题池有效期 14 天。同一天的市场选题不重复视觉词，最近 35 套同词组合冷却，失败、过期、没有可用主题时回退原创。历史保留来源、选题和档位。每日工作流仍只有五次。

| 北京时间 | 优先来源 |
| --- | --- |
| 08:30 | 长青视觉主题 |
| 11:30 | 细分多词组合 |
| 14:30 | 临近节日优先，否则选择季节主题 |
| 17:30 | 自由原创 |
| 20:30 | 从近期作品中选择未续写且满足冷却要求的系列，否则原创 |

手动指定创意始终优先。网页保留商品分类、图片站点地图和免费样图。设置 PUBLIC_SAMPLE_MODE=off 并重新构建可隐藏样图入口。

## Pinterest

运行 `python pinterest_drafts.py ../wallpaper-assets/catalog.json` 生成本机 output/pinterest-drafts.csv。人工选择作品，检查四边和手机可读性，再发布带商品页链接的素材。脚本不会自动发帖。

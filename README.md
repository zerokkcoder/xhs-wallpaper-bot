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
## 创意策划与生图

`trend_engine.py` 用下面的输入生成整套策划，Cloudflare 生图、4K 上采样、样机、九宫格和后续发布仍由现有流程执行。

| 输入 | 触发条件 |
| --- | --- |
| 当前时间 | 不传创意时自动读取北京时间。节前 7 天至节后 1 天，优先为最近且本年度尚未自动用过的节日策划，其余运行根据历史安排自由原创或自动续作。支持元旦、情人节、国庆节、万圣节、圣诞节及春节、元宵、端午、七夕、中秋。 |
| 可选自然语言 `--idea` | 优先采用指定的原创主题、节日、风格或动漫影视 IP。可以直接写角色、想保留的特征，或提及 Bot 历史中已有的作品标题。 |
| `history.json` | 最近作品的构图、风格、标题和主题作为避重上下文，并保留旧字符串记录的标题去重。 |

定时五档与每周 AI 市场调研见 [部署和运营说明](GROWTH.md)。未指定档位且没有节日题材时，最近三套未自动续作，且最近 12 套中有与本次至少间隔三套、尚未自动续写的原创作品，就为该作品策划续作。历史为空时先积累原创作品。节日题材优先，自动续作取材于自己的原创记录。

续作和 IP 创作会提取共享的视觉识别特征，用于每张提示词，同时安排新事件、姿态和镜头。已知历史作品按标题查找，这些记录会随发布流程保留。用于付费发布的 IP 请确认拥有相应商业使用权。

**策划输出**包含 `theme_name`、`en_title`、`en_description`、`tags`、`xhs_copy`、候选构思 `concepts`、选中编号 `selected_concept`、`shots`、`prompts` 和 `creative`。每个 `shots` 条目有 `role`、`scale`、`layout`、`scene`。`creative` 记录来源、时间、1–2 种美学、媒介、主体、环境、色板、总体构图、视觉故事及 IP 身份描述（如适用）。完整策划写入该套输出目录的 `creative_plan.json`。

**多样性校验**要求最近三套使用不同的主美学与总体构图，避开近 24 套中相似的主体和环境或故事组合，检查保留历史中的中英文标题重复或近似。九张图共享媒介、色板、光线与叙事，至少有三种景别、五种布局，连续两张的布局不同，且每个场景描述不同。自动策划还检查最近八条结构化记录中的核心意象，两个英文名词短语的中心词同时重合时重新策划，自动续作豁免其原作。策划校验最多尝试四次，仍失败就停止本次生图。

**候选图审核**在本地质检后、超分和添加样机前，用已有 Cloudflare 账号调用 Workers AI 的 Llama 4 Scout 检查原图中的界面元素、文字水印、明显肢体错误和严重瑕疵。每套额外消耗视觉推理额度，通常至少 9 次，重绘和账号重试会增加调用。拒收后在原有生图预算内重绘，只有明确通过的候选才入选。所有账号审核失败或返回无法识别的结果时停止发布。锁屏预览根据各区域亮度选择深浅文字。

离线回归测试运行 `python -m unittest test_wallpaper`，不调用在线模型。

定时策划先轮换历史中最久未出现的主媒介家族，再在该家族内轮换具体风格。同等情况下优先使用地区艺术传统和历史流派。七个家族包括版画、绘画、手绘动画与线稿、手工立体、平面构成、复古数码和光影空间。三个候选使用不同家族，选中方案必须使用本次轮换的主风格，其具体制作质感会写入每张图的提示词。系统还轮换反常规则、尺度错位、形态变形、双义剪影和意外运作系统，要求模型提出可见的故事钩子。近期原创和节日系列的核心意象也会避重。手动传入 `--idea` 时可自由指定美术风格。

风格词表覆盖地区传统、历史流派、版画、手绘、织物与立体工艺、摄影、平面及复古数码艺术。地区条目包括中国工笔、日本浮世绘、韩国民画、南亚细密画、西非肯特织物、安第斯织物、墨西哥壁画及太平洋树皮布等，也可轮换到铜版蚀刻、蓝晒、点彩、达达拼贴、炭笔、蜡染、针孔摄影等技法。仅借鉴材质、构图和制作技法，图案和故事使用原创内容。定时任务每次从三个家族各取一个候选，避免重复传入整库。策划记录主风格的 `style_tradition`，便于回看轮换结果。[V&A 亚洲馆藏](https://www.vam.ac.uk/collections) · [芝加哥艺术博物馆馆藏](https://www.artic.edu/collection) · [Te Papa 馆藏](https://www.tepapa.govt.nz/discover-collections) · [Tate 艺术术语](https://www.tate.org.uk/art/art-terms)

日常直接运行 `python main.py`。本地用 `python main.py --plan-only --idea "续写《云阶寄信》，保留银色围巾和空中铁路，改成雨夜送信"` 可只查看策划。GitHub Actions 定时运行和手动运行均自动选题。

创作流程借鉴 [wallpaper-explorer](https://github.com/chen0610/wallpaper-explorer) 的探索到系列流程，以及 [wallpaper-studio](https://github.com/chen0610/wallpaper-studio) 的差异化视觉方向和屏幕安全区。

## 海外站的 Waffo 发布

GitHub Release 发布中英文封面、单张预览、商品图和两个独立 ZIP。`*_Preview_Pack.zip` 包含两张封面和 9 张样机预览，`*_4K_Pack.zip` 包含 9 张原图。英文九宫格封面优先用于生成 1200 × 1200 的 Waffo 商品图。原图 ZIP 留在 Release，供 Pocket Fresco 在确认付款后跳转下载，也可以从飞书通知下载用于百度网盘交付。公开 Release 的访问者可以直接下载 ZIP。

Release 文件上传完成后，Bot 用 `@waffo/pancake-ts` 创建对应环境的一次性商品。商品创建成功才更新配置仓库的 `catalog.json`，记录 `waffo_product_id`、`waffo_environment`（`test_mode` 或 `live_mode`）、`price_cents` 和 `currency`，并发送飞书通知。测试商品的飞书通知带【Waffo 测试】标记，网站首页也会标注 Test mode。公开目录和公开元数据保留封面、预览链接及与 `preview_urls` 逐项对应的英文 `preview_descriptions`。描述复用策划中的镜头场景。旧记录可省略此字段。

本地使用 Node.js 22 或更新版本，先在项目目录运行 `npm ci` 和 `pip install -r requirements.txt`，再运行 `python main.py`。本地变量写入已忽略的 `.env`。GitHub Actions 使用同名的仓库 Secrets。

- `WAFFO_ENVIRONMENT` 可设为 `test_mode`（默认）或 `live_mode`。在 GitHub Actions 的仓库 Variables（或同名 Secret）中设置。
- `WAFFO_MERCHANT_ID` 和 `WAFFO_PRIVATE_KEY` 使用 Waffo 后台 API 与开发中对应环境的凭据。Waffo 根据私钥实际选择 API 环境，切换模式时同步更换私钥。
- 只有一个活跃店铺时自动选择。多个活跃店铺时配置 `WAFFO_STORE_ID`。
- `WAFFO_WALLPAPER_PRICE_CENTS` 可选，填写 USD 美分的正整数，默认 `299`（US$2.99）。
- `GH_ASSET_REPO` 设为 Pocket Fresco 使用的 Release 和目录仓库 `zerokkcoder/wallpaper-assets`。

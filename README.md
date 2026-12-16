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
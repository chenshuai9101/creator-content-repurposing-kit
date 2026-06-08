# Creator Content Repurposing Kit / 创作者内容复用工具包

English | [中文](#中文说明)

## English

Creator Content Repurposing Kit is a free and open-source local tool that turns long-form transcripts into reusable content assets.

Paste a YouTube transcript, podcast transcript, livestream notes, course transcript, or article draft, then generate:

- Summary
- 10 content angles
- Short video scripts
- X/Twitter posts
- LinkedIn posts
- Xiaohongshu-style posts
- Newsletter draft
- 20 title ideas
- 7-day content calendar
- Markdown export
- CSV index export

The short-term goal of this project is user trust:

- Free and open source
- Runs locally
- Bring your own OpenAI API key
- Stores drafts in local SQLite
- No account required
- No paid plans in the project description
- Template mode works without an API key

## Quick Start

```bash
cd "/Users/muyunye/Desktop/Creator Content Repurposing Kit"
python3 app.py
```

Open:

```text
http://127.0.0.1:8899
```

## Enable AI Mode

```bash
export OPENAI_API_KEY="your_api_key"
export OPENAI_MODEL="gpt-4.1-mini"
python3 app.py
```

Force template mode:

```bash
TEMPLATE_ONLY=1 python3 app.py
```

## Configuration

Optional environment variables:

```bash
OPENAI_MODEL=gpt-4.1-mini
HOST=127.0.0.1
PORT=8899
MAX_TRANSCRIPT_CHARS=12000
TEMPLATE_ONLY=0
```

## Safety Notes

The tool should not invent facts, revenue numbers, credentials, scientific claims, or case studies. Review all AI output before publishing.

## Feedback

If you have suggestions, questions, or would like to discuss use cases, feel free to contact:

```text
chenshuai9101@163.com
```

---

## 中文说明

Creator Content Repurposing Kit 是一个完全免费开源的本地工具，用来把长内容文字稿拆成多平台内容资产。

你可以粘贴 YouTube 视频文字稿、播客文字稿、直播记录、课程文字稿或文章草稿，然后生成：

- 内容摘要
- 10 个内容角度
- 短视频脚本
- X/Twitter 帖子
- LinkedIn 帖子
- 小红书风格文案
- Newsletter 草稿
- 20 个标题
- 7 天内容日历
- Markdown 导出
- CSV 索引导出

这个项目短期目标是获取用户信任：

- 免费开源
- 本地运行
- 用户自带 OpenAI API Key
- 草稿保存在本地 SQLite
- 不需要注册账号
- 项目说明里不写付费套餐
- 没有 API Key 时也能使用模板模式

## 快速启动

```bash
cd "/Users/muyunye/Desktop/Creator Content Repurposing Kit"
python3 app.py
```

打开：

```text
http://127.0.0.1:8899
```

## 启用 AI 模式

```bash
export OPENAI_API_KEY="你的_api_key"
export OPENAI_MODEL="gpt-4.1-mini"
python3 app.py
```

强制模板模式：

```bash
TEMPLATE_ONLY=1 python3 app.py
```

## 配置项

可选环境变量：

```bash
OPENAI_MODEL=gpt-4.1-mini
HOST=127.0.0.1
PORT=8899
MAX_TRANSCRIPT_CHARS=12000
TEMPLATE_ONLY=0
```

## 安全说明

工具不应编造事实、收益数字、资质、科学结论或案例。发布 AI 生成内容前，请人工核对。

## 交流与反馈

如果你对这个项目有建议、问题或想交流使用场景，可以联系：

```text
chenshuai9101@163.com
```


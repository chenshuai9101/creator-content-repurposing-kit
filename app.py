#!/usr/bin/env python3
import csv
import io
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "content_kits.db"
MODEL = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")
MAX_TRANSCRIPT_CHARS = int(os.environ.get("MAX_TRANSCRIPT_CHARS", "12000"))


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            create table if not exists kits (
                id integer primary key autoincrement,
                created_at text not null,
                source_title text not null,
                creator_profile text,
                target_language text,
                tone text,
                platforms text,
                result_json text not null
            )
            """
        )


def esc(value):
    return (
        str(value or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def now_utc():
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def read_body(handler):
    length = int(handler.headers.get("Content-Length", 0))
    return handler.rfile.read(length).decode("utf-8")


def save_kit(data, result):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            insert into kits (
                created_at, source_title, creator_profile, target_language,
                tone, platforms, result_json
            ) values (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now_utc(),
                data.get("source_title", ""),
                data.get("creator_profile", ""),
                data.get("target_language", ""),
                data.get("tone", ""),
                data.get("platforms", ""),
                json.dumps(result, ensure_ascii=False),
            ),
        )
        return cur.lastrowid


def list_kits():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute(
            """
            select id, created_at, source_title, target_language, tone, platforms
            from kits
            order by id desc
            limit 100
            """
        ).fetchall()


def get_kit(kit_id):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("select * from kits where id = ?", (kit_id,)).fetchone()
    if not row:
        return None
    data = dict(row)
    data["result"] = json.loads(data["result_json"])
    return data


def build_prompt(data):
    transcript = (data.get("transcript") or "")[:MAX_TRANSCRIPT_CHARS]
    return f"""
You are a content strategist helping creators repurpose one long-form transcript into a multi-platform content kit.

Source title:
{data.get("source_title", "")}

Creator profile:
{data.get("creator_profile", "")}

Target platforms:
{data.get("platforms", "")}

Tone:
{data.get("tone", "")}

Target language:
{data.get("target_language", "")}

Transcript:
{transcript}

Return ONLY valid JSON with these exact keys:
{{
  "summary": "A concise summary of the source content",
  "content_angles": ["10 reusable angles or hooks"],
  "short_video_scripts": [
    {{"title": "script title", "hook": "first 3 seconds", "script": "45-90 second script", "cta": "soft CTA"}}
  ],
  "x_posts": ["10 concise X/Twitter posts"],
  "linkedin_posts": ["3 thoughtful LinkedIn posts"],
  "xiaohongshu_posts": ["3 Xiaohongshu-style posts with title and body"],
  "newsletter": "A newsletter draft",
  "title_bank": ["20 title ideas"],
  "content_calendar": [
    {{"day": "Day 1", "platform": "platform name", "post": "what to publish"}}
  ],
  "notes": "Short notes about assumptions, missing context, and how to improve the output"
}}

Rules:
- Do not invent facts, credentials, revenue numbers, client names, or scientific claims.
- If the transcript lacks detail, mark assumptions clearly in notes.
- Preserve the creator's point of view.
- Make the output directly usable but not spammy.
""".strip()


def call_openai(data):
    if os.environ.get("TEMPLATE_ONLY") == "1":
        return None
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None

    payload = {
        "model": MODEL,
        "input": [
            {
                "role": "system",
                "content": "Return strict JSON only. You repurpose content without inventing facts.",
            },
            {"role": "user", "content": build_prompt(data)},
        ],
        "max_output_tokens": 3200,
        "temperature": 0.45,
    }
    req = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OpenAI API error {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"OpenAI API network error: {exc.reason}") from exc

    text = body.get("output_text", "")
    if not text:
        chunks = []
        for item in body.get("output", []):
            for content in item.get("content", []):
                if content.get("type") in {"output_text", "text"} and content.get("text"):
                    chunks.append(content["text"])
        text = "\n".join(chunks)
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Model returned non-JSON content: {text[:500]}") from exc


def fallback_generate(data):
    title = data.get("source_title") or "Untitled Source"
    profile = data.get("creator_profile") or "independent creator"
    language = data.get("target_language") or "English"
    tone = data.get("tone") or "clear and useful"
    platforms = data.get("platforms") or "X, LinkedIn, Xiaohongshu, newsletter, short video"
    angles = [
        f"What {title} teaches beginners",
        "A common mistake people make in this topic",
        "The simple framework from the transcript",
        "A before-and-after lesson",
        "One practical takeaway to apply today",
        "A controversial opinion worth discussing",
        "A checklist version of the main idea",
        "A short story from the source content",
        "A myth-versus-reality post",
        "A question that starts a community discussion",
    ]
    short_scripts = [
        {
            "title": f"Main lesson from {title}",
            "hook": "Most people miss the simplest part of this idea.",
            "script": (
                f"Here is the core idea from {title}. Start with the problem, explain the mistake, "
                "then give one practical step the audience can try today. Keep examples concrete and avoid unsupported claims."
            ),
            "cta": "Save this and test it on your next project.",
        },
        {
            "title": "Mistake to avoid",
            "hook": "If you are doing this, you may be making the process harder than it needs to be.",
            "script": (
                "Open with the mistake, explain why it happens, then show a better replacement behavior. "
                f"Use a {tone} tone and speak from the perspective of {profile}."
            ),
            "cta": "Comment with the part you want to improve next.",
        },
    ]
    x_posts = [f"{i}. A reusable takeaway from {title}: turn one long idea into one concrete action for your audience." for i in range(1, 11)]
    linkedin_posts = [
        f"I revisited {title} and one point stood out: useful content becomes stronger when it is specific. The practical move is to turn each broad idea into a checklist, example, or story.",
        f"For {profile}, the best content is not more content. It is clearer packaging of the same thinking for different contexts. That is what this kit helps with.",
        f"A simple content workflow: summarize the source, extract 10 angles, write short scripts, then schedule posts across {platforms}. This keeps the message consistent without copying the same post everywhere.",
    ]
    xhs_posts = [
        f"标题：从《{title}》拆出的实用内容灵感\n正文：这条内容适合做成短视频、图文和 newsletter。重点不是复制原文，而是提炼一个具体问题、一个解决动作、一个可保存的清单。",
        "标题：长内容怎么拆成一周选题\n正文：先找核心观点，再拆成误区、步骤、案例、清单、对比、故事和行动建议。每个平台换表达方式，不换事实。",
        "标题：内容复用不是洗稿\n正文：真正有效的复用，是把同一个观点改写成不同使用场景下更容易理解的版本。",
    ]
    title_bank = [f"{i}. {angle}" for i, angle in enumerate(angles + angles, start=1)][:20]
    calendar = [
        {"day": "Day 1", "platform": "LinkedIn", "post": "Publish the strongest lesson as a short essay."},
        {"day": "Day 2", "platform": "X", "post": "Post 3 concise takeaways as separate posts."},
        {"day": "Day 3", "platform": "Short Video", "post": "Record the main mistake-to-avoid script."},
        {"day": "Day 4", "platform": "Xiaohongshu", "post": "Publish a checklist-style note."},
        {"day": "Day 5", "platform": "Newsletter", "post": "Send the summary plus one practical exercise."},
        {"day": "Day 6", "platform": "Short Video", "post": "Record the framework script."},
        {"day": "Day 7", "platform": "All", "post": "Ask the audience which topic to expand next."},
    ]
    return normalize_result(
        {
            "summary": f"Template mode summary for {title}. Add an API key to generate a richer content kit in {language}.",
            "content_angles": angles,
            "short_video_scripts": short_scripts,
            "x_posts": x_posts,
            "linkedin_posts": linkedin_posts,
            "xiaohongshu_posts": xhs_posts,
            "newsletter": f"Subject: A practical takeaway from {title}\n\nThis issue turns one long-form source into a practical set of ideas. The main point: choose one useful idea, make it specific, then adapt it for each platform without changing the facts.",
            "title_bank": title_bank,
            "content_calendar": calendar,
            "notes": "Template mode was used. Add transcript detail, audience profile, examples, and platform goals for better output.",
        }
    )


def normalize_result(result):
    defaults = {
        "summary": "",
        "content_angles": [],
        "short_video_scripts": [],
        "x_posts": [],
        "linkedin_posts": [],
        "xiaohongshu_posts": [],
        "newsletter": "",
        "title_bank": [],
        "content_calendar": [],
        "notes": "",
    }
    for key, value in defaults.items():
        result.setdefault(key, value)
    for key in ("content_angles", "short_video_scripts", "x_posts", "linkedin_posts", "xiaohongshu_posts", "title_bank", "content_calendar"):
        if not isinstance(result[key], list):
            result[key] = [str(result[key])]
    return result


def generate_kit(data):
    ai_result = call_openai(data)
    if ai_result:
        return normalize_result(ai_result)
    return fallback_generate(data)


def kit_to_markdown(row):
    result = row["result"]
    lines = [
        f"# {row['source_title']}",
        "",
        f"Created: {row['created_at']}",
        f"Language: {row['target_language']}",
        f"Tone: {row['tone']}",
        f"Platforms: {row['platforms']}",
        "",
        "## Summary",
        result.get("summary", ""),
        "",
        "## Content Angles",
    ]
    lines.extend(f"- {item}" for item in result.get("content_angles", []))
    lines.extend(["", "## Short Video Scripts"])
    for item in result.get("short_video_scripts", []):
        if isinstance(item, dict):
            lines.extend(
                [
                    f"### {item.get('title', 'Untitled')}",
                    f"Hook: {item.get('hook', '')}",
                    "",
                    item.get("script", ""),
                    "",
                    f"CTA: {item.get('cta', '')}",
                    "",
                ]
            )
        else:
            lines.append(f"- {item}")
    sections = [
        ("X Posts", "x_posts"),
        ("LinkedIn Posts", "linkedin_posts"),
        ("Xiaohongshu Posts", "xiaohongshu_posts"),
        ("Title Bank", "title_bank"),
    ]
    for heading, key in sections:
        lines.extend(["", f"## {heading}"])
        lines.extend(f"- {item}" for item in result.get(key, []))
    lines.extend(["", "## Newsletter", result.get("newsletter", ""), "", "## Content Calendar"])
    for item in result.get("content_calendar", []):
        if isinstance(item, dict):
            lines.append(f"- {item.get('day', '')} | {item.get('platform', '')}: {item.get('post', '')}")
        else:
            lines.append(f"- {item}")
    lines.extend(["", "## Notes", result.get("notes", "")])
    return "\n".join(lines)


def export_csv_bytes():
    rows = list_kits()
    output = io.StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=["id", "created_at", "source_title", "target_language", "tone", "platforms"],
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(dict(row))
    return output.getvalue().encode("utf-8-sig")


def layout(title, body):
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <style>
    :root {{
      --ink: #17202a;
      --muted: #5d6875;
      --line: #d8dee6;
      --soft: #f6f8fb;
      --accent: #0f766e;
      --accent-dark: #115e59;
      --warn: #92400e;
      --white: #ffffff;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--ink);
      background: var(--white);
      line-height: 1.5;
    }}
    header {{
      position: sticky;
      top: 0;
      z-index: 5;
      background: white;
      border-bottom: 1px solid var(--line);
    }}
    nav {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 14px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
    }}
    .brand {{ font-size: 17px; font-weight: 800; }}
    .links {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    a {{ color: var(--accent-dark); text-decoration: none; }}
    .links a {{ color: var(--ink); padding: 7px 10px; border-radius: 6px; }}
    .links a:hover {{ background: var(--soft); }}
    main {{ max-width: 1180px; margin: 0 auto; padding: 28px 20px 60px; }}
    h1 {{ font-size: clamp(30px, 4vw, 46px); line-height: 1.08; margin: 16px 0 12px; letter-spacing: 0; }}
    h2 {{ font-size: 22px; margin: 28px 0 12px; letter-spacing: 0; }}
    h3 {{ font-size: 17px; margin: 20px 0 8px; letter-spacing: 0; }}
    p {{ color: var(--muted); margin: 0 0 14px; }}
    .grid {{ display: grid; grid-template-columns: minmax(0, 1fr) 410px; gap: 24px; align-items: start; }}
    .panel {{ border: 1px solid var(--line); border-radius: 8px; background: var(--soft); padding: 18px; }}
    .metrics {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin: 20px 0; }}
    .metric {{ border: 1px solid var(--line); border-radius: 8px; padding: 14px; min-height: 88px; }}
    .metric strong {{ display: block; font-size: 24px; margin-bottom: 4px; }}
    .metric span {{ color: var(--muted); font-size: 13px; }}
    form {{ display: grid; gap: 13px; }}
    label {{ display: grid; gap: 6px; font-weight: 700; font-size: 14px; }}
    input, textarea, select {{
      width: 100%;
      border: 1px solid #c8d1dc;
      border-radius: 6px;
      padding: 10px 11px;
      font: inherit;
      background: white;
      color: var(--ink);
    }}
    textarea {{ min-height: 118px; resize: vertical; }}
    textarea.large {{ min-height: 260px; }}
    button, .button {{
      border: 0;
      border-radius: 6px;
      min-height: 42px;
      padding: 10px 14px;
      font: inherit;
      font-weight: 800;
      background: var(--accent);
      color: white;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
    }}
    button:hover, .button:hover {{ background: var(--accent-dark); color: white; }}
    .secondary {{ background: white; color: var(--ink); border: 1px solid var(--line); }}
    .secondary:hover {{ background: var(--soft); color: var(--ink); }}
    .notice {{ border-left: 4px solid var(--accent); background: #edf8f6; color: #134e4a; padding: 10px 12px; margin: 14px 0; }}
    .warn {{ border-left-color: var(--warn); background: #fffbeb; color: #713f12; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 14px; }}
    th, td {{ border-bottom: 1px solid var(--line); padding: 10px 8px; text-align: left; vertical-align: top; }}
    th {{ color: var(--muted); font-weight: 800; }}
    .result {{ border: 1px solid var(--line); border-radius: 8px; padding: 18px; background: white; margin: 16px 0; }}
    .copybox {{ white-space: pre-wrap; overflow-wrap: anywhere; background: var(--soft); border: 1px solid var(--line); border-radius: 8px; padding: 14px; }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 10px; margin: 16px 0; }}
    .small {{ color: var(--muted); font-size: 13px; }}
    @media (max-width: 900px) {{
      nav {{ align-items: flex-start; flex-direction: column; }}
      .grid {{ grid-template-columns: 1fr; }}
      .metrics {{ grid-template-columns: 1fr; }}
      main {{ padding-top: 18px; }}
    }}
  </style>
</head>
<body>
  <header>
    <nav>
      <div class="brand">Creator Content Repurposing Kit</div>
      <div class="links">
        <a href="/">生成内容包</a>
        <a href="/kits">历史记录</a>
        <a href="/about">项目说明</a>
      </div>
    </nav>
  </header>
  <main>{body}</main>
</body>
</html>"""


def home(error=""):
    status = "模板模式 / Template mode" if os.environ.get("TEMPLATE_ONLY") == "1" else ("AI 模式 / AI mode" if os.environ.get("OPENAI_API_KEY") else "模板模式 / Template mode")
    body = f"""
<section class="grid">
  <div>
    <h1>把一段长内容变成一周可发布素材</h1>
    <p>免费、本地、开源的内容复用工具。输入视频、播客、直播或课程文字稿，生成短视频脚本、X 帖子、LinkedIn 帖子、小红书文案、Newsletter、标题库和内容日历。</p>
    <p>Free local-first tool for turning transcripts into reusable content kits. Bring your own API key. Your drafts stay on your computer.</p>
    <div class="metrics">
      <div class="metric"><strong>7</strong><span>输出模块 / Output modules</span></div>
      <div class="metric"><strong>BYOK</strong><span>用户自带 API Key</span></div>
      <div class="metric"><strong>Local</strong><span>本地 SQLite 保存</span></div>
    </div>
    <div class="notice">当前状态：{status}。设置 <code>OPENAI_API_KEY</code> 启用 AI；设置 <code>TEMPLATE_ONLY=1</code> 强制模板模式。</div>
  </div>
  <div class="panel">
    <h2>生成内容包 / Generate Kit</h2>
    {f'<div class="notice warn">{esc(error)}</div>' if error else ''}
    <form method="post" action="/generate">
      <label>来源标题 / Source title
        <input name="source_title" required placeholder="How I plan my content week">
      </label>
      <label>创作者定位 / Creator profile
        <input name="creator_profile" placeholder="B2B founder, YouTuber, coach, educator">
      </label>
      <label>目标平台 / Platforms
        <input name="platforms" value="X, LinkedIn, Xiaohongshu, Newsletter, Shorts">
      </label>
      <label>语气 / Tone
        <input name="tone" value="clear, practical, and conversational">
      </label>
      <label>目标语言 / Target language
        <input name="target_language" value="Chinese and English">
      </label>
      <label>文字稿 / Transcript
        <textarea class="large" name="transcript" required placeholder="Paste your transcript here..."></textarea>
      </label>
      <button type="submit">生成 / Generate</button>
      <div class="small">默认最多读取 {MAX_TRANSCRIPT_CHARS} 字符，避免 API 成本失控。</div>
    </form>
  </div>
</section>
"""
    return layout("Creator Content Repurposing Kit", body)


def about_page():
    body = """
<h1>项目说明 / Project Notes</h1>
<section class="grid">
  <div>
    <h2>中文</h2>
    <p>Creator Content Repurposing Kit 是一个完全免费开源的本地工具，帮助创作者把长内容文字稿拆成多平台内容资产。</p>
    <p>项目短期目标是获取用户信任：代码公开、本地运行、用户自带 API Key、内容保存在本机、不写付费套餐。</p>
    <p>适合 YouTuber、播客主、课程创作者、独立开发者、SaaS 创始人、内容运营人员使用。</p>
    <p>交流与反馈：如果你对这个项目有建议、问题或想交流使用场景，可以联系：<a href="mailto:chenshuai9101@163.com">chenshuai9101@163.com</a></p>
    <h2>English</h2>
    <p>Creator Content Repurposing Kit is a free and open-source local tool that helps creators turn long-form transcripts into multi-platform content assets.</p>
    <p>The short-term goal is trust: public code, local execution, bring-your-own API key, local data storage, and no paid plans in the project description.</p>
    <p>It is useful for YouTubers, podcasters, course creators, indie developers, SaaS founders, and content operators.</p>
    <p>Feedback and discussion: If you have suggestions, questions, or would like to discuss use cases, feel free to contact: <a href="mailto:chenshuai9101@163.com">chenshuai9101@163.com</a></p>
  </div>
  <aside class="panel">
    <h2>边界 / Boundaries</h2>
    <p>工具不会编造事实、收益、资质或案例。AI 输出发布前需要人工核对。</p>
    <p>The tool should not invent facts, revenue, credentials, or case studies. Review AI output before publishing.</p>
  </aside>
</section>
"""
    return layout("About", body)


def kits_page():
    rows = list_kits()
    table = "\n".join(
        f"""
        <tr>
          <td><a href="/kit?id={row['id']}">#{row['id']}</a></td>
          <td>{esc(row['source_title'])}</td>
          <td>{esc(row['target_language'])}</td>
          <td>{esc(row['tone'])}</td>
          <td>{esc(row['created_at'])}</td>
        </tr>
        """
        for row in rows
    )
    body = f"""
<h1>历史记录 / Saved Kits</h1>
<p>最近 100 个内容包保存在本地 SQLite 数据库中。</p>
<div class="actions">
  <a class="button" href="/export.csv">导出索引 CSV / Export Index</a>
  <a class="button secondary" href="/">生成新内容包 / New Kit</a>
</div>
<table>
  <thead><tr><th>ID</th><th>Title</th><th>Language</th><th>Tone</th><th>Created</th></tr></thead>
  <tbody>{table or '<tr><td colspan="5">暂无内容包 / No kits yet</td></tr>'}</tbody>
</table>
"""
    return layout("Saved Kits", body)


def render_list(items):
    return "\n".join(f"<li>{esc(item)}</li>" for item in items)


def kit_page(kit_id):
    row = get_kit(kit_id)
    if not row:
        return layout("Not found", "<h1>Not found</h1><p>Kit does not exist.</p>")
    result = row["result"]
    scripts = []
    for item in result.get("short_video_scripts", []):
        if isinstance(item, dict):
            scripts.append(
                f"<div class='result'><h3>{esc(item.get('title', 'Untitled'))}</h3>"
                f"<p><strong>Hook:</strong> {esc(item.get('hook', ''))}</p>"
                f"<div class='copybox'>{esc(item.get('script', ''))}</div>"
                f"<p><strong>CTA:</strong> {esc(item.get('cta', ''))}</p></div>"
            )
        else:
            scripts.append(f"<div class='copybox'>{esc(item)}</div>")
    calendar = []
    for item in result.get("content_calendar", []):
        if isinstance(item, dict):
            calendar.append(f"<li>{esc(item.get('day', ''))} | {esc(item.get('platform', ''))}: {esc(item.get('post', ''))}</li>")
        else:
            calendar.append(f"<li>{esc(item)}</li>")
    body = f"""
<h1>{esc(row['source_title'])}</h1>
<p>{esc(row['target_language'])} · {esc(row['tone'])} · {esc(row['created_at'])}</p>
<div class="actions">
  <a class="button secondary" href="/kits">返回历史 / Back</a>
  <a class="button" href="/kit.md?id={row['id']}">导出 Markdown / Export Markdown</a>
</div>
<section class="result">
  <h2>Summary</h2>
  <div class="copybox">{esc(result.get('summary', ''))}</div>
  <h2>Content Angles</h2>
  <ul>{render_list(result.get('content_angles', []))}</ul>
  <h2>Short Video Scripts</h2>
  {''.join(scripts)}
  <h2>X Posts</h2>
  <ul>{render_list(result.get('x_posts', []))}</ul>
  <h2>LinkedIn Posts</h2>
  <ul>{render_list(result.get('linkedin_posts', []))}</ul>
  <h2>Xiaohongshu Posts</h2>
  <ul>{render_list(result.get('xiaohongshu_posts', []))}</ul>
  <h2>Newsletter</h2>
  <div class="copybox">{esc(result.get('newsletter', ''))}</div>
  <h2>Title Bank</h2>
  <ul>{render_list(result.get('title_bank', []))}</ul>
  <h2>Content Calendar</h2>
  <ul>{''.join(calendar)}</ul>
  <h2>Notes</h2>
  <div class="copybox">{esc(result.get('notes', ''))}</div>
</section>
"""
    return layout(row["source_title"], body)


class Handler(BaseHTTPRequestHandler):
    def send_html(self, body, status=200):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.send_html(home())
            return
        if parsed.path == "/about":
            self.send_html(about_page())
            return
        if parsed.path == "/kits":
            self.send_html(kits_page())
            return
        if parsed.path == "/kit":
            kit_id = int(parse_qs(parsed.query).get("id", ["0"])[0])
            self.send_html(kit_page(kit_id))
            return
        if parsed.path == "/kit.md":
            kit_id = int(parse_qs(parsed.query).get("id", ["0"])[0])
            row = get_kit(kit_id)
            if not row:
                self.send_html(layout("Not found", "<h1>Not found</h1>"), 404)
                return
            data = kit_to_markdown(row).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", f"attachment; filename=content-kit-{kit_id}.md")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path == "/export.csv":
            data = export_csv_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", "attachment; filename=content-kits-index.csv")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_html(layout("404", "<h1>404</h1><p>Page not found.</p>"), 404)

    def do_POST(self):
        if self.path != "/generate":
            self.send_html(layout("404", "<h1>404</h1><p>Page not found.</p>"), 404)
            return
        form = {key: values[0].strip() for key, values in parse_qs(read_body(self)).items()}
        if not form.get("source_title") or not form.get("transcript"):
            self.send_html(home("来源标题和文字稿为必填项 / Source title and transcript are required."), 400)
            return
        try:
            result = generate_kit(form)
            kit_id = save_kit(form, result)
        except Exception as exc:
            self.send_html(home(str(exc)), 500)
            return
        self.send_response(303)
        self.send_header("Location", f"/kit?id={kit_id}")
        self.end_headers()

    def log_message(self, fmt, *args):
        print(f"{time.strftime('%H:%M:%S')} {self.address_string()} {fmt % args}")


def main():
    init_db()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8899"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Creator Content Repurposing Kit running at http://{host}:{port}")
    print("Set OPENAI_API_KEY to enable AI mode; set TEMPLATE_ONLY=1 to force template mode.")
    server.serve_forever()


if __name__ == "__main__":
    main()

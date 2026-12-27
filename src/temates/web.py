"""本地 Web 界面（零依赖）：粘贴/导入逐字稿，一键生成纪要。"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .export import to_markdown
from .parsers import parse_transcript_text
from .summarize import make_minutes

_PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TeMates · Teams 会议纪要</title>
<style>
body{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;margin:0;background:#f5f6fa;color:#1f2430}
main{max-width:880px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:26px;margin:0 0 4px}.sub{color:#6b7280;margin-bottom:20px}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:14px;padding:18px;margin-bottom:16px}
input[type=text]{width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid #d1d5db;border-radius:9px;font-size:15px}
textarea{width:100%;box-sizing:border-box;height:240px;padding:12px;border:1px solid #d1d5db;border-radius:9px;font-size:14px;line-height:1.6}
button{background:#4b53bc;color:#fff;border:0;border-radius:9px;padding:11px 22px;font-size:15px;cursor:pointer}
button.ghost{background:#eef0ff;color:#4b53bc}
pre{white-space:pre-wrap;line-height:1.7;font-size:14px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:12px}
label{font-size:14px;color:#4b5563}
</style></head><body><main>
<h1>TeMates</h1><div class="sub">Teams 会议纪要 · 粘贴逐字稿或导入 Teams 导出的 .vtt / .txt，生成摘要、决议与待办</div>
<div class="card">
<input id="title" type="text" placeholder="会议标题，如：周一项目例会">
<div class="row"><input id="file" type="file" accept=".vtt,.srt,.txt,.json"></div>
<textarea id="text" placeholder="[00:00] 张三: 我们先同步一下进度……"></textarea>
<div class="row">
<button id="go">生成纪要</button>
<label><input id="llm" type="checkbox" checked> 使用大模型（未配置 Key 时自动本地摘要）</label>
</div></div>
<div class="card" id="resultCard" hidden>
<div class="row" style="margin:0 0 8px"><strong>会议纪要</strong>
<button class="ghost" id="dl">下载 Markdown</button></div>
<pre id="result"></pre></div>
<script>
const $=id=>document.getElementById(id);
$("file").onchange=async e=>{const f=e.target.files[0];if(f)$("text").value=await f.text();};
let md="";
$("go").onclick=async()=>{
  $("go").disabled=true;$("go").textContent="生成中…";
  try{
    const r=await fetch("/api/minutes",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({title:$("title").value||"Teams 会议",transcript:$("text").value,use_llm:$("llm").checked})});
    const d=await r.json();
    if(!r.ok)throw new Error(d.error||"生成失败");
    md=d.markdown;$("result").textContent=md;$("resultCard").hidden=false;
  }catch(err){alert(err.message);}
  $("go").disabled=false;$("go").textContent="生成纪要";
};
$("dl").onclick=()=>{
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([md],{type:"text/markdown"}));
  a.download=($("title").value||"Teams会议")+"-纪要.md";a.click();
};
</script></main></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # noqa: ANN002
        pass

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._send(200, _PAGE.encode(), "text/html; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:
        if self.path != "/api/minutes":
            self._send(404, b"not found", "text/plain")
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode())
            segments = parse_transcript_text(str(payload.get("transcript", "")))
            if not segments:
                raise ValueError("逐字稿为空，请先粘贴或导入内容")
            minutes = make_minutes(
                segments,
                str(payload.get("title") or "Teams 会议"),
                use_llm=bool(payload.get("use_llm", True)),
            )
            body = json.dumps({"markdown": to_markdown(minutes)}, ensure_ascii=False).encode()
            self._send(200, body, "application/json; charset=utf-8")
        except Exception as exc:
            body = json.dumps({"error": str(exc)}, ensure_ascii=False).encode()
            self._send(400, body, "application/json; charset=utf-8")


def run(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), _Handler)
    print(f"[TeMates] 打开 http://{host}:{port} 使用（Ctrl+C 退出）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[TeMates] 已退出。")

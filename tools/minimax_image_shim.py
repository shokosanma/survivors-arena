#!/usr/bin/env python3
"""MiniMax 图像 API -> OpenAI Images API 兼容层 (shim).

为什么需要它
------------
VibeGame 的 `Openai` 图像 provider 和 OpenGame 的 `openai-compat` provider
都只说 OpenAI Images REST 方言::

    POST {base_url}/images/generations   {"model","prompt","n","size","quality"}
    POST {base_url}/images/edits         (multipart) {"model","prompt","image"}
    -> {"data":[{"url"|"b64_json"}]}

而 MiniMax 的原生图像 API 方言完全不同::

    POST {base}/v1/image_generation
    {"model","prompt","aspect_ratio"|"width"/"height","n","response_format",
     "subject_reference":[{"type":"character","image_file":"data:image/png;base64,..."}]}
    -> {"data":{"image_urls":[...]}, "base_resp":{"status_code":0,"status_msg":"success"}}

MiniMax 没有提供 OpenAI 兼容的 /images/generations 端点（cn/global/三个域名
都实测 404），所以这个 shim 站在中间做协议翻译。

用法
----
    python3 tools/minimax_image_shim.py            # 启动，默认 127.0.0.1:8791
    python3 tools/minimax_image_shim.py --selftest # 自检：真出一张图

环境变量
--------
    MINIMAX_API_KEY      MiniMax API key（缺省时用请求头 Authorization 透传）
    MINIMAX_BASE_URL    默认 https://api.minimaxi.com
    MINIMAX_IMAGE_MODEL 默认 image-01
    SHIM_HOST           默认 127.0.0.1
    SHIM_PORT           默认 8791
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
from email.parser import BytesParser
from email.policy import default as default_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_BASE_URL = "https://api.minimaxi.com"
DEFAULT_MODEL = "image-01"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8791
REQUEST_TIMEOUT = 300

# MiniMax image-01 的 width/height 约束
MIN_EDGE = 512
MAX_EDGE = 2048
EDGE_STEP = 8

# MiniMax 支持的 aspect_ratio
ASPECT_RATIOS = {
    "1:1", "16:9", "4:3", "3:4", "9:16", "3:2", "2:3", "21:9", "4:5", "5:4",
}


def _log(message: str) -> None:
    print(f"[image-shim] {message}", flush=True)


def _config() -> dict:
    return {
        "api_key": os.environ.get("MINIMAX_API_KEY", "").strip(),
        "base_url": os.environ.get("MINIMAX_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
        "model": os.environ.get("MINIMAX_IMAGE_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        "host": os.environ.get("SHIM_HOST", DEFAULT_HOST),
        "port": int(os.environ.get("SHIM_PORT", DEFAULT_PORT)),
    }


def _snap_edge(value: int) -> int:
    """吸附到 [512, 2048] 区间内且为 8 的倍数。"""
    value = max(MIN_EDGE, min(MAX_EDGE, value))
    value = value - (value % EDGE_STEP)
    return max(MIN_EDGE, value)


def map_size(size: str, default_ratio: str = "1:1") -> dict:
    """OpenAI 的 "1024x1024" -> MiniMax 的 width/height（或 aspect_ratio）。

    注意：MiniMax 侧 aspect_ratio 优先级高于 width/height，所以两者只能发其一。
    """
    if not size:
        return {"aspect_ratio": default_ratio}
    raw = size.replace("*", "x").strip().lower()
    if "x" not in raw:
        if raw in ASPECT_RATIOS:
            return {"aspect_ratio": raw}
        return {"aspect_ratio": default_ratio}
    left, _, right = raw.partition("x")
    try:
        width, height = int(left), int(right)
    except ValueError:
        return {"aspect_ratio": default_ratio}
    if width <= 0 or height <= 0:
        return {"aspect_ratio": default_ratio}
    if width <= MAX_EDGE and height <= MAX_EDGE:
        return {"width": _snap_edge(width), "height": _snap_edge(height)}
    # 超界：等比缩到 2048 以内
    scale = MAX_EDGE / max(width, height)
    return {
        "width": _snap_edge(round(width * scale)),
        "height": _snap_edge(round(height * scale)),
    }


def map_model(model: str, default_model: str) -> str:
    """OpenAI 侧的 gpt-image-* 只是通行证，真正的模型名由 shim 决定。"""
    model = (model or "").strip()
    if model.startswith("image-"):
        return model
    return default_model


def to_data_url(raw: bytes, content_type: str) -> str:
    """MiniMax 的 subject_reference.image_file 只认 data URL。"""
    if not content_type.startswith("image/"):
        content_type = mimetypes.guess_type("x.png")[0] or "image/png"
    return f"data:{content_type};base64,{base64.b64encode(raw).decode()}"


def _opener() -> urllib.request.OpenerDirector:
    """默认绕开 HTTP_PROXY/HTTPS_PROXY。

    本机的代理（127.0.0.1:7890）会打断到 api.minimaxi.com 的 TLS 握手，
    表现为 SSL UNEXPECTED_EOF_WHILE_READING。直连是通的，所以默认不走代理。
    需要走代理时设 SHIM_TRUST_ENV_PROXY=1。
    """
    if os.environ.get("SHIM_TRUST_ENV_PROXY", "").strip() in ("1", "true", "yes"):
        return urllib.request.build_opener()
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call_minimax(cfg: dict, api_key: str, payload: dict) -> tuple[int, dict]:
    url = f"{cfg['base_url']}/v1/image_generation"
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with _opener().open(request, timeout=REQUEST_TIMEOUT) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"error": {"message": raw[:400]}}
    except Exception as exc:  # noqa: BLE001 - 转成 OpenAI 风格错误返回给调用方
        return 502, {"error": {"message": f"minimax request failed: {exc}"}}


def fetch_as_png(url: str) -> str | None:
    """下载 MiniMax 返回的图，转成真正的 PNG 并 base64 编码。

    MiniMax 出的是 JPEG，但 VibeGame / OpenGame 都按 .png 落盘，
    这里统一成 PNG，避免出现 "PNG 后缀 + JPEG 内容" 的脏文件。
    失败时返回 None，调用方退回直接给 URL。
    """
    if os.environ.get("SHIM_RETURN", "png").lower() == "url":
        return None
    try:
        with _opener().open(urllib.request.Request(url), timeout=120) as response:
            raw = response.read()
        from PIL import Image
        import io

        with Image.open(io.BytesIO(raw)) as image:
            buffer = io.BytesIO()
            image.convert("RGBA").save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception as exc:  # noqa: BLE001 - 转码失败不应该让整个请求挂掉
        _log(f"png conversion failed, falling back to url: {exc}")
        return None


def to_openai_response(status: int, upstream: dict) -> tuple[int, dict]:
    """MiniMax 原生响应 -> OpenAI Images 响应。"""
    base_resp = upstream.get("base_resp") or {}
    status_code = base_resp.get("status_code", 0)
    if status != 200:
        message = (
            (upstream.get("error") or {}).get("message")
            or base_resp.get("status_msg")
            or upstream.get("message")
            or f"upstream status {status}"
        )
        return status, {
            "error": {
                "message": message,
                "type": "minimax_error",
                "code": status_code or status,
            }
        }
    if status_code != 0:
        return 400, {
            "error": {
                "message": base_resp.get("status_msg") or "minimax returned an error",
                "type": "minimax_error",
                "code": status_code,
            }
        }
    urls = ((upstream.get("data") or {}).get("image_urls")) or []
    if not urls:
        return 502, {
            "error": {
                "message": "minimax returned no image url",
                "type": "minimax_error",
                "code": 0,
            }
        }
    items = []
    for url in urls:
        encoded = fetch_as_png(url)
        items.append({"b64_json": encoded} if encoded else {"url": url})
    return 200, {
        "created": int(time.time()),
        "id": upstream.get("id", ""),
        "data": items,
    }


def build_payload(cfg: dict, model: str, prompt: str, size: str, n: int,
                  references: list[str] | None = None) -> dict:
    payload: dict = {
        "model": map_model(model, cfg["model"]),
        "prompt": prompt,
        "n": max(1, min(int(n or 1), 8)),
        "response_format": "url",
    }
    payload.update(map_size(size))
    if references:
        payload["subject_reference"] = [
            {"type": "character", "image_file": ref} for ref in references
        ]
    return payload


def parse_multipart(content_type: str, body: bytes) -> tuple[dict[str, str], list[tuple[bytes, str]]]:
    """解析 multipart/form-data，返回 (普通字段, [(文件字节, content_type)])。"""
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode()
    message = BytesParser(policy=default_policy).parsebytes(header + body)
    fields: dict[str, str] = {}
    files: list[tuple[bytes, str]] = []
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if part.get_filename():
            files.append((payload, part.get_content_type()))
        elif name:
            fields[name] = payload.decode("utf-8", "replace")
    return fields, files


class ShimHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # --- helpers -------------------------------------------------------

    def _send(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _api_key(self) -> str:
        """优先用 shim 自己的 key，其次透传调用方的 Authorization 头。"""
        cfg = _config()
        if cfg["api_key"]:
            return cfg["api_key"]
        header = self.headers.get("Authorization", "")
        if header.lower().startswith("bearer "):
            return header[7:].strip()
        return ""

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length > 0 else b""

    def log_message(self, fmt: str, *args) -> None:  # 降噪
        _log(fmt % args)

    # --- routes --------------------------------------------------------

    def do_GET(self) -> None:
        if self.path.rstrip("/") in ("/health", "/v1/health", ""):
            cfg = _config()
            self._send(200, {
                "ok": True,
                "provider": "minimax",
                "base_url": cfg["base_url"],
                "model": cfg["model"],
                "endpoints": ["/v1/images/generations", "/v1/images/edits"],
            })
            return
        self._send(404, {"error": {"message": f"unknown path {self.path}"}})

    def do_POST(self) -> None:
        path = self.path.split("?")[0].rstrip("/")
        if path.endswith("/images/generations"):
            self._handle_generations()
            return
        if path.endswith("/images/edits"):
            self._handle_edits()
            return
        self._send(404, {"error": {"message": f"unknown path {self.path}"}})

    def _handle_generations(self) -> None:
        cfg = _config()
        api_key = self._api_key()
        if not api_key:
            self._send(401, {"error": {"message": "missing api key (MINIMAX_API_KEY or Authorization header)"}})
            return
        try:
            request = json.loads(self._read_body().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            self._send(400, {"error": {"message": f"invalid json body: {exc}"}})
            return

        prompt = request.get("prompt") or ""
        if not prompt.strip():
            self._send(400, {"error": {"message": "prompt is required"}})
            return

        payload = build_payload(
            cfg,
            request.get("model", ""),
            prompt,
            request.get("size", ""),
            request.get("n", 1),
        )
        _log(f"t2i model={payload['model']} size={request.get('size','')} -> "
             f"{ {k: v for k, v in payload.items() if k in ('width','height','aspect_ratio')} }")
        status, upstream = call_minimax(cfg, api_key, payload)
        out_status, out_body = to_openai_response(status, upstream)
        self._send(out_status, out_body)

    def _handle_edits(self) -> None:
        cfg = _config()
        api_key = self._api_key()
        if not api_key:
            self._send(401, {"error": {"message": "missing api key (MINIMAX_API_KEY or Authorization header)"}})
            return
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            self._send(400, {"error": {"message": "expected multipart/form-data"}})
            return
        fields, files = parse_multipart(content_type, self._read_body())
        prompt = fields.get("prompt", "")
        if not prompt.strip():
            self._send(400, {"error": {"message": "prompt is required"}})
            return
        references = [to_data_url(raw, ctype) for raw, ctype in files]
        if not references:
            self._send(400, {"error": {"message": "no reference image in request"}})
            return

        payload = build_payload(
            cfg,
            fields.get("model", ""),
            prompt,
            fields.get("size", ""),
            1,
            references=references,
        )
        _log(f"i2i model={payload['model']} refs={len(references)}")
        status, upstream = call_minimax(cfg, api_key, payload)
        out_status, out_body = to_openai_response(status, upstream)
        self._send(out_status, out_body)


def selftest(cfg: dict) -> int:
    """跑一张图，确认整条链路通了。"""
    api_key = cfg["api_key"]
    if not api_key:
        _log("selftest 需要 MINIMAX_API_KEY")
        return 2
    payload = build_payload(cfg, "gpt-image-2", "a simple red cube on white background", "1024x1024", 1)
    status, upstream = call_minimax(cfg, api_key, payload)
    out_status, out_body = to_openai_response(status, upstream)
    if out_status != 200:
        _log(f"selftest failed: {out_status} {json.dumps(out_body, ensure_ascii=False)}")
        return 1
    url = out_body["data"][0]["url"]
    _log(f"selftest ok: {url[:110]}...")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="MiniMax -> OpenAI Images compatibility shim")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--selftest", action="store_true", help="generate one image and exit")
    args = parser.parse_args()

    cfg = _config()
    if args.host:
        cfg["host"] = args.host
    if args.port:
        cfg["port"] = args.port

    if args.selftest:
        return selftest(cfg)

    server = ThreadingHTTPServer((cfg["host"], cfg["port"]), ShimHandler)
    _log(f"listening on http://{cfg['host']}:{cfg['port']}/v1 -> {cfg['base_url']} model={cfg['model']}")
    _log("key source: " + ("MINIMAX_API_KEY" if cfg["api_key"] else "Authorization header"))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _log("shutting down")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

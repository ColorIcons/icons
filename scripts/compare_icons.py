#!/usr/bin/env python3
"""Move non-conflicting images, then review conflicts by directory."""

import argparse
import hashlib
import json
import mimetypes
import os
import secrets
import shutil
import tempfile
import threading
import webbrowser
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit

from PIL import Image, UnidentifiedImageError

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}
EXCLUDED_NAMES = {"outline.png", "game_app.png"}


def image_path(root: Path, relative: str) -> Path:
    rel = PurePosixPath(relative)
    if rel.is_absolute() or ".." in rel.parts or rel.suffix.lower() not in IMAGE_TYPES:
        raise ValueError("Invalid image path")
    path = root
    for part in rel.parts:
        if part.startswith(".") or part == "__MACOSX" or "\x00" in part:
            raise ValueError("Invalid image path")
        path /= part
        if path.is_symlink():
            raise ValueError("Symbolic links are not supported")
    return path


def files_under(root: Path) -> dict[str, Path]:
    result = {}
    for path in root.rglob("*"):
        if path.name.lower() in EXCLUDED_NAMES or path.suffix.lower() not in IMAGE_TYPES or not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        try:
            result[relative] = image_path(root, relative)
        except ValueError:
            pass
    return result


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def exists(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def same_pixels(left: Path, right: Path) -> bool:
    if left.suffix.lower() == ".svg" or right.suffix.lower() == ".svg":
        return False
    try:
        with Image.open(left) as a, Image.open(right) as b:
            a.load()
            b.load()
            return a.size == b.size and a.convert("RGBA").tobytes() == b.convert("RGBA").tobytes()
    except (OSError, UnidentifiedImageError):
        return False


def format_siblings(path: Path):
    suffixes = IMAGE_TYPES - {".svg"} if path.suffix.lower() == ".svg" else {".svg"}
    if path.parent.is_dir():
        for sibling in path.parent.iterdir():
            if sibling.stem == path.stem and sibling.suffix.lower() in suffixes:
                yield sibling


def copy_verified(src: Path, dst: Path, *, replace: bool) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            with src.open("rb") as stream:
                shutil.copyfileobj(stream, output)
            output.flush()
            os.fsync(output.fileno())
            if sha256(src) != sha256(temporary):
                raise OSError("Copy verification failed or source changed")
            shutil.copymode(dst if replace else src, temporary)
            if replace:
                os.replace(temporary, dst)
            else:
                os.link(temporary, dst)
        finally:
            temporary.unlink(missing_ok=True)


def check_roots(source: Path, target: Path) -> None:
    a, b = source.resolve(), target.resolve()
    if a == b or a in b.parents or b in a.parents:
        raise ValueError("Directories must be distinct and must not contain one another")


def move_non_conflicting(source: Path, target: Path) -> dict[str, list[str]]:
    check_roots(source, target)
    result = {"moved": [], "identical": [], "conflicts": []}
    touched = set()
    for relative, src in sorted(files_under(source).items()):
        try:
            dst = image_path(target, relative)
            if any(exists(p) for path in (src, dst) for p in format_siblings(path)):
                result["conflicts"].append(relative)
                continue
            if not exists(dst):
                copy_verified(src, dst, replace=False)
                src.unlink()
                result["moved"].append(relative)
            elif dst.is_file() and sha256(src) == sha256(dst):
                src.unlink()
                result["identical"].append(relative)
            else:
                result["conflicts"].append(relative)
            touched.add(src.parent)
        except (ValueError, OSError):
            result["conflicts"].append(relative)
    for directory in sorted(touched, key=lambda p: len(p.parts), reverse=True):
        while directory != source:
            try:
                directory.rmdir()
            except OSError:
                break
            directory = directory.parent
    return result


def index_data(left: Path, right: Path, directory: PurePosixPath | None = None) -> list[dict]:
    def scan(root):
        if directory is None:
            return files_under(root)
        folder = root
        for part in directory.parts:
            folder /= part
            if folder.is_symlink() or not folder.is_dir():
                return {}
        return {p.relative_to(root).as_posix(): p for p in folder.iterdir()
                if p.name.lower() not in EXCLUDED_NAMES and not p.name.startswith(".") and p.suffix.lower() in IMAGE_TYPES
                and p.is_file() and not p.is_symlink()}

    a, b = scan(left), scan(right)
    groups = defaultdict(list)
    for relative in sorted(a.keys() | b.keys()):
        pa, pb = a.get(relative), b.get(relative)
        if pa and pb:
            if sha256(pa) == sha256(pb):
                continue
        elif pa:
            pb = next((b.get(p.relative_to(right).as_posix()) for p in format_siblings(right / relative)
                       if p.relative_to(right).as_posix() in b), None)
            if not pb:
                continue
        else:
            continue
        protected = pa.suffix.lower() == ".svg" or pb.suffix.lower() == ".svg" or any(
            exists(p) for path in (pa, pb) for p in format_siblings(path)
        )
        pixel_identical = not protected and same_pixels(pa, pb)
        if pixel_identical:
            continue
        groups[PurePosixPath(relative).parent.as_posix()].append({
            "path": relative,
            "left": "/image/left/" + quote(pa.relative_to(left).as_posix()),
            "right": "/image/right/" + quote(pb.relative_to(right).as_posix()),
            "protected": protected,
            "pixel_identical": pixel_identical,
        })
    return [{"directory": name, "files": files} for name, files in sorted(groups.items())]


def copy_single_conflict(left: Path, right: Path, relative: str, side: str) -> bool:
    check_roots(left, right)
    if side not in ("left", "right"):
        raise ValueError("Side must be left or right")
    source, target = image_path(left, relative), image_path(right, relative)
    if source.name.lower() in EXCLUDED_NAMES or source.suffix.lower() == ".svg" or any(
        exists(path) for file_path in (source, target) for path in format_siblings(file_path)
    ):
        return False
    if not source.is_file() or not target.is_file() or sha256(source) == sha256(target) or same_pixels(source, target):
        return False
    if side == "left":
        copy_verified(source, target, replace=True)
        if sha256(source) != sha256(target):
            raise OSError("Destination verification failed; source retained")
    source.unlink()
    parent = source.parent
    while parent != left:
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent
    return True


def copy_directory_conflicts(left: Path, right: Path, directory: str, side: str) -> dict:
    check_roots(left, right)
    if side not in ("left", "right"):
        raise ValueError("Side must be left or right")
    path = PurePosixPath(directory)
    if path.is_absolute() or any(p.startswith(".") or p == "__MACOSX" or "\x00" in p for p in path.parts):
        raise ValueError("Invalid directory")
    paths, errors = [], {}
    for group in index_data(left, right, path):
        for row in group["files"]:
            if row["protected"] or row["pixel_identical"]:
                continue
            relative = row["path"]
            try:
                if copy_single_conflict(left, right, relative, side):
                    paths.append(relative)
            except (ValueError, OSError) as exc:
                errors[relative] = str(exc)
    return {"paths": paths, "errors": errors}


def make_handler(left: Path, right: Path, read_only: bool):
    token = secrets.token_urlsafe(32)
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def send_data(self, status, content_type, body, *, image=False):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            if image:
                self.send_header("Content-Security-Policy", "sandbox; default-src 'none'")
            self.end_headers()
            self.wfile.write(body)

        def json(self, status, data):
            self.send_data(status, "application/json; charset=utf-8", json.dumps(data).encode())

        def local_host(self):
            if self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}":
                return True
            self.send_error(403)
            return False

        def do_GET(self):
            if not self.local_host():
                return
            path = urlsplit(self.path).path
            if path == "/":
                config = json.dumps({"token": token, "readOnly": read_only})
                self.send_data(200, "text/html; charset=utf-8", PAGE.replace("__CONFIG__", config).encode())
            elif path == "/api/index":
                with lock:
                    self.json(200, index_data(left, right))
            elif path.startswith("/image/"):
                try:
                    _, _, side, relative = path.split("/", 3)
                    candidate = image_path({"left": left, "right": right}[side], unquote(relative))
                    if not candidate.is_file():
                        raise FileNotFoundError(candidate)
                    body = candidate.read_bytes()
                except (ValueError, KeyError, OSError):
                    self.send_error(404)
                    return
                self.send_data(200, mimetypes.guess_type(candidate.name)[0] or "application/octet-stream", body, image=True)
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.local_host():
                return
            if self.path != "/api/choose":
                self.send_error(404)
                return
            if read_only or self.headers.get("X-Compare-Token") != token:
                self.json(403, {"error": "Write not permitted"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    raise ValueError("Invalid request size")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or data.get("side") not in ("left", "right"):
                    raise ValueError("Expected side and directory or path")
                with lock:
                    if isinstance(data.get("path"), str):
                        path = data["path"]
                        copied = copy_single_conflict(left, right, path, data["side"])
                        result = {"paths": [path] if copied else [], "errors": {}}
                    elif isinstance(data.get("directory"), str):
                        result = copy_directory_conflicts(left, right, data["directory"], data["side"])
                    else:
                        raise ValueError("Expected side and directory or path")
                self.json(200, result)
            except (ValueError, OSError) as exc:
                self.json(400, {"error": str(exc)})

    return Handler


PAGE = '''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>图标冲突对比</title>
<style>
:root{font:15px system-ui,sans-serif;color:#202a40;background:#f1f4fa}
body{max-width:1080px;margin:0 auto;padding:24px 16px 64px}
header{position:sticky;top:0;z-index:1;padding:14px 0;background:#f1f4fa}
h1{margin:0;font-size:1.7rem}p{color:#53617a;margin:6px 0 12px}
.toolbar,.actions{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
input,button{font:inherit;border:1px solid #b6c3d9;border-radius:8px;padding:7px 12px;background:white;color:inherit}
button{cursor:pointer;color:#2449ad}button:hover:enabled{background:#e7eeff}button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:2px solid #315acf;outline-offset:2px}
section{background:white;border:1px solid #dce4f0;border-radius:14px;margin:10px 0;padding:14px;box-shadow:0 3px 12px #23365a0b}
details>summary{position:sticky;top:104px;z-index:2;margin:-14px -14px 0;padding:12px 14px;background:#fff;border-radius:14px;cursor:pointer;font-weight:650;overflow-wrap:anywhere;box-shadow:0 4px 8px #23365a0b}summary span{margin-inline-start:8px;font-size:.85rem;font-weight:400;color:#53617a}
section>.actions{margin-top:10px}.columns,.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.columns{margin-top:16px;color:#53617a}.icon{margin-top:10px;border:1px solid #dce4f0;border-radius:10px;padding:10px}
.preview-batch{content-visibility:auto;contain-intrinsic-block-size:auto var(--preview-height)}
.preview-batch:empty{min-block-size:var(--preview-height)}
figure img:not([src]){visibility:hidden}
.confirmation{margin-top:8px;padding:10px;background:#fff8e6;border:1px solid #e8c96c;border-radius:9px}
.confirmation button:first-child{background:#2449ad;color:white;border-color:#2449ad}
.icon[data-state="done"]{border-color:#a6d6bb}.icon[data-state="failed"]{border-color:#dfaaa6}
figure{margin:0;overflow-wrap:anywhere}figure img{display:block;width:100%;height:132px;object-fit:contain;background:repeating-conic-gradient(#e6ebf3 0% 25%,#f7f9fc 0% 50%) 50% / 16px 16px;border-radius:8px}
figcaption{font-size:.85rem;margin:6px 0}.feedback{min-height:1.5em;margin:4px 0 0;color:#53617a;overflow-wrap:anywhere}
.icon[data-state="done"] .feedback{color:#236342}.icon[data-state="failed"] .feedback{color:#a4231c}
.icon[data-state="same"]{border-color:#c7d1df;background:#f8faff}
.icon[data-state="same"] .feedback{color:#53617a}
</style>
<header>
  <h1>图标冲突对比</h1>
  <p>目录默认展开；按张或按目录采用。左侧冲突来源在成功采用后删除，空子目录随之清理。</p>
  <div class="toolbar"><label>目录筛选 <input id="filter" type="search" placeholder="输入包名或目录"></label><span id="status" role="status">正在读取冲突…</span></div>
</header>
<main id="list"></main>
<p id="empty" hidden>没有匹配的冲突目录。</p>
<script>
const config = __CONFIG__;
const filter = document.querySelector('#filter'), list = document.querySelector('#list'), status = document.querySelector('#status');
function add(parent, tag, text) {
  const el = document.createElement(tag); el.textContent = text ?? ''; parent.append(el); return el;
}
const views = [];
const sides = [['left', '采用左图 →'], ['right', '← 采用右图']];
const ready = file => !file.protected && !['confirming', 'pending', 'done'].includes(file.state);
const previewBatches = new WeakMap();
const previewObserver = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
  for (const {target, isIntersecting} of entries) {
    if (!isIntersecting) continue;
    previewObserver.unobserve(target);
    previewBatches.get(target)();
    previewBatches.delete(target);
  }
}, {rootMargin: '650px 0px'}) : null;
function observeBatch(batch, render) {
  previewBatches.set(batch, render);
  if (previewObserver) previewObserver.observe(batch);
  else { render(); previewBatches.delete(batch); }
}
function buttons(parent, labels, onChoose) {
  const actions = add(parent, 'div'); actions.className = 'actions';
  return labels.map(([side, label]) => {
    const button = add(actions, 'button', label);
    button.onclick = () => onChoose(side);
    return button;
  });
}
function update(group) {
  const pending = group.files.filter(file => file.state === 'pending').length;
  const done = group.files.filter(file => file.state === 'done').length;
  const protectedCount = group.files.filter(file => file.protected).length;
  group.badge.textContent = `${group.files.length - done - protectedCount} 待解决 · ${done} 已采用 · ${protectedCount} SVG 保护`;
  for (const button of group.buttons) button.disabled = !!pending || !!group.confirmation || !group.files.some(ready);
  for (const file of group.rendered) updateCard(group, file);
}
function updateCard(group, file) {
  file.card.dataset.state = file.state ?? '';
  if (file.feedback.textContent !== file.message) file.feedback.textContent = file.message;
  for (const button of file.buttons) button.disabled = !ready(file) || !!group.confirmation;
}
function mountCards(group, batch, files) {
  for (const file of files) {
    file.card = add(batch, 'div'); file.card.className = 'icon';
    const pair = add(file.card, 'div'); pair.className = 'pair';
    file.images = {};
    for (const [side] of sides) {
      const figure = add(pair, 'figure'), image = add(figure, 'img');
      const name = decodeURIComponent(file[side].split('/').at(-1));
      image.loading = 'lazy'; image.decoding = 'async'; image.alt = name;
      if (side !== 'left' || file.state !== 'done') image.src = file[side];
      file.images[side] = image;
      add(figure, 'figcaption', name);
    }
    file.buttons = !config.readOnly && ready(file)
      ? buttons(file.card, sides, side => requestChoice(group, side, file)) : [];
    file.feedback = add(file.card, 'p'); file.feedback.className = 'feedback';
    file.feedback.setAttribute('role', 'status');
    group.rendered.push(file);
    updateCard(group, file);
  }
}
function mount(group) {
  const section = add(list, 'section'), details = add(section, 'details');
  details.open = true;
  group.section = section;
  group.rendered = [];
  group.badge = add(add(details, 'summary', group.directory), 'span');
  group.buttons = [];
  if (!config.readOnly && group.files.some(ready)) {
    group.buttons = buttons(section, [['left', '整组采用左侧 →'], ['right', '← 整组采用右侧']],
      side => requestChoice(group, side));
  }
  group.feedback = add(section, 'p'); group.feedback.className = 'feedback';
  group.feedback.setAttribute('role', 'status');
  details.addEventListener('toggle', () => {
    if (!details.open || details.children.length > 1) return;
    const heading = add(details, 'div'); heading.className = 'columns';
    add(heading, 'strong', '左侧 · 来源'); add(heading, 'strong', '右侧 · 目标');
    for (let i = 0; i < group.files.length; i += 12) {
      const files = group.files.slice(i, i + 12);
      const batch = add(details, 'div'); batch.className = 'preview-batch';
      const estimatedHeight = files.reduce((height, file) => height +
        (config.readOnly || file.protected ? 210 : 246), 0);
      batch.style.setProperty('--preview-height', `${estimatedHeight}px`);
      observeBatch(batch, () => mountCards(group, batch, files));
    }
    update(group);
  });
  for (const file of group.files) file.message = file.protected ? '同名 SVG 保护，不替换' : '';
  update(group);
}
function applyFilter() {
  const query = filter.value.trim().toLowerCase();
  let count = 0;
  for (const group of views) {
    group.section.hidden = !group.directory.toLowerCase().includes(query);
    if (!group.section.hidden) count++;
  }
  document.querySelector('#empty').hidden = count !== 0;
  status.textContent = `${count} / ${views.length} 个目录`;
}
async function load() {
  const response = await fetch('/api/index');
  if (!response.ok) throw Error('读取冲突失败');
  for (const group of await response.json()) { views.push(group); mount(group); }
  applyFilter();
}
function requestChoice(group, side, single) {
  if (group.confirmation || group.files.some(file => file.state === 'pending')) return;
  const files = single ? [single].filter(ready) : group.files.filter(ready);
  if (!files.length) return;
  group.confirmation = {side, single, files};
  if (single) {
    single.state = 'confirming';
    single.message = `确认采用${side === 'left' ? '左图' : '右图'}？左侧来源图将被删除。`;
    update(group);
  } else {
    group.feedback.textContent = `确认采用 ${files.length} 张图的${side === 'left' ? '左侧' : '右侧'}版本？左侧来源图将被删除，SVG 保护项不会更改。`;
  }
  const actions = add(single ? single.card : group.section, 'div');
  actions.className = 'actions confirmation';
  actions.dataset.confirmation = 'true';
  const yes = add(actions, 'button', '确认采用并删除来源');
  yes.onclick = () => adopt(group);
  const no = add(actions, 'button', '取消');
  no.onclick = () => cancelChoice(group);
  no.setAttribute('aria-label', '取消采用操作');
  yes.setAttribute('aria-label', '确认采用并删除左侧来源图');
  group.confirmNode = actions;
  update(group);
}
function cancelChoice(group) {
  if (!group.confirmation) return;
  if (group.confirmation.single) {
    group.confirmation.single.state = undefined;
    group.confirmation.single.message = '';
  } else group.feedback.textContent = '';
  group.confirmation = undefined;
  group.confirmNode.remove();
  update(group);
}
async function adopt(group) {
  const {side, single, files} = group.confirmation;
  const direction = side === 'left' ? '左侧' : '右侧';
  group.confirmNode.querySelectorAll('button').forEach(button => button.disabled = true);
  for (const file of files) { file.state = 'pending'; file.message = '正在采用…'; }
  group.confirmation = undefined;
  group.confirmNode.remove();
  if (!single) group.feedback.textContent = `正在采用 ${files.length} 张图…`;
  update(group);
  try {
    const payload = single ? {path: single.path, side} : {directory: group.directory, side};
    const response = await fetch('/api/choose', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Compare-Token': config.token}, body: JSON.stringify(payload)});
    const data = await response.json();
    if (!response.ok) throw Error(data.error);
    const applied = new Set(data.paths);
    for (const file of files) {
      if (applied.has(file.path)) {
        file.state = 'done'; file.message = `已采用${direction}，来源文件已删除`;
        if (side === 'left') file.right += `?updated=${Date.now()}`;
        if (file.images) {
          file.images.left.removeAttribute('src');
          if (side === 'left') file.images.right.src = file.right;
        }
      } else {
        file.state = 'failed';
        file.message = Object.hasOwn(data.errors, file.path) ? `未完成：${data.errors[file.path]}` : '未修改：文件已相同、缺失或受保护，来源保留';
      }
    }
    if (!single) group.feedback.textContent = `已采用 ${applied.size} 张，${files.length - applied.size} 张未修改或失败`;
  } catch (error) {
    for (const file of files) { file.state = 'failed'; file.message = `未确认结果：${error.message}`; }
    if (!single) group.feedback.textContent = `未确认结果：${error.message}`;
  }
  update(group);
}
filter.addEventListener('input', applyFilter);
load().catch(error => status.textContent = error.message);
</script>'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path, help="source image directory")
    parser.add_argument("right", type=Path, help="target image directory")
    parser.add_argument("--no-move", action="store_true", help="read-only comparison")
    parser.add_argument("--port", type=int, default=0, help="0 selects an available local port")
    args = parser.parse_args()
    left, right = args.left.expanduser().resolve(), args.right.expanduser().resolve()
    if not left.is_dir() or not right.is_dir():
        parser.error("both directory arguments must already exist")
    try:
        check_roots(left, right)
        with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(left, right, args.no_move)) as server:
            if not args.no_move:
                result = move_non_conflicting(left, right)
                print(f"Moved {len(result['moved'])}; removed {len(result['identical'])} identical copies; left {len(result['conflicts'])} conflicts.")
            url = f"http://127.0.0.1:{server.server_port}/"
            print(f"Left: {left}\nRight: {right}\nOpen {url} (Ctrl+C to stop)", flush=True)
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()

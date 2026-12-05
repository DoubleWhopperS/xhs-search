#!/usr/bin/env python3
"""Read public Xiaohongshu notes and prepare selected visual evidence."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from html import unescape
import json
from math import isfinite
from pathlib import Path
import re
from shutil import which
import sqlite3
from subprocess import DEVNULL, CalledProcessError, TimeoutExpired, run
from tempfile import TemporaryDirectory, mkdtemp
from urllib.parse import parse_qs, urlsplit


DEFAULT_DOWNLOADER = Path.home() / ".local/share/xhs-downloader/2.8/XHS-Downloader"
NOTE_PATH = re.compile(
    r"/(?:explore/|discovery/item/|user/profile/[0-9a-f]{24}/)([0-9a-f]{24})", re.IGNORECASE
)
LOCALIZED_ITEM = re.compile(r"/[a-z]{2}(?:-[a-z]{2})?(?=/discovery/item/)", re.IGNORECASE)
SHORT_PATH = re.compile(r"/(?:(?:a|o|m)/)?[a-zA-Z0-9_-]{2,64}")
LINK = re.compile(r"https?://[^\s<>()\[\]\"']+", re.IGNORECASE)
IMAGE_SUFFIXES = {".jpeg", ".jpg", ".png", ".webp", ".heic", ".avif"}
NOTE_TYPES = {"图文": "image", "图集": "image", "视频": "video"}


@dataclass(frozen=True)
class Share:
    url: str
    source_url: str
    note_id: str | None
    alternate_url: str | None = None


def find_shares(text: str) -> list[Share]:
    candidates = {}
    for link in LINK.findall(unescape(text).replace(r"\&", "&")):
        try:
            parsed = urlsplit(link.rstrip("。，；！？、】》：,.;!?").rstrip(chr(96)))
        except ValueError:
            continue
        host = parsed.netloc.lower().removeprefix("www.")
        path = parsed.path.rstrip("/")
        query = f"?{parsed.query}" if parsed.query else ""
        signed = bool(parse_qs(parsed.query).get("xsec_token"))
        alternate_url = None
        priority = int(signed)

        if host in {"rednote.com", "xiaohongshu.com"}:
            native_path = LOCALIZED_ITEM.sub("", path, count=1) if host == "rednote.com" else path
            note = NOTE_PATH.fullmatch(native_path)
            if not note:
                continue
            note_id = note[1].lower()
            source_url = f"https://www.{host}{path}"
            if host == "rednote.com":
                # Public RedNote index entries use the same ID as the domestic note.
                url = f"https://www.xiaohongshu.com/explore/{note_id}"
                if signed:
                    alternate_url = f"https://www.rednote.com{native_path}{query}"
            else:
                url = source_url + query
                priority = 2 if signed else 0
            key = note_id
        elif host in {"xhslink.com", "xhslink.cn"} and SHORT_PATH.fullmatch(path):
            source_url = f"https://{host}{path}"
            url = source_url + query
            note_id = None
            key = source_url
        else:
            continue

        if key not in candidates or priority > candidates[key][0]:
            candidates[key] = (priority, Share(url, source_url, note_id, alternate_url))
    return [share for _, share in candidates.values()]


def read_note(
    binary: Path, share: Share, stage: Path, kind: str = "", indexes: tuple[int, ...] = ()
) -> dict:
    base = {"note_id": share.note_id, "source_url": share.source_url}
    settings = stage / "settings.json"
    settings.write_text(
        json.dumps({
            "cookie": "",
            "image_download": kind == "images",
            "video_download": kind == "video",
            "video_cover_download": False,
            "live_download": False,
        }),
        encoding="utf-8",
    )
    args = [
        "--settings", str(settings), "--cookie", "",
        "--work_path", str(stage), "--folder_name", "media", "--name_format", "作品ID",
        "--download_record", "false", "--record_data", "true", "--image_format", "auto",
        "--language", "zh_CN", "--max_retry", "1", "--timeout", "12",
    ]
    if indexes:
        args.extend(["--index", " ".join(map(str, indexes))])

    database = stage / "media" / "ExploreData.db"
    urls = [share.url]
    if share.alternate_url:
        urls.append(share.alternate_url)
    for url in urls:
        try:
            if kind:
                (binary.parent / "Volume" / "Temp").mkdir(parents=True, exist_ok=True)
            process = run(
                [str(binary), "--url", url, *args], cwd=binary.parent, stdin=DEVNULL,
                capture_output=True, timeout=100 if kind else 40,
            )
        except TimeoutExpired:
            return {**base, "status": "timeout"}
        except OSError:
            return {**base, "status": "downloader_error"}

        if not database.is_file():
            return {**base, "status": "downloader_error" if process.returncode else "downloader_output_error"}
        try:
            with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
                row = connection.execute(
                    "SELECT 作品ID, 作品类型, 作品标题, 作品描述, 作品标签, 发布时间, 下载地址 "
                    "FROM explore_data LIMIT 1"
                ).fetchone()
        except sqlite3.Error:
            return {**base, "status": "downloader_output_error"}
        if row:
            break
        if process.returncode:
            return {**base, "status": "downloader_error"}
    else:
        return {**base, "status": "unavailable"}

    note_id, label, title, body, tags, published_at, media_urls = row
    if not re.fullmatch(r"[0-9a-f]{24}", note_id or "") or (
        share.note_id and note_id != share.note_id
    ):
        return {**base, "status": "different_note"}
    return {
        **base,
        "status": "ok",
        "note_id": note_id,
        "note_url": f"https://www.xiaohongshu.com/explore/{note_id}",
        "type": NOTE_TYPES.get(label, "unknown"),
        "title": title or "",
        "body": body or "",
        "tags": tags or "",
        "published_at": published_at or "",
        "media_count": len((media_urls or "").split()),
    }


def read_batch(binary: Path, shares: list[Share]) -> list[dict]:
    def read(share: Share) -> dict:
        with TemporaryDirectory(prefix="xhs-read-") as stage:
            return read_note(binary, share, Path(stage))

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(read, shares))


def make_jpeg(ffmpeg: str, source: Path, output: Path, seconds: float | None = None) -> bool:
    args = [ffmpeg, "-nostdin", "-loglevel", "error"]
    if seconds is not None:
        args.extend(["-ss", f"{seconds:.3f}"])
    args.extend([
        "-i", str(source), "-frames:v", "1", "-vf", "scale=960:960:force_original_aspect_ratio=decrease",
        "-q:v", "3", str(output),
    ])
    try:
        run(args, stdin=DEVNULL, capture_output=True, check=True, timeout=25)
    except (OSError, TimeoutExpired, CalledProcessError):
        output.unlink(missing_ok=True)
        return False
    if output.is_file() and output.stat().st_size > 0:
        return True
    output.unlink(missing_ok=True)
    return False


def video_frames(ffmpeg: str, ffprobe: str, source: Path, directory: Path, count: int) -> dict:
    args = [
        ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type",
        "-of", "json", str(source),
    ]
    try:
        result = run(args, stdin=DEVNULL, capture_output=True, check=True, timeout=20)
        info = json.loads(result.stdout)
        duration = float(info["format"]["duration"])
    except (OSError, ValueError, TypeError, KeyError, TimeoutExpired, CalledProcessError):
        return {"status": "video_probe_failed", "items": []}
    if not isfinite(duration) or duration <= 0:
        return {"status": "video_probe_failed", "items": []}

    items = []
    for index in range(count):
        seconds = (index + 0.5) * duration / count
        output = directory / f"frame-{index + 1:02d}.jpg"
        if make_jpeg(ffmpeg, source, output, seconds):
            items.append({"seconds": round(seconds, 3), "path": str(output)})
    return {
        "status": coverage(len(items), count),
        "items": items,
        "duration_seconds": round(duration, 3),
        "audio_present": any(stream.get("codec_type") == "audio" for stream in info.get("streams", [])),
    }


def image_previews(ffmpeg: str, media: Path, note_id: str, directory: Path, indexes: tuple[int, ...]) -> dict:
    images = {}
    pattern = re.compile(rf"{re.escape(note_id)}(?:_(\d+))?")
    for path in media.iterdir():
        match = pattern.fullmatch(path.stem)
        if match and path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            images[int(match[1] or 1)] = path

    items, missing = [], []
    for index in indexes:
        output = directory / f"image-{index:02d}.jpg"
        if index in images and make_jpeg(ffmpeg, images[index], output):
            items.append({"index": index, "path": str(output)})
        else:
            missing.append(index)
    return {"status": coverage(len(items), len(indexes)), "items": items, "missing_indexes": missing}


def coverage(received: int, expected: int) -> str:
    if received == expected:
        return "ok"
    return "partial" if received else "media_unavailable"


def preview(
    binary: Path, share: Share, kind: str, indexes: tuple[int, ...], count: int, parent: Path
) -> dict:
    ffmpeg, ffprobe = which("ffmpeg"), which("ffprobe")
    if not ffmpeg or (kind == "video" and not ffprobe):
        raise SystemExit("预览需要本机 FFmpeg，视频还需要 ffprobe。")

    with TemporaryDirectory(prefix="xhs-preview-source-") as temporary:
        stage = Path(temporary)
        note = read_note(binary, share, stage, kind, indexes)
        if note["status"] != "ok":
            return {"note": note, "status": note["status"], "items": []}
        if note["type"] != ("image" if kind == "images" else "video"):
            return {"note": note, "status": "wrong_media_type", "items": []}

        media = stage / "media"
        note_id = note["note_id"]
        parent.mkdir(parents=True, exist_ok=True)
        directory = Path(mkdtemp(prefix=f"{note_id}-", dir=parent))
        if kind == "images":
            result = image_previews(ffmpeg, media, note_id, directory, indexes)
        else:
            source = media / f"{note_id}.mp4"
            result = (
                video_frames(ffmpeg, ffprobe, source, directory, count)
                if source.is_file() else {"status": "media_unavailable", "items": []}
            )

        if result["items"]:
            result["preview_directory"] = str(directory)
        else:
            directory.rmdir()
        return {"note": note, **result}


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("必须是正整数")
    return number


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloader", type=Path, default=DEFAULT_DOWNLOADER)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("downloader-path", help="输出已安装的 XHS-Downloader 路径")

    read = commands.add_parser("read", help="批量提取正文和媒体数量")
    read.add_argument("links", nargs="*")
    read.add_argument("--input", type=Path, help="含公开分享链接的 UTF-8 文本")
    read.add_argument("--limit", type=positive_int, default=12)
    read.add_argument("--retry", type=int, default=1, help="对 timeout 条目串行重试的轮数，0 关闭")

    previews = commands.add_parser("preview", help="为选中的图片或视频生成临时预览")
    previews.add_argument("link")
    previews.add_argument("--kind", required=True, choices=("images", "video"))
    previews.add_argument("--index", type=positive_int, action="append")
    previews.add_argument("--frames", type=positive_int, default=6)
    previews.add_argument("--output-dir", type=Path, required=True)

    args = parser.parse_args()
    binary = args.downloader.expanduser().resolve()
    if not which(str(binary)):
        parser.error("未找到可执行的 XHS-Downloader，请检查 --downloader 路径")

    if args.command == "downloader-path":
        print(binary)
        return

    if args.command == "read":
        if args.retry < 0:
            parser.error("--retry 不能为负数")
        text = "\n".join(args.links)
        if args.input:
            text += "\n" + args.input.read_text(encoding="utf-8")
        shares = find_shares(text)
        if not shares:
            parser.error("没有找到小红书公开笔记链接")
        shares = shares[:args.limit]
        notes = read_batch(binary, shares)
        # read_batch 保序：notes[i] 对应 shares[i]。timeout 多为暂时性网络失败，串行重试可救回。
        attempts = recovered = 0
        pending = [i for i, note in enumerate(notes) if note["status"] == "timeout"]
        for _ in range(args.retry):
            if not pending:
                break
            next_pending = []
            for i in pending:
                attempts += 1
                with TemporaryDirectory(prefix="xhs-read-") as stage:
                    note = read_note(binary, shares[i], Path(stage))
                note["retried"] = True
                if note["status"] == "ok":
                    recovered += 1
                elif note["status"] == "timeout":
                    next_pending.append(i)
                notes[i] = note
            pending = next_pending
        result = {
            "candidates": len(shares),
            "processed": len(notes),
            "unique_readable_notes": len({note["note_id"] for note in notes if note["status"] == "ok"}),
            "retry_attempts": attempts,
            "recovered_by_retry": recovered,
            "notes": notes,
        }
    else:
        shares = find_shares(args.link)
        if len(shares) != 1:
            parser.error("预览需要一条公开笔记链接")
        if args.index and args.kind == "video":
            parser.error("--index 只适用于图片预览")
        indexes = tuple(dict.fromkeys(args.index or [1])) if args.kind == "images" else ()
        result = preview(binary, shares[0], args.kind, indexes, args.frames, args.output_dir.resolve())
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()

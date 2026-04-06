#!/usr/bin/env python
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen


BASE_TOKEN = "Kw95blilXaBsnPsV2K3c0h19ndb"
TABLE_ID = "tbl6U3VrQ8z5eOMA"
SITE_TITLE = "我的观影记录"
SITE_SUBTITLE = "从飞书多维表格同步的私人片单档案"
ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "library.json"
POSTER_DIR = ROOT / "assets" / "posters"
LARK_CLI = shutil.which("lark-cli") or shutil.which("lark-cli.cmd") or shutil.which("lark-cli.CMD")


def run_cli(args):
    if not LARK_CLI:
        raise RuntimeError("未找到 lark-cli，请确认它已经安装并在 PATH 中。")
    result = subprocess.run(
        [LARK_CLI, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError(result.stdout.strip() or result.stderr.strip())
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(result.stdout.strip() or result.stderr.strip()) from exc


def safe_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def safe_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        cleaned = []
        for item in value:
            text = safe_text(item)
            if text:
                cleaned.append(text)
        return cleaned
    text = safe_text(value)
    return [text] if text else []


def split_cast(value):
    text = safe_text(value)
    if not text or text == "暂无信息":
        return []
    parts = re.split(r"[、,，/]\s*", text)
    return [part.strip() for part in parts if part.strip()]


def parse_rating(value):
    text = safe_text(value)
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    return float(match.group(1)) if match else None


def extract_year(value):
    text = safe_text(value)
    match = re.search(r"(19|20)\d{2}", text)
    return int(match.group(0)) if match else None


def first_review_paragraph(value):
    text = safe_text(value)
    if not text:
        return ""
    parts = [part.strip(" -\n\r\t") for part in re.split(r"\n{2,}|\n", text) if part.strip()]
    if not parts:
        return ""
    return parts[0][:240].strip()


def slug_fragment(title, index):
    raw = re.sub(r"\s+", "-", safe_text(title))
    raw = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\-]+", "", raw)
    raw = raw.strip("-")
    return raw or f"item-{index + 1}"


def can_download_posters():
    if not LARK_CLI:
        return False
    result = subprocess.run(
        [LARK_CLI, "drive", "+download", "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.returncode == 0
def fetch_field_map():
    payload = run_cli(
        [
            "base",
            "+field-list",
            "--base-token",
            BASE_TOKEN,
            "--table-id",
            TABLE_ID,
            "--as",
            "user",
        ]
    )
    items = payload["data"]["items"]
    return {item["field_name"]: item["field_id"] for item in items}


def get_tmp_download_url(file_token, record_id, field_id):
    extra = {
        "bitablePerm": {
            "tableId": TABLE_ID,
            "attachments": {
                field_id: {
                    record_id: [file_token],
                }
            },
        }
    }
    params = {
        "file_tokens": [file_token],
        "extra": json.dumps(extra, ensure_ascii=False, separators=(",", ":")),
    }
    payload = run_cli(
        [
            "api",
            "GET",
            "/open-apis/drive/v1/medias/batch_get_tmp_download_url",
            "--params",
            json.dumps(params, ensure_ascii=False, separators=(",", ":")),
            "--as",
            "user",
        ]
    )
    if payload.get("code") != 0:
        raise RuntimeError(json.dumps(payload, ensure_ascii=False))

    urls = payload.get("data", {}).get("tmp_download_urls", [])
    if not urls or not urls[0].get("tmp_download_url"):
        raise RuntimeError(f"未获取到 {file_token} 的临时下载链接")
    return urls[0]["tmp_download_url"]


def download_poster(file_token, original_name, record_id, field_id):
    ext = Path(original_name or "poster.jpg").suffix.lower() or ".jpg"
    destination = POSTER_DIR / f"{file_token}{ext}"
    if destination.exists():
        return f"assets/posters/{destination.name}", "cached", None

    try:
        tmp_url = get_tmp_download_url(file_token, record_id, field_id)
        request = Request(tmp_url, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(request, timeout=30) as response:
            destination.write_bytes(response.read())
        if destination.exists() and destination.stat().st_size > 0:
            return f"assets/posters/{destination.name}", "downloaded", None
        return None, "failed", "海报文件下载为空"
    except Exception as exc:
        output = str(exc)
        if "drive:file:download" in output:
            return None, "needs_auth", "需要补充 drive:file:download 授权后才能下载海报。"
        if "docs:document.media:download" in output or "99991679" in output:
            return None, "needs_auth", "需要补充 docs:document.media:download 授权后才能下载飞书多维表格里的海报附件。"
        return None, "failed", output or "未知下载错误"


def fetch_records():
    offset = 0
    fields = []
    rows = []
    record_ids = []

    while True:
        payload = run_cli(
            [
                "base",
                "+record-list",
                "--base-token",
                BASE_TOKEN,
                "--table-id",
                TABLE_ID,
                "--limit",
                "100",
                "--offset",
                str(offset),
                "--as",
                "user",
            ]
        )
        data = payload["data"]
        if not fields:
            fields = data["fields"]
        batch = data["data"]
        batch_record_ids = data.get("record_id_list", [])
        rows.extend(batch)
        record_ids.extend(batch_record_ids)
        if not data.get("has_more") or not batch:
            break
        offset += len(batch)

    return fields, rows, record_ids


def build_library():
    fields, rows, record_ids = fetch_records()
    field_map = fetch_field_map()
    poster_field_id = field_map.get("海报")
    POSTER_DIR.mkdir(parents=True, exist_ok=True)

    records = []
    type_counter = Counter()
    category_counter = Counter()
    ratings = []
    poster_ready = 0
    poster_pending = 0
    poster_errors = []
    poster_download_enabled = can_download_posters()

    for index, row in enumerate(rows):
        mapped = {fields[position]: row[position] if position < len(row) else None for position in range(len(fields))}
        record_id = record_ids[index] if index < len(record_ids) else None
        title = safe_text(mapped.get("电影电视名")) or f"未命名-{index + 1}"
        item_type = safe_list(mapped.get("类型"))
        categories = safe_list(mapped.get("分类"))
        directors = safe_list(mapped.get("导演"))
        cast_list = split_cast(mapped.get("主演"))
        rating_text = safe_text(mapped.get("豆瓣评分")) or "暂无评分"
        rating_value = parse_rating(mapped.get("豆瓣评分"))
        review_excerpt = first_review_paragraph(mapped.get("豆瓣热评"))
        review_full = safe_text(mapped.get("豆瓣热评"))
        introduction = safe_text(mapped.get("介绍"))
        release_text = safe_text(mapped.get("上映时间"))
        year = extract_year(release_text)
        poster = None
        poster_token = None
        poster_state = "missing"

        attachments = mapped.get("海报") if isinstance(mapped.get("海报"), list) else []
        if attachments:
            first_attachment = attachments[0]
            if isinstance(first_attachment, dict):
                poster_token = first_attachment.get("file_token")
                poster_name = first_attachment.get("name")
                if poster_token and poster_download_enabled and record_id and poster_field_id:
                    poster, status, error_message = download_poster(poster_token, poster_name, record_id, poster_field_id)
                    if status in {"cached", "downloaded"}:
                        poster_ready += 1
                        poster_state = "ready"
                    elif status == "needs_auth":
                        poster_pending += 1
                        poster_state = "pending"
                    else:
                        poster_pending += 1
                        poster_state = "pending"
                        if error_message:
                            poster_errors.append(
                                {
                                    "title": title,
                                    "file_token": poster_token,
                                    "message": error_message,
                                }
                            )
                elif poster_token:
                    poster_pending += 1
                    poster_state = "pending"

        if rating_value is not None:
            ratings.append(rating_value)

        primary_type = item_type[0] if item_type else "未分类"
        type_counter.update([primary_type])
        category_counter.update(categories)

        records.append(
            {
                "id": f"{index + 1}-{slug_fragment(title, index)}",
                "title": title,
                "type": primary_type,
                "categories": categories,
                "directors": directors,
                "cast": cast_list,
                "castText": safe_text(mapped.get("主演")) or "暂无信息",
                "ratingText": rating_text,
                "ratingValue": rating_value,
                "releaseDate": release_text or "暂无信息",
                "year": year,
                "intro": introduction or "暂无介绍",
                "reviewExcerpt": review_excerpt,
                "reviewFull": review_full,
                "poster": poster,
                "posterToken": poster_token,
                "posterState": poster_state,
            }
        )

    average_rating = round(sum(ratings) / len(ratings), 1) if ratings else None
    top_type = type_counter.most_common(1)[0][0] if type_counter else "暂无数据"

    library = {
        "site": {
            "title": SITE_TITLE,
            "subtitle": SITE_SUBTITLE,
            "baseToken": BASE_TOKEN,
            "tableId": TABLE_ID,
            "theme": "cinema-night",
        },
        "summary": {
            "total": len(records),
            "averageRating": average_rating,
            "topType": top_type,
            "postersReady": poster_ready,
            "postersPending": poster_pending,
        },
        "filters": {
            "types": sorted(type_counter.keys()),
            "categories": sorted(category_counter.keys()),
        },
        "sync": {
            "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
            "posterErrors": poster_errors,
        },
        "items": records,
    }

    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(library, ensure_ascii=False, indent=2), encoding="utf-8")
    return library


def main():
    try:
        library = build_library()
    except Exception as exc:
        print(f"[export failed] {exc}", file=sys.stderr)
        sys.exit(1)

    print(
        json.dumps(
            {
                "ok": True,
                "items": library["summary"]["total"],
                "averageRating": library["summary"]["averageRating"],
                "postersReady": library["summary"]["postersReady"],
                "postersPending": library["summary"]["postersPending"],
                "dataPath": str(DATA_PATH),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

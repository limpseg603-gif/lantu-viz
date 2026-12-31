"""澜图 · 数据采集器

直连国家水质自动综合监管平台的 AJAX 接口（POST Publish.ashx, action=getRealDatas），
分页拉取全部断面实时记录。

平台返回的数值被包在 <span title='原始值：X'>四舍五入值</span> 里，
因此这里优先解析 title 中的原始全精度值，只有在缺失时才退回显示值。

用法：
    python -m backend.collector.crawl                # 抓一次并存快照
    python -m backend.collector.crawl --no-save      # 只抓不落盘（自检）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
import urllib3

# 平台使用自签证书链，学术采集场景下关闭校验
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from backend.config import (  # noqa: E402
    API_URL, COLUMNS, MAX_PAGES, PAGE_SIZE, PROCESSED_DIR, REFERER,
    REQUEST_RETRIES, REQUEST_TIMEOUT, SNAPSHOT_DIR, SNAPSHOT_INTERVAL_MINUTES,
    SOURCE_NAME,
)

_RAW_VALUE_RE = re.compile(r"title=['\"]原始值：([^'\"]+)['\"]")
_TAG_RE = re.compile(r"<[^>]+>")
_EMPTY_TOKENS = {"--", "-", "", "—", "N/A", "null", "None"}


def _strip_html(cell: str) -> str:
    """去掉标签，保留显示文本。"""
    return _TAG_RE.sub("", cell or "").strip()


def parse_cell(cell: str) -> float | None:
    """把一个单元格解析成 float，取不到就返回 None。

    优先级：title 里的原始值 > 去掉标签的显示值。
    平台对超量程/缺测的数据会返回 '--'，统一映射为 None。
    """
    if cell is None:
        return None
    cell = str(cell).strip()
    if cell in _EMPTY_TOKENS:
        return None
    m = _RAW_VALUE_RE.search(cell)
    token = m.group(1) if m else _strip_html(cell)
    token = token.strip().replace(",", "")
    if token in _EMPTY_TOKENS:
        return None
    try:
        return float(token)
    except ValueError:
        return None


_TIME_RE = re.compile(
    r"^(?:(\d{4})[-/])?(\d{1,2})[-/](\d{1,2})[ T](\d{1,2}):(\d{2})(?::(\d{2}))?\s*$"
)


def parse_monitor_time(text: str, ref: datetime | None = None) -> datetime | None:
    """平台只给 'MM-DD HH:MM'，没有年份，这里按参考时间补全。

    若补全后的时间比参考时间晚 30 天以上，判定为跨年（12 月抓到 01 月的数据）。
    用正则而非多次 strptime，避免格式不匹配时刷大量警告。
    """
    ref = ref or datetime.now()
    m = _TIME_RE.match((text or "").strip())
    if not m:
        return None
    year, month, day, hour, minute, second = m.groups()
    dt = datetime(
        int(year) if year else ref.year,
        int(month), int(day), int(hour), int(minute), int(second or 0),
    )
    if not year and dt - ref > timedelta(days=30):
        dt = dt.replace(year=ref.year - 1)
    return dt


class WaterQualityCrawler:
    """分页抓取平台实时数据。"""

    def __init__(self, timeout: int = REQUEST_TIMEOUT, retries: int = REQUEST_RETRIES):
        self.timeout = timeout
        self.retries = retries
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "X-Requested-With": "XMLHttpRequest",
            "Referer": REFERER,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        })

    def _post_page(self, page: int, size: int = PAGE_SIZE) -> dict:
        """取一页，失败按指数退避重试。"""
        payload = {
            "action": "getRealDatas",
            "AreaID": "", "RiverID": "", "MNName": "",
            "PageIndex": page, "PageSize": size,
        }
        last_err: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                resp = self.session.post(
                    API_URL, data=payload, timeout=self.timeout, verify=False,
                )
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:  # noqa: BLE001 - 网络层异常统一重试
                last_err = exc
                if attempt < self.retries:
                    time.sleep(1.5 * attempt)
        raise RuntimeError(f"第 {page} 页抓取失败（重试 {self.retries} 次）: {last_err}")

    def fetch_all(self) -> dict:
        """抓全部页面，返回原始快照字典。"""
        started = datetime.now()
        first = self._post_page(1)
        if not first.get("result"):
            raise RuntimeError(f"接口返回异常: {first}")

        thead = first.get("thead", [])
        declared = first.get("records", 0)
        total_pages = first.get("total", 0)

        raw_rows: list[list[str]] = list(first.get("tbody", []))
        page = 2
        while page <= min(total_pages, MAX_PAGES):
            try:
                chunk = self._post_page(page)
            except RuntimeError as exc:
                print(f"  ! {exc}", file=sys.stderr)
                break
            rows = chunk.get("tbody", [])
            if not rows:
                break
            raw_rows.extend(rows)
            page += 1

        # 以 (省份, 流域, 断面, 监测时间) 四元组去重，防止翻页期间数据滚动导致重复
        dedup: dict[tuple, list[str]] = {}
        for row in raw_rows:
            if len(row) < len(COLUMNS):
                row = list(row) + [""] * (len(COLUMNS) - len(row))
            dedup[tuple(row[:4])] = row

        finished = datetime.now()
        return {
            "source": SOURCE_NAME,
            "api": API_URL,
            "fetched_at": finished.isoformat(timespec="seconds"),
            "duration_seconds": round((finished - started).total_seconds(), 2),
            "declared_records": declared,
            "pages_scanned": page - 1,
            "raw_rows": len(raw_rows),
            "unique_records": len(dedup),
            "thead": thead,
            "columns": COLUMNS,
            "rows": list(dedup.values()),
        }

    def to_records(self, snapshot: dict) -> list[dict]:
        """把原始行转成规范记录（数值已解析、时间已补全）。"""
        ref = datetime.fromisoformat(snapshot["fetched_at"])
        records: list[dict] = []
        for row in snapshot["rows"]:
            province, basin, station, mtime = (row[0] or "").strip(), (row[1] or "").strip(), (row[2] or "").strip(), row[3]
            wq_raw = parse_cell(row[4])
            wq_class = int(wq_raw) if wq_raw is not None else -1
            if wq_class not in (1, 2, 3, 4, 5, 6):
                wq_class = -1

            rec = {
                "province": province,
                "basin": basin,
                "station": station,
                "monitor_time": parse_monitor_time(mtime, ref),
                "wq_class": wq_class,
                "source_raw_time": mtime,
                "fetched_at": ref,
            }
            for idx, col in enumerate(COLUMNS[5:], start=5):
                rec[col] = parse_cell(row[idx])
            records.append(rec)
        return records


def save_snapshot(snapshot: dict, records: list[dict]) -> tuple[Path, Path]:
    """落盘：原始 JSON + 规范 CSV。文件名用抓取时间戳。"""
    stamp = snapshot["fetched_at"].replace(":", "").replace("-", "")[:15]
    raw_path = SNAPSHOT_DIR / f"snapshot_{stamp}.json"
    raw_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8",
    )

    import pandas as pd
    df = pd.DataFrame(records)
    csv_path = PROCESSED_DIR / f"wq_{stamp}.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    return raw_path, csv_path


def build_dataframe(records: list[dict]):
    import pandas as pd
    df = pd.DataFrame(records)
    if not df.empty:
        df = df.drop(columns=["source_raw_time"], errors="ignore")
    return df


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="澜图 · 水质数据采集器")
    ap.add_argument("--no-save", action="store_true", help="只抓取，不写文件")
    ap.add_argument("--loop", action="store_true", help="常驻模式，按周期持续累积快照")
    ap.add_argument("--interval", type=int, default=SNAPSHOT_INTERVAL_MINUTES,
                    help=f"常驻模式间隔分钟数（默认 {SNAPSHOT_INTERVAL_MINUTES}）")
    args = ap.parse_args(argv)

    crawler = WaterQualityCrawler()
    interval_sec = max(60, args.interval * 60)
    round_no = 0

    while True:
        round_no += 1
        try:
            print(f"[{datetime.now():%H:%M:%S}] 第 {round_no} 轮，开始抓取 {SOURCE_NAME} ...")
            snapshot = crawler.fetch_all()
            records = crawler.to_records(snapshot)
            print(f"  声明 {snapshot['declared_records']} / 实取 {snapshot['unique_records']}"
                  f" / {snapshot['pages_scanned']} 页 / {snapshot['duration_seconds']}s")
            if not args.no_save:
                raw_path, csv_path = save_snapshot(snapshot, records)
                print(f"  已存 {raw_path.name} + {csv_path.name}")
        except Exception as exc:  # noqa: BLE001 - 常驻进程不因单轮失败退出
            print(f"  ! 本轮失败: {exc}", file=sys.stderr)

        if not args.loop:
            return 0
        print(f"  休眠 {args.interval} 分钟后继续...\n")
        time.sleep(interval_sec)


if __name__ == "__main__":
    raise SystemExit(main())

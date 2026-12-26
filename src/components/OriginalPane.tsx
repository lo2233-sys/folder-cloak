import { useEffect, useMemo, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  FileText,
  Folder,
  Minus,
  Plus,
  ScanSearch,
  ArrowDown,
  CircleAlert,
  LoaderCircle,
} from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import { readPage } from "../lib/sidecar";
import { isExcluded, sourceLabel } from "../lib/privacy";
import type {
  DetectedEntityItem,
  EntityLocation,
  PagePreview,
  ScanResult,
} from "../types/engine";

type Props = {
  item: DetectedEntityItem;
  scan: ScanResult;
  substitutions: { find: string; replace: string; case_sensitive?: boolean }[];
  suffix: string;
  outputDir: string;
  excludedPaths: Set<string>;
};

function markId(loc: EntityLocation) {
  return JSON.stringify([loc.source, loc.offset, loc.match]);
}

function PageCanvas({
  scan,
  location,
}: {
  scan: ScanResult;
  location: EntityLocation;
}) {
  const zh = useSettings().locale === "zh-CN";
  const [page, setPage] = useState(location.page ?? 1);
  const [zoom, setZoom] = useState(1);
  const [rendered, setRendered] = useState<PagePreview | null>(null);
  const [error, setError] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  const marker = useRef<HTMLSpanElement>(null);
  const path = location.path;
  const onTarget = page === location.page;
  const selected = markId(location);

  useEffect(() => {
    setPage(location.page ?? 1);
  }, [location]);
  const targets = useMemo(() => {
    return (scan.detected_entities ?? [])
      .flatMap((ent) => ent.locations)
      .filter((loc) => loc.path === path && loc.page === page)
      .map((loc) => ({
        id: markId(loc),
        source: loc.source,
        offset: loc.offset,
        match: loc.match,
      }));
  }, [scan, path, page]);

  useEffect(() => {
    let disposed = false;
    setError(false);
    // A fast switch of rows must not let the slower, previous page replace the new one.
    const delay = window.setTimeout(() => {
      readPage(scan.source_dir, path, page, targets)
        .then((result) => {
          if (!disposed) setRendered(result);
        })
        .catch(() => {
          if (!disposed) setError(true);
        });
    }, 80);
    return () => {
      disposed = true;
      window.clearTimeout(delay);
    };
  }, [scan, path, page, targets]);

  const view = rendered?.page === page ? rendered : null;
  const marks = onTarget ? (view?.marks[selected] ?? []) : [];
  useEffect(() => {
    if (!frame.current || !view) return;
    const box = marker.current;
    const el = frame.current;
    if (zoom > 1 && box) {
      const target = box.getBoundingClientRect();
      const bounds = el.getBoundingClientRect();
      el.scrollLeft +=
        target.left - bounds.left - (el.clientWidth - target.width) / 2;
      el.scrollTop +=
        target.top - bounds.top - (el.clientHeight - target.height) / 2;
    } else {
      el.scrollTo(0, 0);
    }
  }, [view, zoom, selected]);

  return (
    <>
      <div className="page-tools">
        <button
          className="icon-button"
          disabled={zoom <= 1}
          title={zh ? "缩小" : "Zoom out"}
          onClick={() => setZoom((v) => Math.max(1, v - 0.5))}
        >
          <Minus size={15} />
        </button>
        <button
          className="icon-button"
          disabled={zoom >= 3}
          title={zh ? "放大" : "Zoom in"}
          onClick={() => setZoom((v) => Math.min(3, v + 0.5))}
        >
          <Plus size={15} />
        </button>
        <span className="tool-separator" />
        <button
          className="icon-button"
          disabled={page <= 1}
          title={zh ? "上一页" : "Previous page"}
          onClick={() => setPage(page - 1)}
        >
          <ChevronLeft size={17} />
        </button>
        <span className="number-box">{page}</span>
        <span>/ {rendered?.pages ?? "…"}</span>
        <button
          className="icon-button"
          disabled={!rendered || page >= rendered.pages}
          title={zh ? "下一页" : "Next page"}
          onClick={() => setPage(page + 1)}
        >
          <ChevronRight size={17} />
        </button>
      </div>
      <div className="paper-frame" ref={frame}>
        {error ? (
          <div className="blank-paper">
            <CircleAlert size={24} />
            <p>
              {zh
                ? "原页无法读取，请检查文件后重新扫描。"
                : "Unable to load this page. Check the file and scan again."}
            </p>
            <p>
              {location.before}
              <mark>{location.match}</mark>
              {location.after}
            </p>
          </div>
        ) : !view ? (
          <div className="loading-page">
            <LoaderCircle className="animate-spin" size={20} />
            {zh ? "正在读取原页" : "Loading page"}
          </div>
        ) : (
          <div
            className="paper-surface"
            style={{
              aspectRatio: view.width + "/" + view.height,
              width:
                "min(" +
                100 * zoom +
                "cqw, " +
                (100 * zoom * view.width) / view.height +
                "cqh)",
            }}
          >
            <img
              alt={zh ? "PDF 原页" : "Original PDF page"}
              src={view.image}
              draggable={false}
            />
            {marks.map(([x, y, w, h], i) => (
              <span
                ref={i === 0 ? marker : undefined}
                key={i}
                className="page-mark"
                style={{
                  left: x * 100 + "%",
                  top: y * 100 + "%",
                  width: w * 100 + "%",
                  height: h * 100 + "%",
                }}
              />
            ))}
          </div>
        )}
      </div>
      {!onTarget && (
        <button
          className="jump-mark"
          onClick={() => setPage(location.page ?? 1)}
        >
          <ScanSearch size={15} />
          {zh ? "回到命中页" : "Back to match"}
        </button>
      )}
      {view && onTarget && !marks.length && (
        <span className="jump-mark">
          {zh
            ? "未能框选位置，请核对本页和附属内容"
            : "Check page and annotations manually"}
        </span>
      )}
    </>
  );
}

type Range = { index: number; size: number; title: string };

function matchRanges(locations: EntityLocation[], zh: boolean) {
  const groups: Range[] = [];
  let last = "";
  locations.forEach((loc, index) => {
    const section = JSON.stringify([loc.path, loc.page, loc.source, loc.sheet]);
    if (locations.length > 40 && section === last) {
      groups[groups.length - 1].size++;
    } else {
      groups.push({ index, size: 1, title: sourceLabel(loc, zh) });
    }
    last = section;
  });
  return groups;
}

function substitute(value: string, rules: Props["substitutions"]) {
  const found: { start: number; end: number; to: string }[] = [];
  for (const rule of rules) {
    if (!rule.find) continue;
    const pattern = new RegExp(
      rule.find.replace(/[.*+?^$\x7b\x7d()|[\]\\]/g, "\\$&"),
      rule.case_sensitive ? "g" : "gi",
    );
    for (const hit of value.matchAll(pattern))
      found.push({
        start: hit.index!,
        end: hit.index! + hit[0].length,
        to: rule.replace,
      });
  }
  found.sort((a, b) => a.start - b.start || b.end - a.end);
  let cursor = 0;
  let output = "";
  for (const segment of found) {
    if (segment.start < cursor) continue;
    output += value.slice(cursor, segment.start) + segment.to;
    cursor = segment.end;
  }
  return output + value.slice(cursor);
}

export function OriginalPane({
  item,
  scan,
  substitutions,
  excludedPaths,
  suffix,
  outputDir,
}: Props) {
  const zh = useSettings().locale === "zh-CN";
  const [place, setPlace] = useState({ item, index: 0 });
  const index = place.item === item ? place.index : 0;
  const setIndex = (index: number) => setPlace({ item, index });
  const groups = useMemo(() => matchRanges(item.locations, zh), [item, zh]);
  const group = groups.find(
    (g) => index >= g.index && index < g.index + g.size,
  );
  const current = item.locations[index] ?? item.locations[0];
  if (!current) return null;
  const loc = current;
  const isName = ["directory", "root", "name"].includes(loc.source);
  const filename =
    loc.path === "." ? scan.source_name : loc.path.split("/").pop()!;
  const pdf = !!loc.page && loc.path.toLowerCase().endsWith(".pdf");
  const skipped = isExcluded(loc.path, excludedPaths);
  const heading = sourceLabel(loc, zh);
  const original = isName
    ? filename
    : (loc.before ?? "") + loc.match + (loc.after ?? "");
  const masked = skipped ? original : substitute(original, substitutions);
  const next =
    loc.source === "root"
      ? outputDir.trim().split(/[\\/]/).pop() || masked + suffix
      : masked;
  const change = next !== original;
  const offset = Math.max(0, loc.offset);
  const label =
    loc.source === "name"
      ? zh
        ? "文件名"
        : "File name"
      : loc.source === "root"
        ? zh
          ? "根目录名"
          : "Root folder"
        : zh
          ? "文件夹名"
          : "Folder name";
  return (
    <aside className="original-pane">
      <div className="source-head">
        {isName && loc.source !== "name" ? (
          <Folder size={18} />
        ) : (
          <FileText size={18} />
        )}
        <b title={loc.path}>{filename}</b>
        {loc.source === "ocr" && (
          <span className="source-tag">{zh ? "图片识别" : "OCR"}</span>
        )}
        {skipped && (
          <span className="source-tag">{zh ? "已跳过" : "Skipped"}</span>
        )}
      </div>
      <div className="original-body">
        {pdf ? (
          <PageCanvas key={loc.path} scan={scan} location={loc} />
        ) : (
          <div className="snippet-frame">
            <div className="snippet">
              <div className="snippet-label">
                {isName
                  ? label
                  : loc.sheet
                    ? loc.sheet +
                      "  " +
                      (loc.cell || (zh ? "工作表名" : "Sheet name"))
                    : zh
                      ? "原文片段"
                      : "Source excerpt"}
              </div>
              <div className="snippet-text">
                {isName ? (
                  <>
                    {filename.slice(0, offset)}
                    <mark>{loc.match}</mark>
                    {filename.slice(offset + loc.match.length)}
                  </>
                ) : (
                  <>
                    {loc.before}
                    <mark>{loc.match}</mark>
                    {loc.after}
                  </>
                )}
              </div>
              <ArrowDown size={17} className="muted" />
              <div className="snippet-label">
                {change
                  ? zh
                    ? "替换预览"
                    : "After replacement"
                  : zh
                    ? "保留原文"
                    : "Keep original"}
              </div>
              <div className="snippet-text changed">
                {next || (zh ? "（清空）" : "(clear)")}
              </div>
            </div>
          </div>
        )}
      </div>
      <div className="place-nav">
        <button
          className="icon-button"
          title={zh ? "上一处" : "Previous match"}
          disabled={index <= 0}
          onClick={() => setIndex(index - 1)}
        >
          <ChevronLeft size={17} />
        </button>
        <span className="place-count">
          {item.locations.length > 40 ? (
            <input
              type="number"
              min={1}
              max={item.locations.length}
              aria-label={zh ? "跳到第几处" : "Match number"}
              key={index}
              defaultValue={index + 1}
              onKeyDown={(e) => {
                if (e.key === "Enter") e.currentTarget.blur();
              }}
              onBlur={(e) => {
                const n = Number(e.target.value);
                if (Number.isInteger(n) && n > 0 && n <= item.locations.length)
                  setIndex(n - 1);
                else e.target.value = String(index + 1);
              }}
            />
          ) : (
            index + 1
          )}
          {" / "}
          {item.locations.length} {zh ? "处" : ""}
        </span>
        <button
          className="icon-button"
          title={zh ? "下一处" : "Next match"}
          disabled={index >= item.locations.length - 1}
          onClick={() => setIndex(index + 1)}
        >
          <ChevronRight size={17} />
        </button>
        {item.locations.length > 1 ? (
          <select
            aria-label={zh ? "跳转到出现位置" : "Go to match"}
            value={group?.index ?? index}
            title={heading}
            onChange={(e) => setIndex(Number(e.target.value))}
          >
            {groups.map((g) => (
              <option key={g.index} value={g.index}>
                {g.index + 1}
                {g.size > 1 ? "–" + (g.index + g.size) : ""}.{" "}
                {g.index === group?.index ? heading : g.title} ·{" "}
                {item.locations[g.index].match}
              </option>
            ))}
          </select>
        ) : (
          <span className="place-title" title={heading}>
            {heading}
          </span>
        )}
      </div>
    </aside>
  );
}

import type { PrivacyEntityType } from "../types/engine";

export const HISTORY_STORAGE_KEY = "folder-cloak-history-v1";
const MAX_HISTORY_RECORDS = 40;

export interface HistoryMappingPair {
  find: string;
  replace: string;
  entity_type?: PrivacyEntityType;
}

export interface ReplacementHistoryRecord {
  id: string;
  label: string;
  timestamp: string;
  sourceName: string;
  pairs: HistoryMappingPair[];
}

export interface TermHistoryOption {
  replace: string;
  recordId: string;
  recordLabel: string;
  timestamp: string;
  pairCount: number;
}

export function extractFolderName(path: string): string {
  const cleaned = path.trim().replace(/[\\/]+$/, "");
  if (!cleaned) return "Untitled";
  const parts = cleaned.split(/[\\/]/).filter(Boolean);
  return parts[parts.length - 1] || cleaned;
}

export function loadHistory(): ReplacementHistoryRecord[] {
  try {
    const raw = localStorage.getItem(HISTORY_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is ReplacementHistoryRecord =>
        Boolean(item) &&
        typeof item.id === "string" &&
        typeof item.label === "string" &&
        Array.isArray(item.pairs),
    );
  } catch {
    return [];
  }
}

export function saveHistory(records: ReplacementHistoryRecord[]): void {
  try {
    localStorage.setItem(
      HISTORY_STORAGE_KEY,
      JSON.stringify(records.slice(0, MAX_HISTORY_RECORDS)),
    );
  } catch {
    // Ignore localStorage quota/privacy errors
  }
}

function pairsSignature(pairs: HistoryMappingPair[]): string {
  return pairs
    .map((p) => `${p.find.trim()}=>${p.replace}`)
    .sort()
    .join("||");
}

export function recordReplacementRun(
  existing: ReplacementHistoryRecord[],
  input: {
    sourceDir: string;
    pairs: HistoryMappingPair[];
  },
): ReplacementHistoryRecord[] {
  const deduped: HistoryMappingPair[] = [];
  const seen = new Set<string>();
  for (const p of input.pairs) {
    const f = p.find.trim();
    if (!f) continue;
    const key = f.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    deduped.push({
      find: f,
      replace: p.replace,
      entity_type: p.entity_type,
    });
  }
  if (deduped.length === 0) return existing;

  const sourceName = extractFolderName(input.sourceDir);
  const nowIso = new Date().toISOString();
  const sig = pairsSignature(deduped);

  // If the most recent record has the exact same mapping pairs, just bump its timestamp
  if (existing.length > 0 && pairsSignature(existing[0].pairs) === sig) {
    const updated: ReplacementHistoryRecord = {
      ...existing[0],
      timestamp: nowIso,
      sourceName,
    };
    return [updated, ...existing.slice(1)];
  }

  const record: ReplacementHistoryRecord = {
    id: `hist-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    label: sourceName,
    timestamp: nowIso,
    sourceName,
    pairs: deduped,
  };

  return [record, ...existing].slice(0, MAX_HISTORY_RECORDS);
}

/**
 * Builds a fast lookup index: lowercase(find) -> distinct historical replacements
 * ordered newest-first, each linked back to the batch record it came from.
 */
export function buildTermHistoryIndex(
  records: ReplacementHistoryRecord[],
): Map<string, TermHistoryOption[]> {
  const index = new Map<string, TermHistoryOption[]>();
  for (const rec of records) {
    for (const pair of rec.pairs) {
      const key = pair.find.trim().toLowerCase();
      if (!key) continue;
      let list = index.get(key);
      if (!list) {
        list = [];
        index.set(key, list);
      }
      if (!list.some((opt) => opt.replace === pair.replace)) {
        list.push({
          replace: pair.replace,
          recordId: rec.id,
          recordLabel: rec.label,
          timestamp: rec.timestamp,
          pairCount: rec.pairs.length,
        });
      }
    }
  }
  return index;
}

export function formatHistoryTime(iso: string, isZh: boolean): string {
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    const hh = String(d.getHours()).padStart(2, "0");
    const mi = String(d.getMinutes()).padStart(2, "0");
    return isZh ? `${mm}/${dd} ${hh}:${mi}` : `${mm}-${dd} ${hh}:${mi}`;
  } catch {
    return iso;
  }
}

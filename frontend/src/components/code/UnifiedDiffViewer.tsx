import { useMemo, useState } from "react";
import { Columns2, FileDiff, Rows3 } from "lucide-react";

interface UnifiedDiffViewerProps {
  diff: string;
  title?: string;
}

interface ParsedDiffLine {
  kind: "meta" | "hunk" | "add" | "del" | "ctx";
  text: string;
  oldNum: number | null;
  newNum: number | null;
}

function parseUnifiedDiff(diff: string): ParsedDiffLine[] {
  const lines = diff.split(/\r?\n/);
  const result: ParsedDiffLine[] = [];
  let oldLine = 0;
  let newLine = 0;

  for (const raw of lines) {
    if (raw.startsWith("---") || raw.startsWith("+++") || raw.startsWith("diff ")) {
      result.push({ kind: "meta", text: raw, oldNum: null, newNum: null });
      continue;
    }
    const hunkMatch = /^@@\s+-(\d+)(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@/.exec(raw);
    if (hunkMatch) {
      oldLine = Number(hunkMatch[1]);
      newLine = Number(hunkMatch[2]);
      result.push({ kind: "hunk", text: raw, oldNum: null, newNum: null });
      continue;
    }
    if (raw.startsWith("+")) {
      result.push({ kind: "add", text: raw, oldNum: null, newNum: newLine++ });
    } else if (raw.startsWith("-")) {
      result.push({ kind: "del", text: raw, oldNum: oldLine++, newNum: null });
    } else {
      result.push({ kind: "ctx", text: raw, oldNum: oldLine > 0 ? oldLine++ : null, newNum: newLine > 0 ? newLine++ : null });
    }
  }
  return result;
}

export function UnifiedDiffViewer({ diff, title }: UnifiedDiffViewerProps) {
  const [mode, setMode] = useState<"unified" | "split">("unified");
  const parsed = useMemo(() => parseUnifiedDiff(diff), [diff]);

  const splitRows = useMemo(() => {
    const left: Array<{ num: number | null; text: string; kind: "del" | "ctx" | "empty" }> = [];
    const right: Array<{ num: number | null; text: string; kind: "add" | "ctx" | "empty" }> = [];
    let i = 0;
    while (i < parsed.length) {
      const item = parsed[i];
      if (item.kind === "meta" || item.kind === "hunk") {
        i++;
        continue;
      }
      if (item.kind === "del") {
        const next = parsed[i + 1];
        if (next && next.kind === "add") {
          left.push({ num: item.oldNum, text: item.text.slice(1), kind: "del" });
          right.push({ num: next.newNum, text: next.text.slice(1), kind: "add" });
          i += 2;
        } else {
          left.push({ num: item.oldNum, text: item.text.slice(1), kind: "del" });
          right.push({ num: null, text: "", kind: "empty" });
          i++;
        }
      } else if (item.kind === "add") {
        left.push({ num: null, text: "", kind: "empty" });
        right.push({ num: item.newNum, text: item.text.slice(1), kind: "add" });
        i++;
      } else {
        left.push({ num: item.oldNum, text: item.text.startsWith(" ") ? item.text.slice(1) : item.text, kind: "ctx" });
        right.push({ num: item.newNum, text: item.text.startsWith(" ") ? item.text.slice(1) : item.text, kind: "ctx" });
        i++;
      }
    }
    return left.map((l, idx) => ({ left: l, right: right[idx] }));
  }, [parsed]);

  if (!diff.trim()) {
    return (
      <div className="rounded-md border border-dashed border-border-strong bg-canvas/50 p-4 text-xs text-ink-muted">
        No unified diff available.
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-md border border-border bg-canvas">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface-elevated px-3 py-2 text-xs">
        <span className="inline-flex items-center gap-1.5 font-mono font-medium text-ink-primary">
          <FileDiff className="h-3.5 w-3.5 text-accent" />
          <span>{title ?? "Unified Patch Diff"}</span>
        </span>
        <div className="flex items-center gap-1 rounded border border-border bg-canvas p-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => setMode("unified")}
            className={`inline-flex items-center gap-1 rounded px-2 py-0.5 ${
              mode === "unified" ? "bg-surface-elevated text-ink-primary" : "text-ink-muted"
            }`}
          >
            <Rows3 className="h-3 w-3" /> Unified
          </button>
          <button
            type="button"
            onClick={() => setMode("split")}
            className={`inline-flex items-center gap-1 rounded px-2 py-0.5 ${
              mode === "split" ? "bg-surface-elevated text-ink-primary" : "text-ink-muted"
            }`}
          >
            <Columns2 className="h-3 w-3" /> Split Before/After
          </button>
        </div>
      </div>

      {mode === "unified" ? (
        <div className="max-h-96 overflow-auto py-1 font-mono text-[11px] leading-5">
          {parsed.map((line, idx) => {
            const cls =
              line.kind === "add"
                ? "border-l-2 border-verified bg-verified/10 text-verified"
                : line.kind === "del"
                  ? "border-l-2 border-danger bg-danger/10 text-danger"
                  : line.kind === "hunk"
                    ? "bg-accent-subtle text-accent"
                    : line.kind === "meta"
                      ? "text-ink-muted"
                      : "text-ink-secondary";
            return (
              <div key={idx} className={`flex px-3 ${cls}`}>
                <span className="w-8 shrink-0 select-none text-right text-ink-muted tabular-nums">
                  {line.oldNum ?? ""}
                </span>
                <span className="w-8 shrink-0 select-none pr-2 text-right text-ink-muted tabular-nums">
                  {line.newNum ?? ""}
                </span>
                <pre className="whitespace-pre">{line.text}</pre>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="max-h-96 overflow-auto font-mono text-[11px] leading-5">
          <div className="grid grid-cols-2 border-b border-border bg-surface/60 px-3 py-1 text-[10px] font-medium uppercase tracking-wider text-ink-muted">
            <span>Before Patch</span>
            <span>After Patch</span>
          </div>
          {splitRows.map((row, idx) => (
            <div key={idx} className="grid grid-cols-2 divide-x divide-border">
              <div
                className={`flex px-2 ${
                  row.left.kind === "del"
                    ? "border-l-2 border-danger bg-danger/10 text-danger"
                    : "text-ink-secondary"
                }`}
              >
                <span className="w-8 shrink-0 select-none pr-2 text-right text-ink-muted tabular-nums">
                  {row.left.num ?? ""}
                </span>
                <pre className="overflow-x-auto whitespace-pre">{row.left.text}</pre>
              </div>
              <div
                className={`flex px-2 ${
                  row.right.kind === "add"
                    ? "border-l-2 border-verified bg-verified/10 text-verified"
                    : "text-ink-secondary"
                }`}
              >
                <span className="w-8 shrink-0 select-none pr-2 text-right text-ink-muted tabular-nums">
                  {row.right.num ?? ""}
                </span>
                <pre className="overflow-x-auto whitespace-pre">{row.right.text}</pre>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

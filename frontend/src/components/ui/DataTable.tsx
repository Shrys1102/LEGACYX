import type { ReactNode } from "react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "./table";

export interface DataColumn<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  className?: string;
  render: (row: T) => ReactNode;
}

interface DataTableProps<T> {
  rows: T[];
  columns: DataColumn<T>[];
  getRowKey: (row: T) => string;
  selectedKey?: string | null;
  onSelectRow?: (row: T) => void;
  emptyMessage?: string;
  maxHeightClass?: string;
}

/** Keyboard-accessible enterprise table backed by shadcn Table primitives. */
export function DataTable<T>({
  rows,
  columns,
  getRowKey,
  selectedKey,
  onSelectRow,
  emptyMessage = "No records found.",
  maxHeightClass = "max-h-[460px]",
}: DataTableProps<T>) {
  if (rows.length === 0) {
    return (
      <div className="rounded-md border border-border bg-surface px-4 py-8 text-center text-xs text-ink-muted">
        {emptyMessage}
      </div>
    );
  }

  return (
    <div className={`overflow-auto rounded-md border border-border bg-surface ${maxHeightClass}`}>
      <Table>
        <TableHeader>
          <TableRow className="border-border hover:bg-transparent">
            {columns.map((col) => (
              <TableHead
                key={col.key}
                className={`${col.align === "right" ? "text-right" : "text-left"} ${col.className ?? ""}`}
              >
                {col.header}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => {
            const key = getRowKey(row);
            const selected = selectedKey === key;
            return (
              <TableRow
                key={key}
                data-state={selected ? "selected" : undefined}
                onClick={onSelectRow ? () => onSelectRow(row) : undefined}
                tabIndex={onSelectRow ? 0 : undefined}
                onKeyDown={
                  onSelectRow
                    ? (e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          onSelectRow(row);
                        }
                      }
                    : undefined
                }
                aria-selected={onSelectRow ? selected : undefined}
                className={onSelectRow ? "cursor-pointer" : undefined}
              >
                {columns.map((col) => (
                  <TableCell
                    key={col.key}
                    className={`${col.align === "right" ? "text-right" : "text-left"} ${col.className ?? ""}`}
                  >
                    {col.render(row)}
                  </TableCell>
                ))}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}

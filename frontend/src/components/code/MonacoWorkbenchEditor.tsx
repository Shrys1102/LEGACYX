import type * as MonacoNs from "monaco-editor";
import { lazy, Suspense, useEffect, useState } from "react";
import { useWorkspace } from "../../hooks/useWorkspace";

const isJsdomOrUnitTest =
  typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent ?? "");

const LazyMonacoEditor = lazy(async () => {
  if (typeof globalThis !== "undefined" && !isJsdomOrUnitTest) {
    const { default: EditorWorker } = await import(
      "monaco-editor/editor/editor.worker.js?worker"
    );

    (
      globalThis as typeof globalThis & {
        MonacoEnvironment?: { getWorker: (_moduleId: string, label: string) => Worker };
      }
    ).MonacoEnvironment = {
      getWorker() {
        return new EditorWorker();
      },
    };
  }

  const [{ default: Editor, loader }, monaco] = await Promise.all([
    import("@monaco-editor/react"),
    import("monaco-editor/editor/editor.api.js"),
  ]);

  await Promise.all([
    import("monaco-editor/editor/contrib/find/browser/findController.js"),
    import("monaco-editor/editor/contrib/folding/browser/folding.js"),
    import("monaco-editor/editor/contrib/bracketMatching/browser/bracketMatching.js"),
    import("monaco-editor/editor/contrib/clipboard/browser/clipboard.js"),
    import("monaco-editor/languages/definitions/java/register.js"),
    import("monaco-editor/languages/definitions/xml/register.js"),
  ]);

  monaco.editor.defineTheme("legacyx-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "keyword", foreground: "D4A74A", fontStyle: "bold" },
      { token: "keyword.division", foreground: "60A5FA", fontStyle: "bold" },
      { token: "invalid.unsupported", foreground: "F87171", fontStyle: "bold" },
      { token: "string", foreground: "34D399" },
      { token: "number", foreground: "F59E0B" },
      { token: "comment", foreground: "6E7787", fontStyle: "italic" },
    ],
    colors: {
      "editor.background": "#101216",
      "editor.foreground": "#E6E8EC",
      "editor.lineHighlightBackground": "#191D24",
      "editorLineNumber.foreground": "#5C6473",
      "editorLineNumber.activeForeground": "#D4A74A",
      "editor.selectionBackground": "#D4A74A2E",
      "editorGutter.background": "#101216",
      "editorWidget.background": "#191D24",
      "editorWidget.border": "#2C323E",
    },
  });

  monaco.editor.defineTheme("legacyx-light", {
    base: "vs",
    inherit: true,
    rules: [
      { token: "keyword", foreground: "9E7118", fontStyle: "bold" },
      { token: "keyword.division", foreground: "1D4ED8", fontStyle: "bold" },
      { token: "invalid.unsupported", foreground: "B91C1C", fontStyle: "bold" },
      { token: "string", foreground: "047857" },
      { token: "number", foreground: "B45309" },
      { token: "comment", foreground: "6D737F", fontStyle: "italic" },
    ],
    colors: {
      "editor.background": "#FFFFFF",
      "editor.foreground": "#17191E",
      "editor.lineHighlightBackground": "#F5F3EE",
      "editorLineNumber.foreground": "#8B919E",
      "editorLineNumber.activeForeground": "#9E7118",
      "editor.selectionBackground": "#9E711828",
      "editorGutter.background": "#FAF9F6",
      "editorWidget.background": "#FFFFFF",
      "editorWidget.border": "#DDD9D0",
    },
  });

  loader.config({ monaco: monaco as unknown as typeof MonacoNs });

  const alreadyRegistered = monaco.languages
    .getLanguages()
    .some((lang: { id: string }) => lang.id === "cobol");

  if (!alreadyRegistered) {
    monaco.languages.register({ id: "cobol" });
    monaco.languages.setMonarchTokensProvider("cobol", {
      ignoreCase: true,
      tokenizer: {
        root: [
          [/^.{6}[*/].*$/, "comment"],
          [/\*>.*$/, "comment"],
          [
            /\b(IDENTIFICATION|ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\b/,
            "keyword.division",
          ],
          [
            /\b(WORKING-STORAGE|LOCAL-STORAGE|LINKAGE|FILE|INPUT-OUTPUT|CONFIGURATION)\s+SECTION\b/,
            "keyword.division",
          ],
          [/\b(EXEC\s+CICS|EXEC\s+SQL|END-EXEC|ALTER)\b/, "invalid.unsupported"],
          [
            /\b(PROGRAM-ID|AUTHOR|COPY|REPLACING|SELECT|ASSIGN|FD|PIC|PICTURE|COMP-3|COMP|BINARY|VALUE|ROUNDED|ON\s+SIZE\s+ERROR|MOVE|COMPUTE|ADD|SUBTRACT|MULTIPLY|DIVIDE|IF|ELSE|END-IF|EVALUATE|WHEN|END-EVALUATE|PERFORM|UNTIL|VARYING|END-PERFORM|GO\s+TO|CALL|OPEN|READ|WRITE|REWRITE|CLOSE|DISPLAY|ACCEPT|STOP\s+RUN|GOBACK|EXIT|INITIALIZE|SEARCH|STRING|UNSTRING|INSPECT)\b/,
            "keyword",
          ],
          [/\b[0-9]+(\.[0-9]+)?\b/, "number"],
          [/"([^"\\]|\\.)*"/, "string"],
          [/'([^'\\]|\\.)*'/, "string"],
        ],
      },
    });
  }

  return { default: Editor };
});

interface MonacoWorkbenchEditorProps {
  value: string;
  language: "cobol" | "java" | "json" | "xml" | "plaintext";
  height?: string;
  highlightLine?: number | null;
  highlightRange?: { start: number; end: number } | null;
  searchQuery?: string;
  minimap?: boolean;
  readOnly?: boolean;
}

function FallbackLineViewer({
  value,
  highlightLine,
  highlightRange,
  searchQuery,
}: {
  value: string;
  highlightLine?: number | null;
  highlightRange?: { start: number; end: number } | null;
  searchQuery?: string;
}) {
  const lines = value.split(/\r?\n/);
  const qLower = searchQuery?.trim().toLowerCase() ?? "";

  return (
    <div className="h-full overflow-auto bg-canvas py-2 font-mono text-[12px] leading-6">
      {lines.map((line, idx) => {
        const ln = idx + 1;
        const inRange =
          highlightRange !== null &&
          highlightRange !== undefined &&
          ln >= highlightRange.start &&
          ln <= highlightRange.end;
        const isHi = highlightLine === ln || inRange;
        const isMatch = Boolean(qLower && line.toLowerCase().includes(qLower));
        return (
          <div
            key={ln}
            className={`flex px-3 ${
              isHi
                ? "border-l-2 border-accent bg-accent-subtle text-ink-primary"
                : isMatch
                  ? "border-l-2 border-warning bg-amber-500/15 text-ink-primary"
                  : "text-ink-secondary hover:bg-surface-elevated/40"
            }`}
          >
            <span className="w-11 shrink-0 select-none pr-3 text-right text-ink-muted tabular-nums">
              {ln}
            </span>
            <pre className="whitespace-pre text-ink-primary">{line}</pre>
          </div>
        );
      })}
    </div>
  );
}

export function MonacoWorkbenchEditor({
  value,
  language,
  height = "480px",
  highlightLine,
  highlightRange,
  searchQuery,
  minimap = false,
  readOnly = true,
}: MonacoWorkbenchEditorProps) {
  const { theme } = useWorkspace();
  const [editorApi, setEditorApi] = useState<{
    editor: MonacoNs.editor.IStandaloneCodeEditor;
    monaco: typeof MonacoNs;
  } | null>(null);

  useEffect(() => {
    if (!editorApi) return;
    const { editor, monaco } = editorApi;
    const start = highlightRange?.start ?? highlightLine ?? null;
    const end = highlightRange?.end ?? highlightLine ?? null;
    if (start && end) {
      editor.revealLineInCenter(start);
      const collection = editor.createDecorationsCollection([
        {
          range: new monaco.Range(start, 1, end, 1),
          options: {
            isWholeLine: true,
            className: "bg-amber-500/15",
            linesDecorationsClassName: "border-l-2 border-amber-500",
          },
        },
      ]);
      return () => collection.clear();
    }
    return undefined;
  }, [editorApi, highlightLine, highlightRange]);

  if (isJsdomOrUnitTest) {
    return (
      <div style={{ height }} className="overflow-hidden">
        <FallbackLineViewer
          value={value}
          highlightLine={highlightLine}
          highlightRange={highlightRange}
          searchQuery={searchQuery}
        />
      </div>
    );
  }

  return (
    <div style={{ height }} className="w-full overflow-hidden">
      <Suspense
        fallback={
          <FallbackLineViewer
            value={value}
            highlightLine={highlightLine}
            highlightRange={highlightRange}
            searchQuery={searchQuery}
          />
        }
      >
        <LazyMonacoEditor
          height="100%"
          language={language}
          value={value}
          theme={theme === "light" ? "legacyx-light" : "legacyx-dark"}
          onMount={(editor, monaco) =>
            setEditorApi({
              editor: editor as unknown as MonacoNs.editor.IStandaloneCodeEditor,
              monaco: monaco as unknown as typeof MonacoNs,
            })
          }
          options={{
            readOnly,
            minimap: { enabled: minimap },
            fontSize: 12.5,
            lineHeight: 20,
            fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, monospace",
            scrollBeyondLastLine: false,
            renderLineHighlight: "line",
            smoothScrolling: true,
            padding: { top: 10, bottom: 10 },
            automaticLayout: true,
            wordWrap: "off",
            folding: true,
            glyphMargin: false,
          }}
        />
      </Suspense>
    </div>
  );
}

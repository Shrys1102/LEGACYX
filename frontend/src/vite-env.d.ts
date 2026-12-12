/// <reference types="vite/client" />

declare module "monaco-editor/editor/*.worker.js?worker" {
  const WorkerConstructor: { new (): Worker };
  export default WorkerConstructor;
}

declare module "monaco-editor/editor/editor.api.js" {
  export * from "monaco-editor";
}

declare module "monaco-editor/editor/contrib/*" {
  const contrib: unknown;
  export default contrib;
}

declare module "monaco-editor/languages/*" {
  const lang: unknown;
  export default lang;
}

export interface ProjectItem {
  id: string;
  name: string;
  description: string | null;
  source_type: string;
  cobol_format: string;
  status: string;
  manifest_sha256: string | null;
  files_count: number;
  programs_count: number;
  copybooks_count: number;
  created_at: string;
  updated_at: string;
}

export interface SourceFileItem {
  id: string;
  project_id: string;
  relative_path: string;
  classification: "PROGRAM" | "COPYBOOK" | string;
  is_probable_main: boolean;
  source_format: "FIXED" | "FREE" | string;
  encoding: string;
  size_bytes: number;
  line_count: number;
  code_lines: number;
  comment_lines: number;
  blank_lines: number;
  sha256: string;
  is_duplicate_content: boolean;
  duplicate_of_path: string | null;
  created_at: string;
}

export interface SourceFileContent {
  id: string;
  project_id: string;
  relative_path: string;
  classification: string;
  source_format: string;
  encoding: string;
  sha256: string;
  line_count: number;
  content: string;
}

export interface SourceUploadResult {
  project_id: string;
  manifest_sha256: string;
  files_uploaded: number;
  programs_count: number;
  copybooks_count: number;
  duplicate_files_detected: number;
  files: SourceFileItem[];
}

export interface SourceSpan {
  file: string;
  start_line: number;
  end_line: number;
  start_column: number | null;
  end_column: number | null;
  source_text: string | null;
}

export interface StaticAnalysisReport {
  ir_version: string;
  overview: {
    files_analyzed: number;
    programs_identified: number;
    copybooks_identified: number;
    total_lines: number;
    code_lines: number;
    comment_lines: number;
    blank_lines: number;
    parser_diagnostics_count: number;
    error_count: number;
    warning_count: number;
  };
  programs: Array<{
    program_id: string;
    source_filename: string;
    source_format: string;
    divisions_present: string[];
    sections_count: number;
    paragraphs_count: number;
    variables_count: number;
    files_count: number;
    supportability_tier: string;
    cyclomatic_complexity: number;
  }>;
  operation_inventory: {
    assignments: number;
    arithmetic_ops: number;
    conditionals: number;
    loops: number;
    paragraph_invocations: number;
    program_calls: number;
    io_operations: number;
    string_operations: number;
    unsupported_constructs: number;
    partial_constructs: number;
  };
  compatibility: {
    overall_tier: string;
    supported_constructs: string[];
    partially_supported_constructs: string[];
    unsupported_constructs: string[];
    migration_risks: string[];
  };
  fact_vs_inference: {
    confirmed_facts: string[];
    inferred_findings: string[];
  };
}

export interface AnalysisOverview {
  project_id: string;
  analysis_id: string;
  job_id: string;
  status: string;
  parser_name: string;
  parser_version: string;
  ir_version: string;
  supportability_tier: string;
  created_at: string;
  report: StaticAnalysisReport;
}

export interface StatementIR {
  id: string;
  statement_type: string;
  verb: string;
  support_status: "SUPPORTED" | "PARTIAL" | "UNSUPPORTED";
  support_note: string | null;
  targets: string[];
  reads: string[];
  perform_targets: string[];
  call_target: string | null;
  file_target: string | null;
  children: StatementIR[];
  source_span: SourceSpan;
}

export interface ProgramIR {
  ir_version: string;
  metadata: {
    program_id: string;
    source_filename: string;
    source_format: string;
    parser_name: string;
    parser_version: string;
    source_sha256: string;
  };
  divisions: Record<string, { name: string; present: boolean; source_span: SourceSpan | null }>;
  files: Array<{
    logical_name: string;
    assign_to: string | null;
    organization: string | null;
    access_mode: string | null;
    file_status_var: string | null;
    record_names: string[];
    source_span: SourceSpan;
  }>;
  sections: Array<{
    id: string;
    name: string;
    paragraphs: string[];
    source_span: SourceSpan;
  }>;
  paragraphs: Array<{
    id: string;
    name: string;
    section_name: string | null;
    statements: StatementIR[];
    performs: string[];
    reads: string[];
    writes: string[];
    source_span: SourceSpan;
  }>;
}

export interface AnalysisStructureResponse {
  project_id: string;
  ir_version: string;
  programs: ProgramIR[];
}

export interface VariableReferenceSummary {
  name: string;
  level: number;
  section: string;
  is_group: boolean;
  pic_raw: string | null;
  canonical_type: string;
  digits: number | null;
  scale: number | null;
  signed: boolean;
  usage: string;
  read_count: number;
  write_count: number;
  is_unused: boolean;
  declaration_span: SourceSpan;
}

export interface AnalysisVariablesResponse {
  project_id: string;
  programs: Array<{
    program_id: string;
    source_filename: string;
    supportability_tier: string;
    variables: VariableReferenceSummary[];
    undefined_identifiers: Array<{
      identifier: string;
      statement_id: string;
      source_span: SourceSpan;
    }>;
    unused_variables: string[];
  }>;
}

export interface DependencyGraph {
  nodes: Array<{
    id: string;
    label: string;
    node_type: string;
    file_path: string | null;
    confirmed: boolean;
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    relationship_type: string;
    confirmed: boolean;
    source_location: SourceSpan | null;
    detail: string | null;
  }>;
  internal_dependencies: string[];
  external_dependencies: string[];
  missing_dependencies: string[];
  circular_dependencies: string[][];
}

export interface CopybookResolutionReport {
  references: Array<{
    copybook_name: string;
    referenced_from_file: string;
    referenced_at_line: number;
    resolved_file: string | null;
    status: "RESOLVED" | "MISSING" | "CIRCULAR";
    cycle_path: string[];
  }>;
  missing_copybooks: string[];
  circular_chains: string[][];
}

export interface AnalysisDependenciesResponse {
  project_id: string;
  dependency_graph: DependencyGraph;
  copybook_reports: Record<string, CopybookResolutionReport>;
}

export interface AnalysisDiagnosticsResponse {
  project_id: string;
  diagnostics: Array<{
    severity: "ERROR" | "WARNING" | "INFO";
    code: string;
    message: string;
    location: { file: string; line: number; column: number | null };
    offending_token: string | null;
    phase: string;
  }>;
  construct_findings: Array<{
    verb: string;
    statement_type: string;
    classification: "SUPPORTED" | "PARTIAL" | "UNSUPPORTED";
    reason: string;
    source_span: SourceSpan;
  }>;
}

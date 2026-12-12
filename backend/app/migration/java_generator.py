"""Deterministic Java 21 + Maven Code Generator preserving COBOL semantics & line provenance."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import DataTypeCategory, ParagraphIR, SourceSpan, StatementIR, SupportClassification
from app.agents.migration_planner import MigrationPlan, PlannedMigrationUnit, to_camel_case, to_pascal_case
from app.migration.ir import MigrationIR, MigrationUnitIR, MigrationVariableIR
from app.migration.type_mapper import TypeMappingRecord

_IDENT_TOK_RE = re.compile(r"[A-Z][A-Z0-9-]*", re.IGNORECASE)
_OP_CONVERT_RE = re.compile(r"\b(AND|OR|NOT|EQUAL\s+TO|GREATER\s+THAN\s+OR\s+EQUAL\s+TO|LESS\s+THAN\s+OR\s+EQUAL\s+TO|GREATER\s+THAN|LESS\s+THAN|IS\s+NUMERIC|ZERO|ZEROS|ZEROES|SPACE|SPACES)\b", re.IGNORECASE)


class GeneratedFileRecord(BaseModel):
    """Metadata and exact SHA-256 for a generated file in the Maven bundle."""

    relative_path: str
    artifact_type: str  # POM | JAVA_RUNTIME | JAVA_MODEL | JAVA_SERVICE | JAVA_MAIN | JAVA_TEST | METADATA
    sha256: str
    line_count: int
    content: str


class MigrationTraceabilityEntry(BaseModel):
    """Bidirectional traceability mapping between COBOL IR/Rules and exact Java source lines."""

    trace_id: str
    program_id: str
    generated_file: str
    target_class: str
    target_method: str
    target_start_line: int
    target_end_line: int
    original_file: str
    original_start_line: int
    original_end_line: int
    ir_node_id: str
    business_rule_ids: list[str] = Field(default_factory=list)
    transformation_method: str  # DETERMINISTIC | HYBRID_AI | UNSUPPORTED_STUB
    validation_status: str = "GENERATED"


class JavaGenerationBundle(BaseModel):
    """Complete generated Maven project and bidirectional traceability records."""

    output_dir: str
    version_tag: str
    files: list[GeneratedFileRecord] = Field(default_factory=list)
    traceability: list[MigrationTraceabilityEntry] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    unsupported_count: int = 0
    unsupported_constructs: list[dict[str, Any]] = Field(default_factory=list)
    requires_review: bool = False


def _pom_xml(project_slug: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>

    <groupId>com.legacyx.migrated</groupId>
    <artifactId>{project_slug}</artifactId>
    <version>1.0.0-SNAPSHOT</version>
    <packaging>jar</packaging>

    <properties>
        <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
        <maven.compiler.source>21</maven.compiler.source>
        <maven.compiler.target>21</maven.compiler.target>
        <junit.jupiter.version>5.11.4</junit.jupiter.version>
    </properties>

    <dependencies>
        <dependency>
            <groupId>org.junit.jupiter</groupId>
            <artifactId>junit-jupiter</artifactId>
            <version>${{junit.jupiter.version}}</version>
            <scope>test</scope>
        </dependency>
    </dependencies>

    <build>
        <plugins>
            <plugin>
                <groupId>org.apache.maven.plugins</groupId>
                <artifactId>maven-surefire-plugin</artifactId>
                <version>3.5.2</version>
            </plugin>
        </plugins>
    </build>
</project>
"""


def _cobol_decimal_java(runtime_pkg: str) -> str:
    return f"""package {runtime_pkg};

import java.math.BigDecimal;
import java.math.MathContext;
import java.math.RoundingMode;

/**
 * Deterministic fixed-point decimal semantics matching COBOL PIC 9/S9/V9,
 * ROUNDED (HALF_UP) vs default truncation (DOWN), and ON SIZE ERROR overflow checks.
 */
public final class CobolDecimal {{

    public static final MathContext INTERMEDIATE_MC = MathContext.DECIMAL128;

    private CobolDecimal() {{}}

    public static BigDecimal of(String raw, int digits, int scale, boolean signed) {{
        return assign(new BigDecimal(raw), digits, scale, signed, false, null);
    }}

    public static BigDecimal of(BigDecimal value, int digits, int scale, boolean signed) {{
        return assign(value, digits, scale, signed, false, null);
    }}

    public static BigDecimal assign(
            BigDecimal value,
            int digits,
            int scale,
            boolean signed,
            boolean rounded,
            Runnable onSizeError
    ) {{
        BigDecimal src = value == null ? BigDecimal.ZERO : value;
        if (!signed && src.signum() < 0) {{
            src = src.abs();
        }}
        RoundingMode mode = rounded ? RoundingMode.HALF_UP : RoundingMode.DOWN;
        BigDecimal scaled = src.setScale(scale, mode);

        int maxIntDigits = Math.max(0, digits - scale);
        BigDecimal limit = BigDecimal.TEN.pow(maxIntDigits);
        if (scaled.abs().compareTo(limit) >= 0) {{
            if (onSizeError != null) {{
                onSizeError.run();
                return BigDecimal.ZERO.setScale(scale, RoundingMode.DOWN);
            }}
            // COBOL truncates high-order digits modulo 10^(digits-scale) when ON SIZE ERROR is absent
            BigDecimal remainder = scaled.abs().remainder(limit);
            scaled = scaled.signum() < 0 ? remainder.negate() : remainder;
        }}
        return scaled.setScale(scale, RoundingMode.DOWN);
    }}

    public static int assignInt(long value, int digits, boolean signed, Runnable onSizeError) {{
        long v = (!signed && value < 0) ? Math.abs(value) : value;
        long limit = (long) Math.pow(10, Math.min(digits, 9));
        if (Math.abs(v) >= limit) {{
            if (onSizeError != null) {{
                onSizeError.run();
                return 0;
            }}
            v = v % limit;
        }}
        return (int) v;
    }}

    public static BigDecimal toDecimal(Object value) {{
        if (value instanceof BigDecimal bd) return bd;
        if (value instanceof Number n) return BigDecimal.valueOf(n.longValue());
        if (value instanceof String s) return new BigDecimal(s.trim());
        return BigDecimal.ZERO;
    }}

    public static boolean unsupportedCondition(String detail) {{
        throw new UnsupportedOperationException("LEGACYX_UNSUPPORTED_CONDITION: " + detail);
    }}
}}
"""


def _cobol_string_java(runtime_pkg: str) -> str:
    return f"""package {runtime_pkg};

/**
 * Deterministic COBOL alphanumeric PIC X / PIC A fixed-width padding and comparison helpers.
 */
public final class CobolString {{

    private CobolString() {{}}

    public static String fixedWidth(String value, int length) {{
        String raw = value == null ? "" : value;
        if (raw.length() == length) {{
            return raw;
        }}
        if (raw.length() > length) {{
            return raw.substring(0, length);
        }}
        return raw + " ".repeat(length - raw.length());
    }}

    public static String spaces(int length) {{
        return " ".repeat(Math.max(0, length));
    }}

    public static boolean equalsFixed(String a, String b) {{
        String left = (a == null ? "" : a).stripTrailing();
        String right = (b == null ? "" : b).stripTrailing();
        return left.equals(right);
    }}
}}
"""


class JavaCodeGenerator:
    """Deterministic IR-driven Java 21 Maven project generator."""

    def generate_project(
        self,
        *,
        migration_ir: MigrationIR,
        plan: MigrationPlan,
        output_root: Path,
        version_tag: str,
    ) -> JavaGenerationBundle:
        project_dir = output_root / migration_ir.project_id / version_tag
        project_dir.mkdir(parents=True, exist_ok=True)

        slug = re.sub(r"[^a-z0-9-]+", "-", migration_ir.project_id.lower()).strip("-") or "legacyx-migrated"
        runtime_pkg = f"{plan.base_package}.runtime"

        files: list[GeneratedFileRecord] = []
        traceability: list[MigrationTraceabilityEntry] = []
        warnings: list[str] = list(plan.warnings)
        unsupported_count = 0
        generated_unsupported_constructs: list[dict[str, Any]] = []
        trace_seq = 0

        def _write_artifact(rel_path: str, artifact_type: str, content: str) -> None:
            full = project_dir / rel_path
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text(content, encoding="utf-8")
            sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
            files.append(
                GeneratedFileRecord(
                    relative_path=rel_path,
                    artifact_type=artifact_type,
                    sha256=sha,
                    line_count=len(content.splitlines()),
                    content=content,
                )
            )

        _write_artifact("pom.xml", "POM", _pom_xml(slug))
        rt_dir = "src/main/java/" + runtime_pkg.replace(".", "/")
        _write_artifact(f"{rt_dir}/CobolDecimal.java", "JAVA_RUNTIME", _cobol_decimal_java(runtime_pkg))
        _write_artifact(f"{rt_dir}/CobolString.java", "JAVA_RUNTIME", _cobol_string_java(runtime_pkg))

        plan_by_prog = {u.program_id: u for u in plan.units}

        for unit in migration_ir.units:
            planned = plan_by_prog[unit.program_id]
            pkg_path = planned.target_package.replace(".", "/")
            mapping_by_name = {m.variable_name: m for m in planned.type_mappings}
            var_by_name = {v.name: v for v in unit.variables}
            cond88_by_name: dict[str, str] = {}
            for v in unit.variables:
                for c88 in v.conditions_88:
                    cond88_by_name[str(c88["name"]).upper()] = to_pascal_case(str(c88["name"]))

            rule_ids_by_ir_node: dict[str, list[str]] = {}
            for rb in unit.business_rules:
                for nid in rb.ir_node_ids:
                    rule_ids_by_ir_node.setdefault(nid, []).append(rb.rule_code)

            # 1. Generate State / Model class
            state_code = self._emit_state_class(
                unit=unit,
                planned=planned,
                runtime_pkg=runtime_pkg,
                mapping_by_name=mapping_by_name,
            )
            _write_artifact(f"src/main/java/{pkg_path}/{planned.target_state_class}.java", "JAVA_MODEL", state_code)

            # 2. Generate Service class with line-accurate traceability
            svc_rel = f"src/main/java/{pkg_path}/{planned.target_service_class}.java"
            svc_lines: list[str] = [
                f"package {planned.target_package};",
                "",
                f"import {runtime_pkg}.CobolDecimal;",
                f"import {runtime_pkg}.CobolString;",
                "import java.math.BigDecimal;",
                "import java.math.RoundingMode;",
                "import java.util.ArrayList;",
                "import java.util.List;",
                "",
                "/**",
                f" * Migrated from COBOL program {unit.program_id} ({unit.source_filename}).",
                f" * Source SHA-256: {unit.source_sha256}",
                " */",
                f"public class {planned.target_service_class} {{",
                "",
                f"    private final {planned.target_state_class} state;",
                "    private final List<String> displayOutput = new ArrayList<>();",
                "    private boolean stopRequested = false;",
                "",
                f"    public {planned.target_service_class}() {{",
                f"        this(new {planned.target_state_class}());",
                "    }",
                "",
                f"    public {planned.target_service_class}({planned.target_state_class} state) {{",
                "        this.state = state;",
                "    }",
                "",
                f"    public {planned.target_state_class} getState() {{",
                "        return state;",
                "    }",
                "",
                "    public List<String> execute() {",
                "        displayOutput.clear();",
                "        stopRequested = false;",
            ]
            if unit.paragraphs:
                first_method = to_camel_case(unit.paragraphs[0].name)
                svc_lines.append(f"        {first_method}();")
            svc_lines.extend([
                "        return List.copyOf(displayOutput);",
                "    }",
                "",
            ])

            para_method_map = {p.name: to_camel_case(p.name) for p in unit.paragraphs}
            para_order = [p.name for p in unit.paragraphs]

            for para in unit.paragraphs:
                method_name = para_method_map[para.name]
                svc_lines.append(
                    f"    // COBOL Paragraph {para.name} ({para.source_span.file}:{para.source_span.start_line}-{para.source_span.end_line})"
                )
                svc_lines.append(f"    private void {method_name}() {{")

                for stmt in para.statements:
                    start_ln = len(svc_lines) + 1
                    stmt_unsupported_records: list[dict[str, Any]] = []
                    emitted, stmt_warnings, stmt_unsupported, method_tag = self._emit_statement(
                        stmt=stmt,
                        indent="        ",
                        var_by_name=var_by_name,
                        mapping_by_name=mapping_by_name,
                        cond88_by_name=cond88_by_name,
                        para_method_map=para_method_map,
                        para_order=para_order,
                        unsupported_records=stmt_unsupported_records,
                    )
                    svc_lines.extend(emitted)
                    end_ln = len(svc_lines)
                    warnings.extend(stmt_warnings)
                    unsupported_count += stmt_unsupported
                    for rec in stmt_unsupported_records:
                        rec.setdefault("program_id", unit.program_id)
                        generated_unsupported_constructs.append(rec)

                    trace_seq += 1
                    traceability.append(
                        MigrationTraceabilityEntry(
                            trace_id=f"TRC-{trace_seq:05d}",
                            program_id=unit.program_id,
                            generated_file=svc_rel,
                            target_class=planned.target_service_class,
                            target_method=method_name,
                            target_start_line=start_ln,
                            target_end_line=max(start_ln, end_ln),
                            original_file=stmt.source_span.file,
                            original_start_line=stmt.source_span.start_line,
                            original_end_line=stmt.source_span.end_line,
                            ir_node_id=stmt.id,
                            business_rule_ids=rule_ids_by_ir_node.get(stmt.id, []),
                            transformation_method=method_tag,
                            validation_status="REQUIRES_REVIEW" if method_tag == "UNSUPPORTED_STUB" else "GENERATED",
                        )
                    )

                svc_lines.extend(["    }", ""])

            svc_lines.append("}")
            _write_artifact(svc_rel, "JAVA_SERVICE", "\n".join(svc_lines) + "\n")

            # 3. Generate Main Entrypoint
            main_rel = f"src/main/java/{pkg_path}/{planned.target_entrypoint_class}.java"
            main_code = "\n".join([
                f"package {planned.target_package};",
                "",
                f"public final class {planned.target_entrypoint_class} {{",
                f"    private {planned.target_entrypoint_class}() {{}}",
                "",
                "    public static void main(String[] args) {",
                f"        {planned.target_service_class} service = new {planned.target_service_class}();",
                "        for (String line : service.execute()) {",
                "            System.out.println(line);",
                "        }",
                "    }",
                "}",
                "",
            ])
            _write_artifact(main_rel, "JAVA_MAIN", main_code)

            # 4. Generate JUnit 5 smoke test
            test_rel = f"src/test/java/{pkg_path}/{planned.target_service_class}SmokeTest.java"
            has_unsupported = unsupported_count > 0 or unit.supportability_tier in ("UNSUPPORTED", "SYNTAX_ERROR")
            test_body = (
                "        org.junit.jupiter.api.Assertions.assertThrows(\n"
                "                UnsupportedOperationException.class,\n"
                "                service::execute\n"
                "        );"
                if has_unsupported
                else "        java.util.List<String> output = service.execute();\n"
                     "        org.junit.jupiter.api.Assertions.assertNotNull(output);"
            )
            test_code = "\n".join([
                f"package {planned.target_package};",
                "",
                "import org.junit.jupiter.api.Test;",
                "",
                f"class {planned.target_service_class}SmokeTest {{",
                "    @Test",
                "    void executesGeneratedEntrypoint() {",
                f"        {planned.target_service_class} service = new {planned.target_service_class}();",
                test_body,
                "    }",
                "}",
                "",
            ])
            _write_artifact(test_rel, "JAVA_TEST", test_code)

        has_review_items = (
            unsupported_count > 0
            or bool(generated_unsupported_constructs)
            or bool(plan.unsupported_constructs)
            or any(u.supportability_tier in ("PARTIAL_MIGRATION", "UNSUPPORTED", "SYNTAX_ERROR") for u in migration_ir.units)
        )
        return JavaGenerationBundle(
            output_dir=str(project_dir),
            version_tag=version_tag,
            files=files,
            traceability=traceability,
            warnings=list(dict.fromkeys(warnings)),
            unsupported_count=unsupported_count,
            unsupported_constructs=generated_unsupported_constructs,
            requires_review=has_review_items,
        )

    def _emit_state_class(
        self,
        *,
        unit: MigrationUnitIR,
        planned: PlannedMigrationUnit,
        runtime_pkg: str,
        mapping_by_name: dict[str, TypeMappingRecord],
    ) -> str:
        lines = [
            f"package {planned.target_package};",
            "",
            f"import {runtime_pkg}.CobolDecimal;",
            f"import {runtime_pkg}.CobolString;",
            "import java.math.BigDecimal;",
            "import java.util.ArrayList;",
            "import java.util.List;",
            "",
            f"public class {planned.target_state_class} {{",
        ]
        seen_fields: set[str] = set()

        for v in unit.variables:
            if v.name == "FILLER" or v.is_group or v.level in (66, 88):
                continue
            field_name = to_camel_case(v.name)
            if field_name in seen_fields:
                continue
            seen_fields.add(field_name)
            mapping = mapping_by_name[v.name]
            init_expr = self._initial_value_expr(v, mapping)
            lines.append(
                f"    // COBOL {v.name} PIC {v.pic_raw or 'N/A'} ({v.source_span.file}:{v.source_span.start_line})"
            )
            lines.append(f"    public {mapping.target_java_type} {field_name} = {init_expr};")

            # Emit 88-level condition predicates
            for c88 in v.conditions_88:
                pred_name = f"is{to_pascal_case(str(c88['name']))}"
                vals = [str(val).strip("'\"") for val in c88.get("values", [])]
                if mapping.target_java_type == "String":
                    checks = " || ".join(f'CobolString.equalsFixed({field_name}, "{val}")' for val in vals) or "false"
                else:
                    checks = " || ".join(f"{field_name} == {val}" for val in vals) or "false"
                lines.append(f"    public boolean {pred_name}() {{ return {checks}; }}")

        lines.append("}")
        return "\n".join(lines) + "\n"

    def _initial_value_expr(self, var: MigrationVariableIR, mapping: TypeMappingRecord) -> str:
        if var.occurs_max:
            return f"new ArrayList<>({var.occurs_max})"
        t = mapping.target_java_type
        kind = var.initial_value_kind
        lit = var.initial_value_literal

        if t == "BigDecimal":
            scale = var.scale or 2
            digits = var.digits or 9
            raw = lit if (kind in ("NUMERIC", "ZERO") and lit is not None) else "0"
            return f'CobolDecimal.of("{raw}", {digits}, {scale}, {"true" if var.signed else "false"})'
        if t in ("int", "long"):
            suffix = "L" if t == "long" else ""
            if kind in ("NUMERIC", "ZERO") and lit is not None:
                try:
                    return f"{int(float(lit))}{suffix}"
                except ValueError:
                    return f"0{suffix}"
            return f"0{suffix}"
        if t == "String":
            length = var.length or 1
            if kind == "SPACE":
                return f"CobolString.spaces({length})"
            if kind == "STRING" and lit is not None:
                esc = lit.replace('"', '\\"')
                return f'CobolString.fixedWidth("{esc}", {length})'
            return f"CobolString.spaces({length})"
        return "null"

    def _java_var(self, cobol_name: str, var_by_name: dict[str, MigrationVariableIR]) -> str:
        up = cobol_name.strip().upper()
        return f"state.{to_camel_case(up)}"

    def _translate_value_expr(
        self,
        raw: str,
        var_by_name: dict[str, MigrationVariableIR],
        mapping_by_name: dict[str, TypeMappingRecord],
        as_decimal: bool = False,
    ) -> str:
        tok = raw.strip()
        up = tok.upper()
        if up in ("ZERO", "ZEROS", "ZEROES"):
            return "BigDecimal.ZERO" if as_decimal else "0"
        if up in ("SPACE", "SPACES"):
            return '" "'
        if (tok.startswith('"') and tok.endswith('"')) or (tok.startswith("'") and tok.endswith("'")):
            inner = tok[1:-1].replace('"', '\\"')
            return f'new BigDecimal("{inner}")' if as_decimal else f'"{inner}"'
        if re.match(r"^[+-]?\d+(?:\.\d+)?$", tok):
            return f'new BigDecimal("{tok}")' if as_decimal else tok

        if up in var_by_name:
            jvar = self._java_var(up, var_by_name)
            m = mapping_by_name.get(up)
            if as_decimal and m and m.target_java_type in ("int", "long"):
                return f"BigDecimal.valueOf({jvar})"
            return jvar

        # Arithmetic expression translation (only after verifying token is not a hyphenated COBOL identifier)
        if any(op in tok for op in ("+", "-", "*", "/", "(", ")")):
            return self._translate_arithmetic_expr(tok, var_by_name, mapping_by_name)
        return tok

    def _translate_arithmetic_expr(
        self,
        raw: str,
        var_by_name: dict[str, MigrationVariableIR],
        mapping_by_name: dict[str, TypeMappingRecord],
    ) -> str:
        # Tokenize arithmetic expression cleanly into BigDecimal calls
        tokens = re.findall(r"'(?:[^']*)'|\"(?:[^\"]*)\"|[A-Za-z][A-Za-z0-9-]*|\d+(?:\.\d+)?|\*\*|[+\-*/()]", raw)
        # Convert infix tokens using shunting-yard to a nested BigDecimal AST string
        prec = {"+": 1, "-": 1, "*": 2, "/": 2, "**": 3}
        out_vals: list[str] = []
        ops: list[str] = []

        def _atom(t: str) -> str:
            if t.startswith(("'", '"')):
                return f'new BigDecimal("{t[1:-1]}")'
            if re.match(r"^\d+(?:\.\d+)?$", t):
                return f'new BigDecimal("{t}")'
            up = t.upper()
            if up in ("ZERO", "ZEROS", "ZEROES"):
                return "BigDecimal.ZERO"
            jvar = self._java_var(up, var_by_name)
            m = mapping_by_name.get(up)
            if m and m.target_java_type in ("int", "long"):
                return f"BigDecimal.valueOf({jvar})"
            return jvar

        def _apply_op() -> None:
            op = ops.pop()
            if len(out_vals) < 2:
                return
            right = out_vals.pop()
            left = out_vals.pop()
            if op == "+":
                out_vals.append(f"({left}).add({right}, CobolDecimal.INTERMEDIATE_MC)")
            elif op == "-":
                out_vals.append(f"({left}).subtract({right}, CobolDecimal.INTERMEDIATE_MC)")
            elif op == "*":
                out_vals.append(f"({left}).multiply({right}, CobolDecimal.INTERMEDIATE_MC)")
            elif op == "/":
                out_vals.append(f"({left}).divide({right}, CobolDecimal.INTERMEDIATE_MC)")
            elif op == "**":
                out_vals.append(f"({left}).pow(({right}).intValue(), CobolDecimal.INTERMEDIATE_MC)")

        prev_was_op = True
        for tok in tokens:
            if tok == "(":
                ops.append(tok)
                prev_was_op = True
            elif tok == ")":
                while ops and ops[-1] != "(":
                    _apply_op()
                if ops and ops[-1] == "(":
                    ops.pop()
                prev_was_op = False
            elif tok in prec:
                if tok == "-" and prev_was_op:
                    out_vals.append("BigDecimal.ZERO")
                while ops and ops[-1] in prec and prec[ops[-1]] >= prec[tok]:
                    _apply_op()
                ops.append(tok)
                prev_was_op = True
            else:
                out_vals.append(_atom(tok))
                prev_was_op = False

        while ops:
            if ops[-1] == "(":
                ops.pop()
                continue
            _apply_op()

        return out_vals[0] if len(out_vals) == 1 else "BigDecimal.ZERO"

    def _emit_assign(
        self,
        target_cobol: str,
        val_expr: str,
        rounded: bool,
        var_by_name: dict[str, MigrationVariableIR],
        mapping_by_name: dict[str, TypeMappingRecord],
        on_size_err_var: str | None = None,
    ) -> str:
        up = target_cobol.strip().upper()
        m = mapping_by_name.get(up)
        jvar = self._java_var(up, var_by_name)
        err_cb = f"() -> {on_size_err_var}[0] = true" if on_size_err_var else "null"

        if m and m.target_java_type == "BigDecimal":
            digits = m.digits or 9
            scale = m.scale or 2
            signed = "true" if m.signed else "false"
            rflag = "true" if rounded else "false"
            return f"{jvar} = CobolDecimal.assign(CobolDecimal.toDecimal({val_expr}), {digits}, {scale}, {signed}, {rflag}, {err_cb});"
        if m and m.target_java_type in ("int", "long"):
            digits = m.digits or 4
            signed = "true" if m.signed else "false"
            cast_t = "int" if m.target_java_type == "int" else "long"
            if "BigDecimal" in val_expr or "CobolDecimal" in val_expr:
                return f"{jvar} = ({cast_t}) CobolDecimal.assignInt(({val_expr}).longValue(), {digits}, {signed}, {err_cb});"
            return f"{jvar} = ({cast_t}) CobolDecimal.assignInt((long) ({val_expr}), {digits}, {signed}, {err_cb});"
        if m and m.target_java_type == "String":
            length = m.length or 10
            return f"{jvar} = CobolString.fixedWidth(String.valueOf({val_expr}), {length});"
        return f"{jvar} = {val_expr};"

    @staticmethod
    def _unsupported_condition_call(reason: str) -> str:
        safe = reason.replace("\\", "\\\\").replace('"', '\\"').replace("*/", "")
        return f'CobolDecimal.unsupportedCondition("{safe}")'

    @staticmethod
    def _strip_outer_parens(text: str) -> str:
        stripped = text.strip()
        while stripped.startswith("(") and stripped.endswith(")"):
            depth = 0
            wraps_whole = True
            in_quote: str | None = None
            for idx, ch in enumerate(stripped):
                if in_quote is not None:
                    if ch == in_quote:
                        in_quote = None
                    continue
                if ch in ('"', "'"):
                    in_quote = ch
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0 and idx < len(stripped) - 1:
                        wraps_whole = False
                        break
            if wraps_whole and depth == 0:
                stripped = stripped[1:-1].strip()
            else:
                break
        return stripped

    @staticmethod
    def _is_valid_condition_operand(raw_operand: str) -> bool:
        tok = raw_operand.strip()
        if not tok:
            return False
        if (tok.startswith('"') and tok.endswith('"') and len(tok) >= 2) or (
            tok.startswith("'") and tok.endswith("'") and len(tok) >= 2
        ):
            return True
        if re.match(r"^[+-]?\d+(?:\.\d+)?$", tok):
            return True
        if tok.upper() in ("ZERO", "ZEROS", "ZEROES", "SPACE", "SPACES"):
            return True
        # Single COBOL identifier or array subscript expression e.g. WS-ITEM-CODE (WS-TBL-IDX)
        if re.match(r"^[A-Za-z][A-Za-z0-9-]*(?:\s*\([^()]+\))?$", tok):
            return True
        # Arithmetic operand expression: require an arithmetic operator and valid non-stray tokens
        if any(op in tok for op in ("+", "-", "*", "/")):
            remainder = re.sub(
                r"'(?:[^']*)'|\"(?:[^\"]*)\"|\*\*|[+\-*/()]|\d+(?:\.\d+)?|[A-Za-z][A-Za-z0-9-]*",
                "",
                tok,
            )
            return not remainder.strip()
        return False

    @staticmethod
    def _split_boolean_condition(text: str) -> list[str]:
        parts: list[str] = []
        buf: list[str] = []
        in_quote: str | None = None
        paren_depth = 0
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if in_quote is not None:
                buf.append(ch)
                if ch == in_quote:
                    in_quote = None
                i += 1
                continue
            if ch in ('"', "'"):
                in_quote = ch
                buf.append(ch)
                i += 1
                continue
            if ch == "(":
                paren_depth += 1
                buf.append(ch)
                i += 1
                continue
            if ch == ")":
                paren_depth = max(0, paren_depth - 1)
                buf.append(ch)
                i += 1
                continue
            if paren_depth == 0:
                m = re.match(r"\b(AND|OR)\b", text[i:], re.IGNORECASE)
                if m and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] in ("-", "_"))):
                    parts.append("".join(buf).strip())
                    parts.append(m.group(1).upper())
                    buf = []
                    i += len(m.group(0))
                    continue
            buf.append(ch)
            i += 1
        parts.append("".join(buf).strip())
        return parts

    def _translate_condition_with_diagnostics(
        self,
        raw: str | None,
        var_by_name: dict[str, MigrationVariableIR],
        mapping_by_name: dict[str, TypeMappingRecord],
        cond88_by_name: dict[str, str],
    ) -> tuple[str, list[str]]:
        if raw is None or not raw.strip():
            reason = "Empty or missing COBOL condition."
            return self._unsupported_condition_call(reason), [reason]

        text = self._strip_outer_parens(raw.strip())
        if not text:
            reason = "Empty or missing COBOL condition."
            return self._unsupported_condition_call(reason), [reason]

        # Normalize multi-word COBOL comparison phrases (longest / compound phrases first!)
        text = re.sub(r"\b(?:IS\s+)?GREATER\s+THAN\s+OR\s+EQUAL\s+TO\b", ">=", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:IS\s+)?LESS\s+THAN\s+OR\s+EQUAL\s+TO\b", "<=", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:IS\s+)?NOT\s+EQUAL\s+TO\b", "<>", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:IS\s+)?EQUAL\s+TO\b", "=", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:IS\s+)?GREATER\s+THAN\b", ">", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:IS\s+)?LESS\s+THAN\b", "<", text, flags=re.IGNORECASE)
        text = re.sub(r"\bNOT\s*=\b", "<>", text, flags=re.IGNORECASE)

        # Split top-level compound boolean conditions on AND / OR
        parts = self._split_boolean_condition(text)
        if len(parts) > 1:
            rebuilt: list[str] = []
            diags: list[str] = []
            for idx, p in enumerate(parts):
                if idx % 2 == 1:
                    rebuilt.append("&&" if p == "AND" else "||")
                else:
                    if not p:
                        reason = f"Malformed compound COBOL condition '{text}' (missing operand)."
                        diags.append(reason)
                        rebuilt.append(f"({self._unsupported_condition_call(reason)})")
                    else:
                        sub_expr, sub_diags = self._translate_condition_with_diagnostics(
                            p, var_by_name, mapping_by_name, cond88_by_name
                        )
                        diags.extend(sub_diags)
                        rebuilt.append(f"({sub_expr})")
            return " ".join(rebuilt), diags

        if text.upper().startswith("NOT "):
            inner_raw = text[4:].strip()
            if not inner_raw:
                reason = f"Malformed negated COBOL condition '{text}'."
                return self._unsupported_condition_call(reason), [reason]
            inner_expr, inner_diags = self._translate_condition_with_diagnostics(
                inner_raw, var_by_name, mapping_by_name, cond88_by_name
            )
            return f"!({inner_expr})", inner_diags

        # Level-88 condition name predicate
        up_single = text.upper()
        if up_single in cond88_by_name:
            return f"state.is{cond88_by_name[up_single]}()", []

        # Binary comparison
        comp_match = re.match(r"^(.*?)\s*(>=|<=|<>|=|>|<)\s*(.*?)$", text)
        if comp_match:
            lhs_raw, op, rhs_raw = comp_match.group(1).strip(), comp_match.group(2), comp_match.group(3).strip()
            if self._is_valid_condition_operand(lhs_raw) and self._is_valid_condition_operand(rhs_raw):
                lhs_up = lhs_raw.upper()
                lhs_map = mapping_by_name.get(lhs_up)
                is_str = (
                    (lhs_map and lhs_map.target_java_type == "String")
                    or rhs_raw.startswith(('"', "'"))
                    or rhs_raw.upper() in ("SPACE", "SPACES")
                )

                if is_str:
                    l_expr = self._translate_value_expr(lhs_raw, var_by_name, mapping_by_name, as_decimal=False)
                    r_expr = self._translate_value_expr(rhs_raw, var_by_name, mapping_by_name, as_decimal=False)
                    eq_call = f"CobolString.equalsFixed(String.valueOf({l_expr}), String.valueOf({r_expr}))"
                    return (f"!{eq_call}" if op == "<>" else eq_call), []

                l_dec = self._translate_value_expr(lhs_raw, var_by_name, mapping_by_name, as_decimal=True)
                r_dec = self._translate_value_expr(rhs_raw, var_by_name, mapping_by_name, as_decimal=True)
                java_op = "==" if op == "=" else ("!=" if op == "<>" else op)
                return f"CobolDecimal.toDecimal({l_dec}).compareTo(CobolDecimal.toDecimal({r_dec})) {java_op} 0", []

        reason = f"Unrecognized COBOL condition '{text}'."
        return self._unsupported_condition_call(reason), [reason]

    def _translate_condition(
        self,
        raw: str | None,
        var_by_name: dict[str, MigrationVariableIR],
        mapping_by_name: dict[str, TypeMappingRecord],
        cond88_by_name: dict[str, str],
    ) -> str:
        expr, _ = self._translate_condition_with_diagnostics(raw, var_by_name, mapping_by_name, cond88_by_name)
        return expr

    def _emit_statement(
        self,
        *,
        stmt: StatementIR,
        indent: str,
        var_by_name: dict[str, MigrationVariableIR],
        mapping_by_name: dict[str, TypeMappingRecord],
        cond88_by_name: dict[str, str],
        para_method_map: dict[str, str],
        para_order: list[str],
        unsupported_records: list[dict[str, Any]] | None = None,
    ) -> tuple[list[str], list[str], int, str]:
        lines: list[str] = []
        warnings: list[str] = []
        unsupported = 0
        method_tag = "DETERMINISTIC"
        st_type = stmt.statement_type
        span_comment = f"{indent}// COBOL {stmt.verb} ({stmt.source_span.file}:{stmt.source_span.start_line})"

        def _record_condition_diagnostics(cond_diags: list[str]) -> None:
            nonlocal unsupported, method_tag
            if not cond_diags:
                return
            method_tag = "UNSUPPORTED_STUB"
            for diag in cond_diags:
                unsupported += 1
                msg = f"Unsupported condition in {st_type} at {stmt.source_span.file}:{stmt.source_span.start_line}: {diag}"
                warnings.append(msg)
                lines.append(f"{indent}// LEGACYX_REVIEW_REQUIRED: {diag}")
                if unsupported_records is not None:
                    unsupported_records.append(
                        {
                            "statement_id": stmt.id,
                            "verb": stmt.verb,
                            "category": "UNSUPPORTED_CONDITION",
                            "note": diag,
                            "file": stmt.source_span.file,
                            "line": stmt.source_span.start_line,
                        }
                    )

        def _emit_child(child: StatementIR, child_indent: str) -> None:
            nonlocal unsupported, method_tag
            sub_l, sub_w, sub_u, sub_m = self._emit_statement(
                stmt=child,
                indent=child_indent,
                var_by_name=var_by_name,
                mapping_by_name=mapping_by_name,
                cond88_by_name=cond88_by_name,
                para_method_map=para_method_map,
                para_order=para_order,
                unsupported_records=unsupported_records,
            )
            lines.extend(sub_l)
            warnings.extend(sub_w)
            unsupported += sub_u
            if sub_m == "UNSUPPORTED_STUB":
                method_tag = "UNSUPPORTED_STUB"

        if stmt.support_status == SupportClassification.UNSUPPORTED:
            unsupported += 1
            msg = (stmt.support_note or f"{stmt.verb} is unsupported").replace('"', '\\"')
            warnings.append(f"Unsupported construct {stmt.verb} at {stmt.source_span.file}:{stmt.source_span.start_line}")
            return (
                [
                    span_comment,
                    f'{indent}// LEGACYX_UNSUPPORTED: {msg}',
                    f'{indent}throw new UnsupportedOperationException("LEGACYX_UNSUPPORTED: {stmt.verb} at {stmt.source_span.file}:{stmt.source_span.start_line}");',
                ],
                warnings,
                unsupported,
                "UNSUPPORTED_STUB",
            )

        if st_type == "MOVE":
            lines.append(span_comment)
            src_raw = stmt.expressions[0].raw_text if stmt.expressions else "0"
            for tgt in stmt.targets:
                m = mapping_by_name.get(tgt.upper())
                is_dec = bool(m and m.target_java_type == "BigDecimal")
                val_expr = self._translate_value_expr(src_raw, var_by_name, mapping_by_name, as_decimal=is_dec)
                lines.append(f"{indent}{self._emit_assign(tgt, val_expr, False, var_by_name, mapping_by_name)}")
            return lines, warnings, unsupported, method_tag

        if st_type == "COMPUTE":
            lines.append(span_comment)
            expr_raw = stmt.expressions[0].raw_text if stmt.expressions else "0"
            val_expr = self._translate_arithmetic_expr(expr_raw, var_by_name, mapping_by_name)
            err_flag = f"sizeErr_{stmt.id.replace('-', '_')}" if stmt.on_size_error else None
            if err_flag:
                lines.append(f"{indent}boolean[] {err_flag} = new boolean[]{{false}};")
            for tgt in stmt.targets:
                lines.append(
                    f"{indent}{self._emit_assign(tgt, val_expr, stmt.rounded, var_by_name, mapping_by_name, err_flag)}"
                )
            if err_flag:
                lines.append(f"{indent}if ({err_flag}[0]) {{")
                for es in stmt.on_size_error:
                    sub_l, sub_w, sub_u, _ = self._emit_statement(
                        stmt=es, indent=indent + "    ", var_by_name=var_by_name,
                        mapping_by_name=mapping_by_name, cond88_by_name=cond88_by_name,
                        para_method_map=para_method_map, para_order=para_order,
                    )
                    lines.extend(sub_l)
                    warnings.extend(sub_w)
                    unsupported += sub_u
                lines.append(f"{indent}}}")
            return lines, warnings, unsupported, method_tag

        if st_type in ("ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"):
            lines.append(span_comment)
            spec = stmt.operands_spec or {}
            form = spec.get("form", "RAW")
            err_flag = f"sizeErr_{stmt.id.replace('-', '_')}" if stmt.on_size_error else None
            if err_flag:
                lines.append(f"{indent}boolean[] {err_flag} = new boolean[]{{false}};")

            if st_type == "ADD" and form == "TO":
                terms = [self._translate_value_expr(x, var_by_name, mapping_by_name, as_decimal=True) for x in spec.get("from", [])]
                sum_expr = "BigDecimal.ZERO"
                for t in terms:
                    sum_expr = f"({sum_expr}).add({t}, CobolDecimal.INTERMEDIATE_MC)"
                for tgt in spec.get("to", []):
                    t_dec = self._translate_value_expr(tgt, var_by_name, mapping_by_name, as_decimal=True)
                    lines.append(f"{indent}{self._emit_assign(tgt, f'({t_dec}).add({sum_expr}, CobolDecimal.INTERMEDIATE_MC)', stmt.rounded, var_by_name, mapping_by_name, err_flag)}")
            elif st_type == "ADD" and form == "GIVING":
                terms = [*spec.get("from", []), *spec.get("to", [])]
                sum_expr = "BigDecimal.ZERO"
                for x in terms:
                    t = self._translate_value_expr(x, var_by_name, mapping_by_name, as_decimal=True)
                    sum_expr = f"({sum_expr}).add({t}, CobolDecimal.INTERMEDIATE_MC)"
                for tgt in spec.get("giving", []):
                    lines.append(f"{indent}{self._emit_assign(tgt, sum_expr, stmt.rounded, var_by_name, mapping_by_name, err_flag)}")
            elif st_type == "SUBTRACT" and form == "FROM":
                subs = [self._translate_value_expr(x, var_by_name, mapping_by_name, as_decimal=True) for x in spec.get("subtrahends", [])]
                sub_sum = "BigDecimal.ZERO"
                for s in subs:
                    sub_sum = f"({sub_sum}).add({s}, CobolDecimal.INTERMEDIATE_MC)"
                for tgt in spec.get("minuends", []):
                    m_dec = self._translate_value_expr(tgt, var_by_name, mapping_by_name, as_decimal=True)
                    lines.append(f"{indent}{self._emit_assign(tgt, f'({m_dec}).subtract({sub_sum}, CobolDecimal.INTERMEDIATE_MC)', stmt.rounded, var_by_name, mapping_by_name, err_flag)}")
            elif st_type == "SUBTRACT" and form == "GIVING":
                subs = [self._translate_value_expr(x, var_by_name, mapping_by_name, as_decimal=True) for x in spec.get("subtrahends", [])]
                sub_sum = "BigDecimal.ZERO"
                for s in subs:
                    sub_sum = f"({sub_sum}).add({s}, CobolDecimal.INTERMEDIATE_MC)"
                minuend = self._translate_value_expr(spec.get("minuend", "0"), var_by_name, mapping_by_name, as_decimal=True)
                diff = f"({minuend}).subtract({sub_sum}, CobolDecimal.INTERMEDIATE_MC)"
                for tgt in spec.get("giving", []):
                    lines.append(f"{indent}{self._emit_assign(tgt, diff, stmt.rounded, var_by_name, mapping_by_name, err_flag)}")
            elif st_type == "MULTIPLY" and form == "IN_PLACE":
                lhs = self._translate_value_expr(spec.get("lhs", "1"), var_by_name, mapping_by_name, as_decimal=True)
                for tgt in spec.get("operands", []):
                    t_dec = self._translate_value_expr(tgt, var_by_name, mapping_by_name, as_decimal=True)
                    lines.append(f"{indent}{self._emit_assign(tgt, f'({t_dec}).multiply({lhs}, CobolDecimal.INTERMEDIATE_MC)', stmt.rounded, var_by_name, mapping_by_name, err_flag)}")
            elif st_type == "MULTIPLY" and form == "GIVING":
                lhs = self._translate_value_expr(spec.get("lhs", "1"), var_by_name, mapping_by_name, as_decimal=True)
                rhs = self._translate_value_expr(spec.get("rhs", "1"), var_by_name, mapping_by_name, as_decimal=True)
                prod = f"({lhs}).multiply({rhs}, CobolDecimal.INTERMEDIATE_MC)"
                for tgt in spec.get("giving", []):
                    lines.append(f"{indent}{self._emit_assign(tgt, prod, stmt.rounded, var_by_name, mapping_by_name, err_flag)}")
            elif st_type == "DIVIDE" and form in ("INTO_GIVING", "BY_GIVING", "INTO"):
                divisor = self._translate_value_expr(spec.get("divisor", "1"), var_by_name, mapping_by_name, as_decimal=True)
                if form == "INTO":
                    for tgt in spec.get("targets", []):
                        dividend = self._translate_value_expr(tgt, var_by_name, mapping_by_name, as_decimal=True)
                        lines.append(f"{indent}{self._emit_assign(tgt, f'({dividend}).divide({divisor}, CobolDecimal.INTERMEDIATE_MC)', stmt.rounded, var_by_name, mapping_by_name, err_flag)}")
                else:
                    dividend = self._translate_value_expr(spec.get("dividend", "0"), var_by_name, mapping_by_name, as_decimal=True)
                    quot = f"({dividend}).divide({divisor}, CobolDecimal.INTERMEDIATE_MC)"
                    for tgt in spec.get("giving", []):
                        lines.append(f"{indent}{self._emit_assign(tgt, quot, stmt.rounded, var_by_name, mapping_by_name, err_flag)}")
                    if spec.get("remainder"):
                        rem_tgt = spec["remainder"]
                        rem_expr = f"({dividend}).remainder({divisor}, CobolDecimal.INTERMEDIATE_MC)"
                        lines.append(f"{indent}{self._emit_assign(rem_tgt, rem_expr, False, var_by_name, mapping_by_name, err_flag)}")
            else:
                warnings.append(f"Arithmetic form '{form}' in {st_type} requires review at {stmt.source_span.file}:{stmt.source_span.start_line}.")
                lines.append(f'{indent}throw new UnsupportedOperationException("LEGACYX_REVIEW: {st_type} form {form}");')
                unsupported += 1
                method_tag = "UNSUPPORTED_STUB"

            if err_flag:
                lines.append(f"{indent}if ({err_flag}[0]) {{")
                for es in stmt.on_size_error:
                    sub_l, sub_w, sub_u, _ = self._emit_statement(
                        stmt=es, indent=indent + "    ", var_by_name=var_by_name,
                        mapping_by_name=mapping_by_name, cond88_by_name=cond88_by_name,
                        para_method_map=para_method_map, para_order=para_order,
                    )
                    lines.extend(sub_l)
                    warnings.extend(sub_w)
                    unsupported += sub_u
                lines.append(f"{indent}}}")
            return lines, warnings, unsupported, method_tag

        if st_type == "IF":
            cond_txt = stmt.condition.raw_text if stmt.condition else None
            j_cond, cond_diags = self._translate_condition_with_diagnostics(
                cond_txt, var_by_name, mapping_by_name, cond88_by_name
            )
            lines.append(span_comment)
            _record_condition_diagnostics(cond_diags)
            lines.append(f"{indent}if ({j_cond}) {{")
            then_br = next((b for b in stmt.branches if b.kind == "THEN"), None)
            else_br = next((b for b in stmt.branches if b.kind == "ELSE"), None)
            for child in (then_br.statements if then_br else stmt.children):
                _emit_child(child, indent + "    ")
            if else_br is not None:
                lines.append(f"{indent}}} else {{")
                for child in else_br.statements:
                    _emit_child(child, indent + "    ")
            lines.append(f"{indent}}}")
            return lines, warnings, unsupported, method_tag

        if st_type == "EVALUATE":
            lines.append(span_comment)
            subj = stmt.expressions[0].raw_text if stmt.expressions else "TRUE"
            first = True
            for br in stmt.branches:
                if br.kind == "WHEN_OTHER":
                    lines.append(f"{indent}}} else {{")
                else:
                    if br.condition is None or not br.condition.raw_text.strip():
                        cond_expr, cond_diags = self._translate_condition_with_diagnostics(
                            None, var_by_name, mapping_by_name, cond88_by_name
                        )
                    else:
                        when_clean = re.sub(r"^WHEN\s+", "", br.condition.raw_text, flags=re.IGNORECASE).strip()
                        if subj.upper() == "TRUE":
                            cond_expr, cond_diags = self._translate_condition_with_diagnostics(
                                when_clean, var_by_name, mapping_by_name, cond88_by_name
                            )
                        else:
                            cond_expr, cond_diags = self._translate_condition_with_diagnostics(
                                f"{subj} = {when_clean}", var_by_name, mapping_by_name, cond88_by_name
                            )
                    _record_condition_diagnostics(cond_diags)
                    kw = "if" if first else "} else if"
                    lines.append(f"{indent}{kw} ({cond_expr}) {{")
                    first = False
                for child in br.statements:
                    _emit_child(child, indent + "    ")
            if not first or any(b.kind == "WHEN_OTHER" for b in stmt.branches):
                lines.append(f"{indent}}}")
            return lines, warnings, unsupported, method_tag

        if st_type == "PERFORM":
            lines.append(span_comment)
            loop = stmt.loop_spec or {}
            lkind = loop.get("loop_kind")
            body_calls: list[str] = []
            until_cond_cached: str | None = None

            if stmt.perform_targets:
                if len(stmt.perform_targets) == 2 and stmt.perform_targets[0] in para_order and stmt.perform_targets[1] in para_order:
                    i0 = para_order.index(stmt.perform_targets[0])
                    i1 = para_order.index(stmt.perform_targets[1])
                    for pname in para_order[i0 : i1 + 1]:
                        body_calls.append(f"{indent}    {para_method_map[pname]}();")
                else:
                    for pname in stmt.perform_targets:
                        mname = para_method_map.get(pname, to_camel_case(pname))
                        body_calls.append(f"{indent}    {mname}();")

            if lkind == "TIMES":
                cnt_raw = str(loop.get("count", "1"))
                cnt_expr = self._translate_value_expr(cnt_raw, var_by_name, mapping_by_name, as_decimal=False)
                lines.append(f"{indent}for (int _i = 0; _i < CobolDecimal.toDecimal({cnt_expr}).intValue(); _i++) {{")
            elif lkind == "UNTIL":
                until_raw = loop.get("until")
                until_cond, cond_diags = self._translate_condition_with_diagnostics(
                    str(until_raw) if until_raw is not None else None,
                    var_by_name,
                    mapping_by_name,
                    cond88_by_name,
                )
                until_cond_cached = until_cond
                _record_condition_diagnostics(cond_diags)
                if loop.get("test_after"):
                    lines.append(f"{indent}do {{")
                else:
                    lines.append(f"{indent}while (!({until_cond})) {{")
            elif lkind == "VARYING":
                vname = str(loop.get("var", "IDX"))
                vfrom = self._translate_value_expr(str(loop.get("from", "1")), var_by_name, mapping_by_name, as_decimal=False)
                vby = self._translate_value_expr(str(loop.get("by", "1")), var_by_name, mapping_by_name, as_decimal=False)
                until_raw = loop.get("until")
                vuntil, cond_diags = self._translate_condition_with_diagnostics(
                    str(until_raw) if until_raw is not None else None,
                    var_by_name,
                    mapping_by_name,
                    cond88_by_name,
                )
                _record_condition_diagnostics(cond_diags)
                lines.append(f"{indent}{self._emit_assign(vname, vfrom, False, var_by_name, mapping_by_name)}")
                lines.append(f"{indent}while (!({vuntil})) {{")
            elif not stmt.loop_spec and stmt.perform_targets:
                for bc in body_calls:
                    lines.append(bc.lstrip()[:0] + indent + bc.strip())
                return lines, warnings, unsupported, method_tag

            for bc in body_calls:
                lines.append(bc)
            for child in stmt.children:
                _emit_child(child, indent + "    ")

            if lkind == "VARYING":
                vname = str(loop.get("var", "IDX"))
                vby = self._translate_value_expr(str(loop.get("by", "1")), var_by_name, mapping_by_name, as_decimal=False)
                v_curr = self._java_var(vname, var_by_name)
                lines.append(f"{indent}    {self._emit_assign(vname, f'({v_curr}) + ({vby})', False, var_by_name, mapping_by_name)}")
                lines.append(f"{indent}}}")
            elif lkind == "UNTIL" and loop.get("test_after"):
                lines.append(f"{indent}}} while (!({until_cond_cached}));")
            elif lkind in ("TIMES", "UNTIL"):
                lines.append(f"{indent}}}")
            return lines, warnings, unsupported, method_tag

        if st_type == "DISPLAY":
            lines.append(span_comment)
            ops = (stmt.operands_spec or {}).get("operands", [])
            if ops:
                joined = " + ".join(
                    self._translate_value_expr(op, var_by_name, mapping_by_name, as_decimal=False)
                    for op in ops
                )
            else:
                joined = '""'
            lines.append(f"{indent}displayOutput.add(String.valueOf({joined}));")
            return lines, warnings, unsupported, method_tag

        if st_type in ("STOP_RUN", "GOBACK"):
            return [span_comment, f"{indent}stopRequested = true;", f"{indent}return;"], warnings, unsupported, method_tag

        if st_type in ("EXIT", "CONTINUE"):
            return [span_comment, f"{indent}// {st_type}"], warnings, unsupported, method_tag

        # Partial / File / Call / Unsupported constructs — never generate fake silent empty blocks
        unsupported += 1
        note = (stmt.support_note or f"{stmt.verb} requires adapter implementation or human review").replace('"', '\\"')
        warnings.append(f"Partial/unmigrated construct {stmt.verb} at {stmt.source_span.file}:{stmt.source_span.start_line}: {note}")
        return (
            [
                span_comment,
                f"{indent}// LEGACYX_REVIEW_REQUIRED: {note}",
                f'{indent}throw new UnsupportedOperationException("LEGACYX_UNSUPPORTED: {stmt.verb} at {stmt.source_span.file}:{stmt.source_span.start_line}");',
            ],
            warnings,
            unsupported,
            "UNSUPPORTED_STUB",
        )

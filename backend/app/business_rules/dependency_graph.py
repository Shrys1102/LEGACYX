"""Business Rule Dependency Graph builder linking variables, rules, and procedures."""

from __future__ import annotations

from app.business_rules.schemas import (
    BusinessRuleSchema,
    RuleDependencyEdge,
    RuleDependencyGraph,
    RuleDependencyNode,
)


def build_rule_dependency_graph(rules: list[BusinessRuleSchema]) -> RuleDependencyGraph:
    """Build an API-ready directed graph of variable -> rule -> derived variable -> rule -> procedure."""
    nodes: dict[str, RuleDependencyNode] = {}
    edges: dict[str, RuleDependencyEdge] = {}

    def _add_node(node: RuleDependencyNode) -> None:
        if node.id not in nodes:
            nodes[node.id] = node

    def _add_edge(edge: RuleDependencyEdge) -> None:
        if edge.id not in edges:
            edges[edge.id] = edge

    # Track which rules produce each variable so downstream consumers get RULE_DEPENDS_ON_RULE edges
    producers_by_var: dict[str, list[BusinessRuleSchema]] = {}
    for rule in rules:
        for out_var in rule.output_variables:
            producers_by_var.setdefault(out_var.name, []).append(rule)

    edge_seq = 0
    for rule in rules:
        rule_node_id = f"RULE:{rule.rule_code}"
        _add_node(
            RuleDependencyNode(
                id=rule_node_id,
                label=f"{rule.rule_code}: {rule.rule_name}",
                node_type="RULE",
                rule_id=str(rule.rule_id),
                program_id=rule.program_id,
                source_references=rule.source_references,
            )
        )

        # Procedure nodes
        for dep in rule.dependencies:
            if dep.startswith("PARA:"):
                proc_id = f"PROC:{rule.program_id}:{dep[5:]}"
                _add_node(
                    RuleDependencyNode(
                        id=proc_id,
                        label=dep[5:],
                        node_type="PROCEDURE",
                        program_id=rule.program_id,
                        source_references=rule.source_references,
                    )
                )
                edge_seq += 1
                _add_edge(
                    RuleDependencyEdge(
                        id=f"REDGE-{edge_seq:04d}",
                        source=proc_id,
                        target=rule_node_id,
                        relationship_type="RULE_IN_PROCEDURE",
                        rule_id=str(rule.rule_id),
                        source_references=rule.source_references,
                    )
                )

        # Input variable -> Rule edges + producer Rule -> consumer Rule edges
        cond_var_names = {ident for cond in rule.conditions for ident in cond.identifiers}
        for in_var in rule.input_variables:
            var_node_id = f"VAR:{rule.program_id}:{in_var.name}"
            _add_node(
                RuleDependencyNode(
                    id=var_node_id,
                    label=in_var.name,
                    node_type="VARIABLE",
                    program_id=rule.program_id,
                    source_references=[in_var.declaration_span] if in_var.declaration_span else [],
                )
            )
            rel_type = "CONDITIONAL_DEPENDENCY" if in_var.name in cond_var_names else "INPUT_TO_RULE"
            edge_seq += 1
            _add_edge(
                RuleDependencyEdge(
                    id=f"REDGE-{edge_seq:04d}",
                    source=var_node_id,
                    target=rule_node_id,
                    relationship_type=rel_type,
                    rule_id=str(rule.rule_id),
                    source_references=rule.source_references,
                )
            )

            for producer in producers_by_var.get(in_var.name, []):
                if producer.rule_id == rule.rule_id:
                    continue
                edge_seq += 1
                _add_edge(
                    RuleDependencyEdge(
                        id=f"REDGE-{edge_seq:04d}",
                        source=f"RULE:{producer.rule_code}",
                        target=rule_node_id,
                        relationship_type="RULE_DEPENDS_ON_RULE",
                        rule_id=str(rule.rule_id),
                        source_references=rule.source_references,
                    )
                )

        # Rule -> Derived/Output variable edges
        for out_var in rule.output_variables:
            out_node_id = f"VAR:{rule.program_id}:{out_var.name}"
            _add_node(
                RuleDependencyNode(
                    id=out_node_id,
                    label=out_var.name,
                    node_type="OUTPUT",
                    program_id=rule.program_id,
                    source_references=[out_var.declaration_span] if out_var.declaration_span else [],
                )
            )
            edge_seq += 1
            _add_edge(
                RuleDependencyEdge(
                    id=f"REDGE-{edge_seq:04d}",
                    source=rule_node_id,
                    target=out_node_id,
                    relationship_type="DERIVED_BY_RULE",
                    rule_id=str(rule.rule_id),
                    source_references=rule.source_references,
                )
            )

    return RuleDependencyGraph(nodes=list(nodes.values()), edges=list(edges.values()))

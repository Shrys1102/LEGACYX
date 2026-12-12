import { StatusBadge, type BadgeVariant } from "./StatusBadge";

const ORDERED_LIFECYCLE_STATES = [
  "GENERATED",
  "VALIDATED",
  "COMPILED",
  "VERIFIED",
  "APPROVED",
  "REQUIRES_REVIEW",
  "REJECTED",
  "NOT_VERIFIED",
  "TOOLING_UNAVAILABLE",
] as const;

function variantForState(state: string, active: boolean): BadgeVariant {
  if (!active) return "neutral";
  if (state === "VERIFIED" || state === "APPROVED" || state === "COMPILED") return "success";
  if (state === "REJECTED") return "danger";
  if (state === "NOT_VERIFIED" || state === "TOOLING_UNAVAILABLE" || state === "REQUIRES_REVIEW") {
    return "warning";
  }
  return "info";
}

interface LifecycleStateStripProps {
  activeStates: string[];
  compact?: boolean;
}

export function LifecycleStateStrip({ activeStates, compact = false }: LifecycleStateStripProps) {
  const activeSet = new Set(activeStates);
  const items = compact
    ? ORDERED_LIFECYCLE_STATES.filter((st) => activeSet.has(st))
    : ORDERED_LIFECYCLE_STATES;

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {(items.length > 0 ? items : ["NOT_VERIFIED"]).map((st) => {
        const active = activeSet.has(st);
        return (
          <div key={st} className={active ? "opacity-100" : "opacity-40"}>
            <StatusBadge label={st} variant={variantForState(st, active)} dot={active} />
          </div>
        );
      })}
    </div>
  );
}

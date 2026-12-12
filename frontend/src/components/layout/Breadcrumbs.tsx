import { Link, useLocation } from "react-router-dom";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "../ui/breadcrumb";
import { ROUTE_TITLES } from "./navigation";

/** Top workspace breadcrumb trail backed by shadcn Breadcrumb primitives. */
export function Breadcrumbs() {
  const { pathname } = useLocation();
  const title = ROUTE_TITLES[pathname] ?? "Workspace";

  return (
    <Breadcrumb aria-label="Breadcrumb" className="min-w-0">
      <BreadcrumbList className="flex-nowrap">
        <BreadcrumbItem className="shrink-0">
          <BreadcrumbLink
            asChild
            className="font-mono text-[11px] font-semibold tracking-[0.06em] text-ink-muted"
          >
            <Link to="/">LEGACYX</Link>
          </BreadcrumbLink>
        </BreadcrumbItem>
        <BreadcrumbSeparator className="shrink-0" />
        <BreadcrumbItem className="min-w-0">
          <BreadcrumbPage className="truncate">{title}</BreadcrumbPage>
        </BreadcrumbItem>
      </BreadcrumbList>
    </Breadcrumb>
  );
}

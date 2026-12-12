export function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 28 28"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect
        x="1"
        y="1"
        width="26"
        height="26"
        rx="5"
        className="fill-surface-elevated stroke-border-strong"
        strokeWidth="1.25"
      />
      <path
        d="M9.5 8.25H7.25C6.83579 8.25 6.5 8.58579 6.5 9V19C6.5 19.4142 6.83579 19.75 7.25 19.75H9.5"
        className="stroke-ink-secondary"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M12.25 10L16.75 14L12.25 18"
        className="stroke-accent"
        strokeWidth="1.85"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <rect x="19" y="12.5" width="3" height="3" rx="0.75" className="fill-verified" />
    </svg>
  );
}

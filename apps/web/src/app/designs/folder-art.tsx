export function FolderArt({ index }: { index: number }) {
  return (
    <svg
      viewBox="0 0 144 108"
      className="st-art"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinejoin="round"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <ellipse
        cx="76"
        cy="92"
        rx="50"
        ry="8"
        fill="currentColor"
        stroke="none"
        opacity=".13"
      />
      {index === 0 ? (
        <g>
          <path fill="var(--shadow)" d="m24 73 60-15 39 18-61 19-38-12Z" />
          <path fill="var(--bright)" d="m24 73 60-15 39 18-61 14Z" />
          <path d="m66 64 20-4-1 11-20 5Z" fill="var(--shadow)" />
          <path d="m29 16 67-9 19 8-1 45-69 13-16-11Z" fill="var(--medium)" />
          <path d="M29 16 96 7l19 8-70 10Z" fill="var(--bright)" />
          <path d="m45 25 70-10-1 45-69 13Z" fill="var(--light)" />
          <path d="m51 30 58-9-1 32-57 10Z" fill="currentColor" />
          <path
            d="m59 37 6 4-6 6m10-1 12-2"
            stroke="var(--bright)"
            strokeWidth="2.8"
          />
          <path d="m56 84 36-8 13 6-36 9Z" fill="var(--light)" />
          <path d="m65 84 26-6m-20 9 26-6M35 33v12m4-10v12m62 12 5-1" />
        </g>
      ) : index === 1 ? (
        <g>
          {[60, 39, 18].map((y, i) => (
            <g key={y} transform={"translate(0 " + y + ")"}>
              <path d="M35 5v20c0 16 74 16 74 0V5Z" fill="var(--medium)" />
              <path
                d="M84 16v20l14-3V13Z"
                fill="var(--shadow)"
                opacity=".5"
                stroke="none"
              />
              <ellipse cx="72" cy="5" rx="37" ry="12" fill="var(--bright)" />
              {i === 2 && (
                <ellipse cx="72" cy="5" rx="25" ry="6.5" fill="var(--light)" />
              )}
              <path d="M44 19v5m5-3v5m5-3v5" strokeWidth="2.5" />
              <circle cx="96" cy="22" r="2.6" fill="var(--bright)" />
            </g>
          ))}
        </g>
      ) : (
        <g>
          <circle cx="71" cy="52" r="40" fill="var(--light)" />
          <g transform="rotate(-24 71 52)">
            <ellipse cx="71" cy="52" rx="23" ry="40" />
            <path d="M71 12v80M31 52h80M37 31q34 12 68 0M37 73q34-12 68 0" />
          </g>
          <path
            d="M35 37C-35 111 168 41 115 28"
            strokeWidth="5"
            stroke="var(--medium)"
          />
          <path d="M35 37C-35 111 168 41 115 28" strokeWidth="2" />
          <circle cx="29" cy="68" r="7" fill="var(--shadow)" />
          <circle cx="108" cy="49" r="6" fill="var(--bright)" />
          <circle cx="58" cy="14" r="5" fill="var(--medium)" />
        </g>
      )}
      <path d="M13 39v10m-5-5h10M121 7v14m-7-7h14M132 60v8m-4-4h8" />
    </svg>
  );
}

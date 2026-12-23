const range = (n: number) => Array.from({ length: n }, (_, i) => i);
export function Chakra({ small = false }: { small?: boolean }) {
  return (
    <svg
      className={small ? "seal" : "wheel"}
      viewBox="-320 -320 640 640"
      fill="none"
      stroke="currentColor"
      aria-hidden
    >
      {!small && (
        <g opacity=".56">
          {[226, 235, 260, 288, 314].map((r, i) => (
            <circle
              key={r}
              r={r}
              strokeWidth=".65"
              strokeDasharray={i % 2 ? "1 5" : ""}
            />
          ))}
          {range(12).map((i) => (
            <g key={i} transform={"rotate(" + i * 30 + ")"}>
              <path d="M0 220V316M-5 288H5" strokeWidth=".6" />
              <circle cy="260" r={i % 3 ? 3 : 6} fill="currentColor" />
              <path d="M0 274l4 14-4 14-4-14Z" fill="currentColor" />
            </g>
          ))}
        </g>
      )}
      <g className="rotate">
        {range(24).map((i) => (
          <g key={i} transform={"rotate(" + i * 15 + ")"}>
            <path
              d="M-26 -198 Q-5 -214 10 -248 L13 -216 26 -198Z"
              fill="currentColor"
              fillOpacity=".78"
              strokeWidth="1.6"
            />
            <path d="M-14 -199 L8 -233 0 -199" fill="#075387" />
            <path
              d="M0 -180 Q-2 -132 -23 -107 Q0 -125 0 -180 Q2 -132 23 -107 Q0 -125 0 -180"
              fill="currentColor"
            />
            <path
              d="M0 -168L5 -144 0 -119 -5 -144Z"
              fill="currentColor"
              fillOpacity=".32"
            />
            <circle cy="-190" r="4" fill="currentColor" />
          </g>
        ))}
        {[43, 49, 91, 97, 104, 110, 177, 182, 197, 201].map((r, i) => (
          <circle key={r} r={r} strokeWidth={i % 2 ? 1 : 3} />
        ))}
        {!small &&
          range(144).map((i) => (
            <path
              key={i}
              transform={"rotate(" + i * 2.5 + ")"}
              d="M0 -99 V-104 M0 -204 V-209 M0 -268 V-271"
            />
          ))}
        {range(12).map((i) => (
          <g key={i} transform={"rotate(" + i * 30 + ")"}>
            <path
              d="M0 -92 Q44 -57 0 -26 Q-44 -57 0 -92Z"
              strokeWidth="2"
              fill="currentColor"
              fillOpacity=".14"
            />
            <path d="M0 -87 L8 -60 0 -34 -8 -60Z" fill="currentColor" />
          </g>
        ))}
        <circle r="26" strokeWidth="6" />
        <circle r="14" fill="currentColor" />
      </g>
    </svg>
  );
}
export function Brand() {
  return (
    <span className="brand">
      <Chakra small />
      KAALCHAKRA
    </span>
  );
}
export function Sky() {
  return (
    <svg className="sky" width="100%" height="100%" aria-hidden>
      {range(650).map((i) => (
        <circle
          key={i}
          cx={(Math.sin(i * 427) * 0.5 + 0.5) * 100 + "%"}
          cy={((i * 37.126) % 100) + "%"}
          r={i % 19 ? 0.7 : 1.5}
          fill={i % 3 ? "#aeefff" : "#639fff"}
          opacity={0.12 + (i % 6) * 0.105}
        />
      ))}
    </svg>
  );
}

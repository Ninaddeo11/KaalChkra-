import { DoorOpen, Laptop, Network, ShieldCheck } from "lucide-react";

export function Mark() {
  return <ShieldCheck className="seal" strokeWidth={1.65} aria-hidden />;
}

export function Brand() {
  return <span className="brand"><Mark />KAALCHAKRA</span>;
}

const events = [
  { Icon: DoorOpen, time: "02:13:05", title: "Badge access", detail: "C-4471  /  Door D-7" },
  { Icon: Laptop, time: "02:17:40", title: "Device joined", detail: "LT-1029  /  VLAN-30" },
  { Icon: Network, time: "02:21:30", title: "Outbound transfer", detail: "1,800 MB  /  TLS" },
];

export function Trace() {
  return (
    <svg className="trace" viewBox="0 0 540 444" role="img"
      aria-label="LAB-7 synthetic timeline. Badge access, device connection and an outbound transfer over eight minutes.">
      <defs>
        <linearGradient id="trace-panel" x2="1" y2="1">
          <stop stopColor="#103255" />
          <stop offset="1" stopColor="#07172e" />
        </linearGradient>
      </defs>
      <g fontSize="14" letterSpacing="1.5" fill="#9cbddc">
        <text x="22" y="25">LAB-7 / SYNTHETIC TRACE</text>
        <text x="520" y="25" textAnchor="end">UTC</text>
      </g>
      <g fill="none" stroke="#25628a" strokeWidth="1.3">
        <path d="M22 42H520 M22 425H520 M60 112V288L120 348H210 M434 348H484L510 322V189L476 155H405L362 112H300" />
        <path strokeDasharray="4 6" d="M148 230H108L22 144 M233 348H132L22 238 M278 112H410L520 222" />
        <path className="route" d="M60 112V144L146 230V262L232 348" stroke="#38ecff" strokeWidth="3" />
        {[ [60,288], [510,189], [108,230], [410,112], [132,348], [484,348] ].map(([x,y]) =>
          <rect key={x} x={x-5} y={y-5} width="10" height="10" fill="#0a203b" stroke="#4892bc" />)}
      </g>
      {events.map(({Icon,time,title,detail}, i) => (
        <g key={time} transform={`translate(${22+i*86} ${68+i*118})`}>
          <rect width="324" height="88" rx="10" fill="url(#trace-panel)" stroke={i===2 ? "#ff946a" : "#2886b4"} />
          <rect x="14" y="20" width="48" height="48" rx="8" fill="#071d33" stroke="#295475" />
          <Icon x={24} y={30} size={28} color={i===2 ? "#ff946a" : "#43ecff"} />
          <text x="76" y="36" fontFamily="Space Grotesk Variable, sans-serif" fontWeight="600" fontSize="18" fill="#edf8ff">{title}</text>
          <text x="76" y="61" fontSize="15" fill="#abc7e3">{detail}</text>
          <text x="310" y="35" textAnchor="end" fontSize="14" fill="#71eafa">{time}</text>
        </g>
      ))}
    </svg>
  );
}

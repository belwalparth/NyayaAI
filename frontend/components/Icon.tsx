export default function Icon({
  name = "scales",
  size = 24,
}: {
  name?: string;
  size?: number;
}) {
  const paths: Record<string, React.ReactNode> = {
    arrow: <path d="M4 12h15m-6-6 6 6-6 6" />,
    external: <><path d="M14 3h7v7m0-7L10 14" /><path d="M10 3H3v18h18v-7" /></>,
    info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v6m0-10v.5" /></>,
    home: <><path d="m2 11 10-8 10 8M5 9v12h14V9" /><path d="M10 21v-7h4v7" /></>,
    road: <><path d="m7 3-4 18m14-18 4 18M12 3v3m0 5v3m0 5v2" /></>,
    digital: <><rect x="4" y="2" width="16" height="20" rx="3" /><path d="M9 18h6m-3-12 4 3-4 3-4-3 4-3Z" /></>,
    "heart-shield": <><path d="m12 2 9 4v6c0 5-5 8-9 10-4-2-9-5-9-10V6l9-4Z" /><path d="M12 16s-5-3-5-6a2.5 2.5 0 0 1 5-1 2.5 2.5 0 0 1 5 1c0 3-5 6-5 6Z" /></>,
    scales: (
      <>
        <path d="M12 3v18M5 21h14M4 7h16M5 7l-4 7h8L5 7Zm14 0-4 7h8l-4-7Z" />
        <path d="M1 14c1 4 7 4 8 0m6 0c1 4 7 4 8 0" />
      </>
    ),
    book: (
      <>
        <path d="M12 5v16M3 3c4-1 6 0 9 2 3-2 5-3 9-2v15c-4-1-6 0-9 3-3-3-5-4-9-3V3Z" />
        <path d="M6 7h2m-2 4h2m8-4h2m-2 4h2" />
      </>
    ),
    bag: (
      <>
        <path d="M5 7h14l2 14H3L5 7Z" />
        <path d="M8 9V6a4 4 0 0 1 8 0v3" />
      </>
    ),
    chat: (
      <path d="M21 11a9 9 0 0 1-9 9H4l-3 3V11a10 10 0 0 1 20 0ZM7 10h8M7 14h5" />
    ),
    shield: (
      <>
        <path d="m12 2 9 4v6c0 5-5 8-9 10-4-2-9-5-9-10V6l9-4Z" />
        <path d="m8 12 3 3 5-6" />
      </>
    ),
    receipt: (
      <>
        <path d="M5 2h14v20l-3-2-4 2-4-2-3 2V2Z" />
        <path d="M8 7h8M8 11h8M8 15h4" />
      </>
    ),
    close: <path d="m6 6 12 12M18 6 6 18" />,
    back: <path d="m12 5-7 7 7 7M5 12h15" />,
    minimize: <path d="M5 12h14" />,
    expand: <path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5" />,
    restore: <path d="M3 8h5V3m8 0v5h5M8 21v-5H3m18 0h-5v5" />,
    plus: <path d="M12 4v16M4 12h16" />,
    send: (
      <>
        <path d="m4 4 17 8-17 8 3-8-3-8Zm3 8h14" />
      </>
    ),
    google: (
      <>
        <path d="M20 12h-8m8 0v5a9 9 0 1 1-1-11" />
      </>
    ),
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name] ?? paths.book}
    </svg>
  );
}

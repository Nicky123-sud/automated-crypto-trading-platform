/** Original line icons on a 24-unit grid, drawn in the current text colour. Decorative: always beside a name. */
const PATHS = {
  overview: "M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z",
  markets: "M4 18l5-6 4 3 7-9M15 6h5v5",
  strategies: "M12 4v5M12 9l-6 5v6M12 9l6 5v6M4 20h4M16 20h4",
  research: "M9 4h6M10 4v6l-5 9h14l-5-9V4M8 15h8",
  orders: "M5 6h14M5 12h14M5 18h9",
  positions: "M12 4l8 4-8 4-8-4zM4 12l8 4 8-4M4 16l8 4 8-4",
  performance: "M5 20V12M12 20V5M19 20v-6",
  risk: "M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z",
  capital: "M4 7h16v12H4zM4 11h16M15 15h2",
  activity: "M4 12h4l2-6 4 12 2-6h4",
  notifications: "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  health: "M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.5-7 10-7 10z",
  settings: "M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4",
  menu: "M4 6h16M4 12h16M4 18h16",
  close: "M6 6l12 12M18 6L6 18",
  collapse: "M14 6l-6 6 6 6",
  expand: "M10 6l6 6-6 6",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16v1M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.7",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={PATHS[name]} />
    </svg>
  );
}

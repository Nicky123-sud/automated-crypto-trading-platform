import base from "./playwright.config";
export default { ...base, projects: base.projects!.map((p) => ({ ...p, use: { ...p.use, video: "off" as const, launchOptions: { executablePath: "/opt/pw-browsers/chromium" } } })) };

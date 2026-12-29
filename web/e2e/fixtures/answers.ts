/**
 * Made-up API answers for the screenshot and accessibility checks (S2-15f). Everything that carries
 * a source says `simulated`, and no application code may import this file
 * (`src/fixtures-not-reachable.test.ts`). The times are fixed, so a screenshot is the same every run.
 */
import type {
  ActivityPage,
  BacktestPage,
  BacktestRun,
  Bot,
  Candles,
  CurrentSession,
  EveryHalt,
  FillPage,
  Halt,
  MarketData,
  Metrics,
  NotTrading,
  OrderPage,
  PlatformActivityPage,
  Portfolio,
  Prices,
  SystemHealth,
} from "../../src/api/client";
import type { AlertCount, AlertHistory, AlertItem, AlertsAnswer, CapitalAnswer, PositionItem, PositionsAnswer, PostingPage, RiskAnswer, SignInNotices, SignalPage, StrategyConfigs } from "../../src/api/reads";
import type { ExchangeKeyStatus, MachineAlerts, OpenInvitation, OwnSessions, PlatformAccount, PlatformUser, SecurityKey, Viewers } from "../../src/api/security";

export const STATES = ["ready", "unavailable", "stale", "halted"] as const;
export type FixtureState = (typeof STATES)[number];
export type View = "viewer" | "admin";

export const NOW = new Date("2026-01-15T12:00:00Z");
export const RUN_ID = "00000000-0000-4000-8000-000000000001";
const ACCOUNT_ID = "00000000-0000-4000-8000-00000000000a";
const T = NOW.toISOString();
const source = "simulated" as const;
const HOUR_MS = 3_600_000;

const session = (view: View): CurrentSession => ({
  context: view,
  accounts: [{ account_id: ACCOUNT_ID, display_name: "Example account", role: "account_owner" }],
  active_account_id: ACCOUNT_ID,
  admin_view_available: view === "admin",
  authenticator_changed_at: null,
  authenticator_change_is_new: false,
  password_leaked: false,
  as_of: T,
  expires_at: "2026-01-15T18:00:00.000Z",
});

function halt(state: FixtureState): Halt {
  const clear = { halted: false, level: null, reason: null, set_at: null, source };
  const account =
    state === "halted" ? { ...clear, halted: true, level: "L2", reason: "daily loss limit reached", set_at: T } : clear;
  return { account, platform: clear, as_of: T };
}

/** Made-up accounts of other people: only the platform owner's admin view may read these. */
const everyHalt = (state: FixtureState): EveryHalt => {
  const row = (scope: "platform" | "account", id: string | null, name: string | null, reason: string | null) => ({
    scope,
    account_id: id,
    account_name: name,
    halted: reason !== null,
    level: reason === null ? null : "L2",
    reason,
    set_at: reason === null ? null : T,
  });
  return {
    as_of: T,
    halts: [
      row("platform", null, null, state === "halted" ? "Emergency stop from the dashboard" : null),
      row("account", ACCOUNT_ID, "Example account", null),
      row("account", "e1000000-0000-4000-8000-000000000001", "Second example", "daily loss limit reached"),
    ],
  };
};

const prices = (state: FixtureState): Prices => ({
  as_of: T,
  prices: [
    { symbol: "BTC/USDT", last: "50000.00" },
    { symbol: "ETH/USDT", last: "2500.00" },
    { symbol: "BNB/USDT", last: "400.00" },
  ].map(({ symbol, last }) => ({
    symbol,
    last,
    bid: last,
    ask: last,
    exchange_ts: state === "stale" ? "2026-01-15T11:40:00.000Z" : T,
    stale: state === "stale",
    source,
    reason: null,
  })),
});

/** A plain up-and-down shape in whole numbers, so that nobody takes it for a market. */
function candles(symbol: string, timeframe: string): Candles {
  const count = 60;
  const wave = [0, 60, 100, 60, 0, -60, -100, -60];
  const level = (i: number) => 50_000 + (wave[i % wave.length] ?? 0);
  return {
    as_of: T,
    next_from: null,
    source,
    symbol,
    timeframe,
    rows: Array.from({ length: count }, (_, i) => {
      const [open, close] = [level(i), level(i + 1)];
      return {
        open_time: new Date(NOW.getTime() - (count - i) * HOUR_MS).toISOString(),
        open: `${open}.00`,
        close: `${close}.00`,
        high: `${Math.max(open, close) + 40}.00`,
        low: `${Math.min(open, close) - 40}.00`,
        volume: "10.00",
      };
    }),
  };
}

const portfolio: Portfolio = {
  as_of: T,
  source,
  stake_currency: "USDT",
  total_in_stake: "1000.00",
  balances: [{ asset: "USDT", free: "900.00", used: "100.00", total: "1000.00" }],
  reason: null,
};

const metrics: Metrics = {
  as_of: T,
  source,
  scope: "simulated",
  basis: "closed trades",
  net_pnl: "10.00",
  max_drawdown: "0.0100",
  profit_factor: "1.00",
  sharpe: "0.00",
  total_fees: "1.00",
  trade_count: 10,
  win_rate: "0.5000",
  reason: null,
};

const bot = (state: FixtureState): Bot => ({
  mode: "practice",
  state: state === "halted" ? "paused" : "running",
  source,
  checked_at: T,
  last_heartbeat: T,
  placeholder_strategy: true,
  reason: null,
});

const health: SystemHealth = {
  checked_at: T,
  components: [
    { name: "database", state: "healthy", reason: null },
    { name: "redis", state: "healthy", reason: null },
    { name: "migrations", state: "healthy", reason: null },
    { name: "risk_service", state: "healthy", reason: null },
    { name: "bot", state: "unavailable", reason: "no answer" },
  ],
};

const PAIRS = ["BTC/USDT", "ETH/USDT", "BNB/USDT"] as const;

const viewers: Viewers = {
  account_id: ACCOUNT_ID,
  entries: [
    { id: "00000000-0000-4000-8000-0000000000c1", email: "accountant@example.invalid", recorded: true, granted_at: T },
    { id: "00000000-0000-4000-8000-0000000000c2", email: null, recorded: true, granted_at: T },
    { id: "00000000-0000-4000-8000-0000000000c3", email: null, recorded: false, granted_at: T },
  ],
};

/** The candle service runs with one late series and one with a gap; the recorder is off. */
const marketData: MarketData = {
  checked_at: T,
  late_after_seconds: 300,
  services: [
    {
      name: "candles",
      running: true,
      series: PAIRS.flatMap((symbol) =>
        (["1m", "5m", "15m", "1h", "4h", "1d"] as const).map((series) => {
          const late = symbol === "BNB/USDT" && series === "1m";
          const gap = symbol === "ETH/USDT" && series === "1m";
          return {
            symbol,
            series,
            state: late ? ("late" as const) : ("current" as const),
            last_complete_at: late ? "2026-01-15T11:40:03Z" : T,
            gaps: gap ? { count: 1, missing: 12, first: "2026-01-14T09:00:00Z", last: "2026-01-14T09:11:00Z" } : null,
          };
        }),
      ),
    },
    {
      name: "recorder",
      running: false,
      series: PAIRS.flatMap((symbol) =>
        (["book", "trades"] as const).map((series) => ({
          symbol,
          series,
          state: "not_running" as const,
          last_complete_at: null,
          gaps: null,
        })),
      ),
    },
  ],
};

const orders: OrderPage = {
  as_of: T,
  next_cursor: "next",
  items: [
    { id: "o1", pair: "BTC/USDT", side: "buy", type: "limit", quantity: "0.0100", price: "50000.00", state: "filled", filled_quantity: "0.0100", source, created_at: T, updated_at: T },
    { id: "o2", pair: "ETH/USDT", side: "sell", type: "market", quantity: "0.1000", price: null, state: "partially_filled", filled_quantity: "0.0500", source, created_at: T, updated_at: T },
  ],
};

const fills: FillPage = {
  as_of: T,
  next_cursor: null,
  items: [{ order_id: "o1", quantity: "0.0100", price: "50000.00", fee: "0.50", fee_asset: "USDT", filled_at: T, source }],
};

const said = <V>(value: V) => ({ value, label: source });
const notServed = { value: null, label: "unavailable" as const };
const run: BacktestRun = {
  id: RUN_ID,
  strategy: said("example_strategy"),
  run_kind: said("backtest"),
  period_start: said("2024-01-01T00:00:00Z"),
  period_end: said("2025-01-01T00:00:00Z"),
  pairs: said(["BTC/USDT", "ETH/USDT"]),
  config_hash: said("a".repeat(64)),
  inputs_hash: said("b".repeat(64)),
  code_commit: said("c".repeat(40)),
  created_at: said(T),
  artifact: { sha256: notServed, kind: notServed, size_bytes: notServed },
  verdict: { status: "fail", label: source, criteria: { data_coverage: true, trade_count: false }, provisional: true, provisional_reason: null },
  metrics: { net_pnl: said("-10.00"), trade_count: said("10") },
  report_body: { ...notServed, reason: "Report bodies are not served." },
  charts: { ...notServed, reason: "Charts need the report body." },
};
const runs: BacktestPage = { items: [run], total: 1, limit: 50, offset: 0 };

const notTrading: NotTrading = {
  items: [{ strategy: "example_strategy", pair: "BTC/USDT", reasons: ["strategy_no_g2_pass", "spread_too_wide"], as_of: T }],
};

const config = { strategy: "example_strategy", pairs: ["BTC/USDT", "ETH/USDT"], timeframe: "1h", allocation: "0.10", params: { example_setting: "1" }, config_hash: "d".repeat(64), created_at: T, cancelled_at: null, withdrawn_at: null, superseded_at: null, superseded_by: null, tests: [] };
const strategies: StrategyConfigs = {
  configs: [
    { ...config, config_id: "c2", version: 2, risk_increasing: true, state: "proposed", approved_at: null, effective_at: null },
    { ...config, config_id: "c1", version: 1, risk_increasing: false, state: "effective", approved_at: T, effective_at: T },
  ],
  in_force: { example_strategy: "c1" },
};

const signal = { strategy: "example_strategy", config_version: "1", timeframe: "1h", candle_at: "2026-01-15T11:00:00.000Z", updated_at: T, source };
const signals: SignalPage = {
  as_of: T,
  next_cursor: "next",
  items: [
    { ...signal, id: "s1", pair: "BTC/USDT", outcome: "approved", order_state: "filled", reasons: [], entry_price: "50000.00", stop_price: "49000.00" },
    { ...signal, id: "s2", pair: "ETH/USDT", outcome: "refused", order_state: null, reasons: ["strategy_no_g2_pass", "spread_too_wide"], entry_price: "2500.00", stop_price: null },
  ],
};

const limit = (value: string) => ({ platform_maximum: value, account_value: null, in_force: value });
const known = { status: "known" as const, reason: null };
/** Whole numbers on a starting capital of 1000, and one of each stop state. */
const risk = (state: FixtureState): RiskAnswer => {
  const paused = state === "halted";
  const { account, platform } = halt(state);
  return {
    source,
    reason: null,
    as_of: T,
    limits: {
      ...known,
      risk_per_trade: limit("0.005"),
      daily_loss: limit("0.02"),
      max_drawdown: limit("0.10"),
      pair_exposure: limit("0.30"),
      total_exposure: limit("0.60"),
      waiting: null,
    },
    equity: { ...known, value: "1000.00", taken_at: T },
    daily_loss: {
      ...known,
      trading_day: "2026-01-15",
      resets_at: "2026-01-16T00:00:00.000Z",
      start_equity: "1000.00",
      start_taken_at: "2026-01-15T00:00:10.000Z",
      loss_fraction: paused ? "0.020000" : "0.010000",
      limit_used_fraction: paused ? "1.000000" : "0.500000",
      paused,
      pause_reason: paused ? "daily_loss_limit" : null,
      paused_at: paused ? T : null,
    },
    capital: { ...known, starting: "1000.00", floor: "900.00", floor_updated_at: T, above_floor: "100.00", drawdown_fraction: "0.000000" },
    exposure: {
      ...known,
      total: "100.00",
      equity_fraction: "0.100000",
      pairs: [{ pair: "BTC/USDT", held: "100.00", pending: "0.00", total: "100.00", equity_fraction: "0.100000", price: "50000.00", price_at: T }],
    },
    account_halt: account,
    platform_halt: platform,
    events: [{ at: T, type: "daily_loss_pause", severity: "warning", pair: null, reasons: ["daily_loss_limit"] }],
  };
};

const capital = (state: FixtureState): CapitalAnswer => {
  const { equity, capital: own } = risk(state);
  const funds = { cash: "900.00", reserved: "50.05", free: "849.95", free_reason: null, in_positions: "100.00", in_positions_reason: null };
  return { source, reason: null, as_of: T, equity, capital: own, funds: { ...known, ...funds } };
};
const posting = { recorded_at: T, reverses: null, pair: "BTC/USDT", currency: "USDT", in_result: false };
const postings: PostingPage = {
  source,
  ...known,
  as_of: T,
  next_cursor: "next",
  items: [
    { ...posting, id: 3, type: "reversal", reverses: "realised_pnl", amount: "-2.00" },
    { ...posting, id: 2, type: "fee", amount: "-0.10", in_result: true },
    { ...posting, id: 1, type: "realised_pnl", amount: "2.00" },
  ],
};

const position: PositionItem = {
  pair: "BTC/USDT",
  quantity: "0.0020",
  average_cost: "49000.00",
  cost: "98.00",
  opened_at: "2026-01-15T10:00:00.000Z",
  price_status: "known",
  price: "50000.00",
  price_at: T,
  value: "100.00",
  unrealised_pnl: "2.00",
  unrealised_pnl_fraction: "0.020000",
  stop: { status: "confirmed", reason: null, price: "48000.00", quantity: "0.0020", checked_at: T },
};
const noStop = { price: null, quantity: null, checked_at: T };
const positions: PositionsAnswer = {
  source,
  reason: null,
  as_of: T,
  compared_at: T,
  positions: [
    position,
    { ...position, pair: "ETH/USDT", stop: { ...noStop, status: "missing", reason: "no_stop" } },
    { ...position, pair: "BNB/USDT", stop: { ...noStop, status: "unknown", reason: "bot_not_heard" } },
  ],
};

const alert: AlertItem = {
  id: "00000000-0000-4000-8000-0000000000d1",
  kind: "halted",
  severity: "critical",
  detail: "account_l2",
  opened_at: "2026-01-15T11:30:00.000Z",
  seen_at: T,
  times: 180,
  resolved_at: null,
  acknowledged_at: null,
  notices: 2,
  notified_at: "2026-01-15T11:45:00.000Z",
  source,
};
const alerts = (state: FixtureState): AlertsAnswer => ({
  watching: state === "stale" ? "not_running" : "running",
  last_round_at: state === "stale" ? "2026-01-15T11:40:00.000Z" : T,
  as_of: T,
  items: [
    alert,
    { ...alert, id: "00000000-0000-4000-8000-0000000000d2", kind: "prices_stale", severity: "warning", detail: null, times: 12, resolved_at: T, notices: 1 },
  ],
});
const alertHistory: AlertHistory = {
  as_of: T,
  next_cursor: "next",
  items: [
    { ...alert, id: "00000000-0000-4000-8000-0000000000d3", kind: "stop_missing", detail: "btc_usdt", opened_at: "2026-01-14T11:30:00.000Z", seen_at: "2026-01-14T11:40:00.000Z", resolved_at: "2026-01-14T11:40:00.000Z", acknowledged_at: "2026-01-14T11:45:00.000Z", notices: 1, notified_at: "2026-01-14T11:30:00.000Z" },
  ],
};
const alertCount = (state: FixtureState): AlertCount => ({ watching: alerts(state).watching, unseen: 2, critical: 1, as_of: T });

const signInNotices: SignInNotices = {
  as_of: T,
  unseen: 0,
  notices: [
    { kind: "code_reused", occurred_at: "2026-01-14T09:30:00.000Z", seen: true },
    { kind: "password_changed", occurred_at: "2026-01-12T08:00:00.000Z", seen: true },
  ],
};

const activity: ActivityPage = {
  as_of: T,
  next_cursor: "next",
  items: [
    { reference: "2", at: T, by: "you", description: "Signed in", details: {}, severity: "info", type: "security" },
    { reference: "1", at: "2026-01-15T11:00:00.000Z", by: "risk service", description: "Example event", details: { reason: "example" }, severity: "warning", type: "risk" },
  ],
};
const platformActivity: PlatformActivityPage = {
  as_of: T,
  next_cursor: null,
  items: [
    { reference: "4", at: T, by: "platform owner", description: "A user was disabled", details: { result: "ok" }, severity: "critical", type: "access", user_id: "00000000-0000-4000-8000-0000000000c1" },
    { reference: "3", at: "2026-01-15T11:00:00.000Z", by: "platform owner", description: "An invitation was created", details: {}, severity: "warning", type: "access", user_id: "00000000-0000-4000-8000-0000000000c1" },
  ],
};
const machineAlert = { opened_at: "2026-01-15T11:30:00.000Z", seen_at: T, times: 1, resolved_at: null, acknowledged_at: null };
const machineAlerts = (state: FixtureState): MachineAlerts => ({
  watching: state === "stale" ? "not_running" : "running",
  last_round_at: state === "stale" ? "2026-01-15T11:40:00.000Z" : T,
  as_of: T,
  items: [
    { ...machineAlert, kind: "disk_low", severity: "critical" },
    { ...machineAlert, kind: "backup_failed", severity: "warning", acknowledged_at: T },
  ],
});
const keys: SecurityKey[] = [
  { id: "k1", label: "Example key", aaguid: null, transports: ["usb"], backup_eligible: false, backup_state: false, created_at: T, last_used_at: null, revoked_at: null, revoked_reason: null },
];
const ownSessions: OwnSessions = {
  sessions: [
    { id: "00000000-0000-4000-8000-0000000000b1", browser: "chrome", system: "windows", context: "viewer", current: true, created_at: T, last_seen_at: T, expires_at: "2026-01-15T18:00:00.000Z" },
    { id: "00000000-0000-4000-8000-0000000000b2", browser: "safari", system: "ios", context: "viewer", current: false, created_at: T, last_seen_at: T, expires_at: "2026-01-15T18:00:00.000Z" },
  ],
  idle_minutes: 30,
  as_of: T,
};

// No key is stored: a made-up answer never calls itself testnet.
const exchangeKey: ExchangeKeyStatus = { account_id: ACCOUNT_ID, present: false, source: "unavailable" };
const user = { disabled: false, erased: false, created_at: T, platform_role: "user" };
const users: PlatformUser[] = [
  { ...user, id: "00000000-0000-4000-8000-0000000000c1", email: "owner@example.invalid", platform_role: "owner" },
  { ...user, id: "00000000-0000-4000-8000-0000000000c2", email: "person@example.invalid" },
  { ...user, id: "00000000-0000-4000-8000-0000000000c3", email: "stopped@example.invalid", disabled: true },
  { ...user, id: "00000000-0000-4000-8000-0000000000c4", email: null, disabled: true, erased: true },
];

const invitations: OpenInvitation[] = [
  {
    id: "f1000000-0000-4000-8000-000000000001",
    account_name: "Third example",
    created_at: T,
    expires_at: "2026-01-18T12:00:00.000Z",
  },
];

/** Made-up accounts for the platform owner's list (S2-24): one runs, one is off, one has no name. */
const platformAccounts = (state: FixtureState): PlatformAccount[] => [
  {
    id: ACCOUNT_ID,
    name: "Example account",
    owner_email: "owner@example.invalid",
    status: "active",
    halted: state === "halted",
    halt_level: state === "halted" ? "L2" : null,
    created_at: T,
  },
  {
    id: "e1000000-0000-4000-8000-000000000001",
    name: "Second example",
    owner_email: "person@example.invalid",
    status: "disabled",
    halted: true,
    halt_level: "L2",
    created_at: T,
  },
  {
    id: "e1000000-0000-4000-8000-000000000002",
    name: null,
    owner_email: null,
    status: "active",
    halted: null,
    halt_level: null,
    created_at: T,
  },
];

/** The answer for one read, or `null` for "service unavailable". */
export function answer(url: URL, state: FixtureState, view: View): object | null {
  const path = url.pathname.replace("/api/v1", "");
  if (path === "/auth/session") return session(view);
  if (state === "unavailable") return null;
  if (path === "/candles") {
    return candles(url.searchParams.get("symbol") ?? "", url.searchParams.get("timeframe") ?? "");
  }
  const answers: Record<string, object> = {
    "/halt": halt(state),
    "/halt/all": everyHalt(state),
    "/prices": prices(state),
    "/portfolio": portfolio,
    "/metrics": metrics,
    "/bot": bot(state),
    "/system/health": health,
    "/system/market-data": marketData,
    "/environment": { mode: "paper", verified: true, exchange: null, checked_at: T, reasons: [] },
    [`/accounts/${ACCOUNT_ID}/orders`]: orders,
    [`/accounts/${ACCOUNT_ID}/fills`]: fills,
    "/backtests": runs,
    [`/backtests/${RUN_ID}`]: run,
    "/not-trading-because": notTrading,
    "/strategies": strategies,
    [`/accounts/${ACCOUNT_ID}/signals`]: signals,
    [`/accounts/${ACCOUNT_ID}/exchange-key`]: exchangeKey,
    [`/accounts/${ACCOUNT_ID}/viewers`]: viewers,
    "/platform/users": users,
    "/platform/invitations": invitations,
    "/platform/accounts": platformAccounts(state),
    "/platform/activity": platformActivity,
    "/platform/machine-alerts": machineAlerts(state),
    [`/accounts/${ACCOUNT_ID}/activity`]: activity,
    [`/accounts/${ACCOUNT_ID}/risk`]: risk(state),
    [`/accounts/${ACCOUNT_ID}/capital`]: capital(state),
    [`/accounts/${ACCOUNT_ID}/capital/postings`]: postings,
    [`/accounts/${ACCOUNT_ID}/positions`]: positions,
    [`/accounts/${ACCOUNT_ID}/alerts`]: alerts(state),
    [`/accounts/${ACCOUNT_ID}/alerts/history`]: alertHistory,
    [`/accounts/${ACCOUNT_ID}/alerts/count`]: alertCount(state),
    "/webauthn/credentials": keys,
    "/auth/sessions": ownSessions,
    "/auth/notices": signInNotices,
  };
  return answers[path] ?? null;
}

import { type BotView, type ServiceView, summary } from "./view";

/** The trading mode, what the bot is doing, and each service's health, in words (S2-17). */
export function SystemStatus({ bot, services }: { bot: BotView; services: ServiceView[] }) {
  return (
    <section className="system" aria-label="System status">
      <p className="system-bot" role="status">
        <span className={`mode mode-${bot.tone}`}>{bot.mode}</span> {bot.text}
      </p>
      <p className="sub muted">{summary(services)}</p>
      <ul className="services" aria-label="Services">
        {services.map((s) => (
          <li key={s.name} className={`service service-${s.tone}`}>
            <strong>{s.name}</strong>: {s.state}
            {s.reason ? <span className="muted"> ({s.reason})</span> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

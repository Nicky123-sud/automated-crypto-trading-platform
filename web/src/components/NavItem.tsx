import Link from "next/link";

import { Icon, type IconName } from "./Icon";

export interface NavEntry {
  label: string;
  icon: IconName;
  /** null while the page does not exist: the item is then PLANNED and not a link. */
  href: string | null;
  /** Set when the page exists but belongs to the other view (account or platform admin). */
  otherView?: string;
  child?: boolean;
}

interface Props {
  entry: NavEntry;
  active: boolean;
  onNavigate?: () => void;
}

export function NavItem({ entry, active, onNavigate }: Props) {
  const { label, icon, href, otherView, child } = entry;
  const className = `nav-item${child ? " nav-child" : ""}`;
  if (href !== null && otherView === undefined) {
    return (
      <Link className={className} href={href} title={label} aria-current={active ? "page" : undefined} onClick={onNavigate}>
        <Icon name={icon} />
        <span className="nav-label">{label}</span>
      </Link>
    );
  }
  const tag = otherView ?? "PLANNED";
  return (
    <span className={`${className} nav-off`} title={`${label}: ${tag.toLowerCase()}`}>
      <Icon name={icon} />
      <span className="nav-label">{label}</span>
      <span className="visually-hidden">, {otherView ? `only in the ${otherView.toLowerCase()}` : "planned, unavailable"}</span>
      <span className="nav-tag" aria-hidden="true">
        {tag}
      </span>
    </span>
  );
}

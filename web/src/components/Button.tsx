import type { ButtonHTMLAttributes } from "react";

import { Icon, type IconName } from "./Icon";

type Variant = "primary" | "secondary" | "destructive";
type Props = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "className" | "style">;

export function Button({ variant = "secondary", type = "button", ...rest }: Props & { variant?: Variant }) {
  return <button type={type} className={`btn btn-${variant}`} {...rest} />;
}

/** An icon alone always needs a name for screen readers. */
export function IconButton({ icon, label, type = "button", ...rest }: Props & { icon: IconName; label: string }) {
  return (
    <button type={type} className="btn btn-icon" aria-label={label} title={label} {...rest}>
      <Icon name={icon} />
    </button>
  );
}

import type { ButtonHTMLAttributes, ReactElement } from 'react';
import { cn } from './cn';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
export type ButtonSize = 'sm' | 'md';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  /** Action en cours : le bouton reste en place, affiche l'activité, refuse les clics. */
  loading?: boolean;
}

const BASE =
  'inline-flex items-center justify-center gap-1.5 font-medium rounded-sm select-none ' +
  'transition-[background-color,color,border-color,opacity,transform] duration-fast ease-out active:scale-[.97] ' +
  'focus-visible:outline-none ' +
  'focus-visible:shadow-[0_0_0_3px_var(--ring)] disabled:opacity-45 disabled:pointer-events-none';

/* Le danger est réservé aux actions destructrices (éjecter un modèle, supprimer). */
const VARIANT: Record<ButtonVariant, string> = {
  primary: 'bg-inverse text-on-inverse hover:opacity-90',
  secondary: 'bg-bg text-text border border-border-strong hover:bg-surface-2',
  ghost: 'bg-transparent text-text-2 hover:text-text hover:bg-surface-2',
  danger: 'bg-critical-soft text-critical hover:bg-critical hover:text-on-accent',
};

/* Au doigt, 28 px de haut n'est pas une cible : sous le seuil tout bouton fait au moins 44×44.
 * La densité de bureau n'est pas perdue, elle revient à `lg:` — rien n'est grossi sur écran large. */
const SIZE: Record<ButtonSize, string> = {
  sm: 'min-h-[44px] min-w-[44px] px-3 text-xs lg:h-7 lg:min-h-0 lg:min-w-0 lg:px-2.5',
  md: 'min-h-[44px] min-w-[44px] px-4 text-sm lg:h-8 lg:min-h-0 lg:min-w-0 lg:px-3.5',
};

function Spinner(): ReactElement {
  return (
    <svg className="h-3.5 w-3.5 animate-spin" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="8" cy="8" r="6.5" stroke="currentColor" strokeOpacity="0.25" strokeWidth="2" />
      <path
        d="M14.5 8a6.5 6.5 0 0 0-6.5-6.5"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Button({
  variant = 'secondary',
  size = 'md',
  loading = false,
  disabled = false,
  className,
  children,
  ...rest
}: ButtonProps): ReactElement {
  return (
    <button
      type="button"
      className={cn(BASE, VARIANT[variant], SIZE[size], className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && <Spinner />}
      {children}
    </button>
  );
}

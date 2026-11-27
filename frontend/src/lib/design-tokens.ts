/**
 * Typed design token definitions mirroring src/styles/tokens.css.
 * Use these constants when programmatic token references are needed.
 */

export const designTokens = {
  colors: {
    bgCanvas: "var(--color-bg-canvas)",
    bgSurface: "var(--color-bg-surface)",
    bgSubtle: "var(--color-bg-subtle)",
    bgSidebar: "var(--color-bg-sidebar)",
    inkPrimary: "var(--color-ink-primary)",
    inkSecondary: "var(--color-ink-secondary)",
    inkMuted: "var(--color-ink-muted)",
    accentPrimary: "var(--color-accent-primary)",
    borderDefault: "var(--color-border-default)",
    verifiedFg: "var(--color-verified-fg)",
    verifiedBg: "var(--color-verified-bg)",
    warningFg: "var(--color-warning-fg)",
    warningBg: "var(--color-warning-bg)",
    errorFg: "var(--color-error-fg)",
    errorBg: "var(--color-error-bg)",
    neutralFg: "var(--color-neutral-fg)",
    neutralBg: "var(--color-neutral-bg)",
  },
  breakpoints: {
    sm: "640px",
    md: "768px",
    lg: "1024px",
    xl: "1280px",
  },
  layout: {
    sidebarWidth: "var(--layout-sidebar-width)",
    headerHeight: "var(--layout-header-height)",
    contentMax: "var(--layout-content-max)",
  },
  radii: {
    sm: "var(--radius-sm)",
    md: "var(--radius-md)",
    lg: "var(--radius-lg)",
  },
} as const;

export type SemanticTone = "verified" | "warning" | "error" | "neutral";

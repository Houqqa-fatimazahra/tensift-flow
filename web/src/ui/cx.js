/**
 * Assemble des noms de classes CSS en ignorant les valeurs vides.
 * cx("ui-btn", isActive && "is-active", undefined) -> "ui-btn is-active"
 */
export function cx(...classes) {
  return classes.filter(Boolean).join(" ");
}

/**
 * Convertit un pas d'espacement (0 à 8) en variable CSS.
 * space(4) -> "var(--space-4)"
 */
export function space(step) {
  return step === undefined ? undefined : `var(--space-${step})`;
}

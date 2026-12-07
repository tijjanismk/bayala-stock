/** Marque de Bayala Stock, dessinée pour les maquettes (E-0) ; décorative. */
export function Marque({
  className = "size-8 shrink-0",
}: {
  className?: string;
}) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={className}>
      <rect width="32" height="32" rx="8" className="fill-bleu" />
      <path
        d="M8 21h16M8 16h16M12 11h8"
        className="fill-none stroke-blanc"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <circle cx="24" cy="9" r="3" className="fill-ocre" />
    </svg>
  );
}

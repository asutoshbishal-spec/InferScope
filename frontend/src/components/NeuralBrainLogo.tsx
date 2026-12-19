interface NeuralBrainLogoProps {
  size?: number;
  variant?: 'brand' | 'hero';
}

export default function NeuralBrainLogo({
  size = 34,
  variant = 'brand',
}: NeuralBrainLogoProps) {
  return (
    <svg
      className={`neural-brain-svg neural-brain-svg--${variant}`}
      width={size}
      height={size}
      viewBox="0 0 100 100"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="InferScope neural brain circuit logo"
    >
      <defs>
        <filter id="brain-cyan-glow" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="2.2" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* Geometric brain silhouette */}
      <path
        className="brain-shell"
        d="M49 8 L31 19 V34 L15 43 V63 L31 72 V85 L49 94 L63 86 V19 Z"
      />

      {/* Internal neural folds */}
      <g className="brain-folds">
        <path d="M31 19 V36 L43 44 L53 37 V25" />
        <path d="M15 43 L31 51 L43 44" />
        <path d="M31 51 V72" />
        <path d="M31 51 L41 58 L34 64" />
        <path d="M31 72 L48 62 L63 52" />
      </g>

      {/* Electronic circuit branches */}
      <g className="brain-circuits">
        <path d="M63 34 H79 V16" />
        <path d="M63 49 H88" />
        <path d="M63 64 H79 V79" />
        <path d="M63 76 H70 V89" />
      </g>

      {/* Circuit endpoints */}
      <g className="brain-terminals" filter="url(#brain-cyan-glow)">
        <circle className="brain-terminal terminal-one" cx="79" cy="13" r="6" />
        <circle className="brain-terminal terminal-two" cx="91" cy="49" r="6" />
        <circle className="brain-terminal terminal-three" cx="79" cy="82" r="6" />
        <circle className="brain-terminal terminal-four" cx="70" cy="92" r="5" />
      </g>

      {/* Active neural points */}
      <g className="brain-neurons">
        <circle cx="31" cy="19" r="2.2" />
        <circle cx="31" cy="36" r="2" />
        <circle cx="43" cy="44" r="2.5" />
        <circle cx="31" cy="51" r="2.2" />
        <circle cx="31" cy="72" r="2" />
        <circle cx="48" cy="62" r="2.5" />
        <circle cx="63" cy="49" r="2" />
      </g>

      {/* Traveling electrical signal */}
      <g className="brain-signal-group" filter="url(#brain-cyan-glow)">
        <path className="brain-signal signal-one" d="M63 34 H79 V16" />
        <path className="brain-signal signal-two" d="M63 49 H88" />
        <path className="brain-signal signal-three" d="M63 64 H79 V79" />
        <path className="brain-signal signal-four" d="M63 76 H70 V89" />
      </g>
    </svg>
  );
}
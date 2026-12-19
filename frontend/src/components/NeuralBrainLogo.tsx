interface NeuralBrainLogoProps {
  size?: number;
  variant?: 'brand' | 'hero' | 'icon' | 'wordmark' | 'loading';
  tone?: 'color' | 'white';
  className?: string;
}

export default function NeuralBrainLogo({
  size = 34,
  variant = 'brand',
  tone = 'color',
  className,
}: NeuralBrainLogoProps) {
  const iconOnly =
    variant === 'icon' ||
    variant === 'brand' ||
    variant === 'hero' ||
    variant === 'loading';
  const classes = [
    'neural-brain-svg',
    `neural-brain-svg--${variant}`,
    `neural-brain-svg--${tone}`,
    className,
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <svg
      className={classes}
      width={iconOnly ? size : size * 3.2}
      height={size}
      viewBox={iconOnly ? '0 0 100 100' : '0 0 320 100'}
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="InferScope logo"
    >
      <g className="brain-shell">
        <path d="M47 22C43 16 37 13 31 14C24 14 19 19 18 26C11 29 9 36 12 42C7 48 9 56 14 60C12 68 17 75 24 77C27 84 34 87 41 83C45 81 47 77 48 73" />
        <path d="M47 22C51 17 57 15 62 17C68 19 71 24 70 30C76 32 79 38 76 44C81 49 80 57 75 61C77 68 73 74 67 76C64 82 57 84 51 81C48 79 47 76 48 73" />
      </g>

      <g className="brain-folds">
        <path d="M18 32C24 29 29 31 32 35C34 38 33 42 30 44" />
        <path d="M13 48C19 45 26 46 30 50C33 53 32 57 29 60" />
        <path d="M22 69C27 65 34 65 38 69C40 71 40 75 38 78" />
        <path d="M33 18C36 24 36 29 33 34" />
        <path d="M49 23C44 27 43 33 47 37C50 40 50 44 47 47" />
        <path d="M50 51C55 47 62 47 67 51C70 54 69 59 65 62" />
        <path d="M50 68C55 65 61 66 64 70" />
      </g>

      <g className="brain-circuits">
        <path d="M69 31H78L85 24H92" />
        <path d="M75 43H83L90 36H95" />
        <path d="M77 54H86L92 60H94" />
        <path d="M70 68H80L87 76H94" />
      </g>

      <g className="brain-neurons">
        <circle cx="18" cy="32" r="1.7" />
        <circle cx="13" cy="48" r="1.7" />
        <circle cx="22" cy="69" r="1.7" />
        <circle cx="33" cy="18" r="1.7" />
        <circle cx="49" cy="23" r="1.7" />
        <circle cx="50" cy="51" r="1.7" />
        <circle cx="50" cy="68" r="1.7" />
      </g>

      <g className="brain-terminals">
        <circle className="terminal-one" cx="92" cy="24" r="4" />
        <circle className="terminal-two" cx="95" cy="36" r="2.5" />
        <circle className="terminal-three" cx="94" cy="60" r="3" />
        <circle className="terminal-four" cx="94" cy="76" r="4" />
      </g>

      {!iconOnly && (
        <text className="logo-wordmark" x="115" y="62">
          Infer<tspan className="logo-wordmark-accent">Scope</tspan>
        </text>
      )}
    </svg>
  );
}

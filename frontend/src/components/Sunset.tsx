/** x, width and height of each building. */
const FAR = [[20, 34, 120], [92, 30, 150], [168, 26, 190], [232, 34, 135], [352, 30, 200], [398, 34, 130], [470, 30, 165], [548, 34, 140]]
const NEAR = [
  [0, 46, 70], [48, 40, 95], [90, 30, 130], [122, 44, 80], [168, 36, 150], [206, 48, 72], [256, 28, 112],
  [286, 42, 60], [330, 34, 158], [366, 46, 88], [414, 30, 120], [446, 42, 70], [490, 34, 105], [526, 30, 135], [558, 42, 82],
]
const STRIPES = [[272, 6], [292, 8], [313, 10], [335, 12], [358, 14]]
/** Kept to the right and low on the left, so that no star sits behind the words above. */
const STARS = [
  [40, 75], [110, 40], [180, 65], [245, 30], [330, 50], [395, 15], [450, 40], [520, -30], [570, 60],
  [470, -75], [555, -120], [490, -170], [580, -215], [450, -250], [530, -290], [575, -350],
]
const FRONDS = [-62, -30, 2, 34]

function Palm({ x, y, size, lean }: { x: number; y: number; size: number; lean: 1 | -1 }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size * lean} ${size})`}>
      <path d="M-5 0 C4 70 -14 150 -34 260 L-16 260 C4 150 14 70 5 0Z" />
      {[1, -1].map((side) =>
        FRONDS.map((angle) => (
          <path
            key={`${side}${angle}`}
            d="M0 0 C28 -26 78 -26 108 22 L92 12 L90 24 L78 7 L73 20 L62 3 L55 16 L45 1 L36 12 L28 1Z"
            transform={`scale(${side} 1) rotate(${angle})`}
          />
        )),
      )}
    </g>
  )
}

/** The evening city on the sign-in page. Only decoration, so screen readers skip it. */
export function Sunset({ className = '' }: { className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 600 480" preserveAspectRatio="xMidYMax slice" className={`overflow-visible ${className}`}>
      <defs>
        <linearGradient id="sun" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffcf5c" />
          <stop offset=".5" stopColor="#ff8a78" />
          <stop offset="1" stopColor="#ff3d9a" />
        </linearGradient>
        <radialGradient id="glow">
          <stop offset=".55" stopColor="#f0705a" stopOpacity=".65" />
          <stop offset="1" stopColor="#f0705a" stopOpacity="0" />
        </radialGradient>
        <clipPath id="disc">
          <circle cx="300" cy="260" r="125" />
        </clipPath>
      </defs>
      <g fill="#fff" opacity=".7" className="hidden md:block">
        {STARS.map(([x, y], index) => (
          <circle key={index} cx={x} cy={y} r={index % 3 ? 1 : 1.6} />
        ))}
      </g>
      <g fill="#c13f8d" opacity=".55">
        <ellipse cx="80" cy="130" rx="120" ry="4" />
        <ellipse cx="530" cy="105" rx="110" ry="4" />
        <ellipse cx="40" cy="225" rx="100" ry="4" />
        <ellipse cx="560" cy="205" rx="95" ry="4" />
      </g>
      <circle cx="300" cy="260" r="205" fill="url(#glow)" />
      <g clipPath="url(#disc)">
        <rect x="175" y="135" width="250" height="250" fill="url(#sun)" />
        {STRIPES.map(([y, height]) => (
          <rect key={y} x="175" y={y} width="250" height={height} fill="#c246b0" />
        ))}
      </g>
      <g fill="#9a35a8">
        {FAR.map(([x, width, height]) => (
          <rect key={x} x={x} y={480 - height} width={width} height={height} />
        ))}
      </g>
      {NEAR.map(([x, width, height], index) => (
        <g key={x}>
          <rect x={x} y={480 - height} width={width} height={height} fill="#2d1150" />
          {[0, 1, 2, 3].map((floor) => (
            <rect
              key={floor}
              x={x + 7 + ((index + floor * 2) % 3) * 8}
              y={480 - height + 14 + floor * 15}
              width="4"
              height="6"
              fill="#e0b668"
            />
          ))}
        </g>
      ))}
      <g fill="#1a0b2e">
        <Palm x={52} y={275} size={0.95} lean={1} />
        <Palm x={548} y={265} size={1} lean={-1} />
        <Palm x={108} y={365} size={0.6} lean={1} />
        <Palm x={500} y={370} size={0.58} lean={-1} />
      </g>
    </svg>
  )
}

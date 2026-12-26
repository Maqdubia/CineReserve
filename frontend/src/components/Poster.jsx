import { useId } from 'react'

/**
 * Procedural movie poster: each movie's `poster` field selects a theme (CSS
 * gradient + inline SVG artwork). No external images are loaded, so posters
 * always render, even offline.
 */
const KNOWN_THEMES = new Set([
  'neon-horizon',
  'monsoon-express',
  'silent-orbit',
  'the-last-frame',
  'paper-moons',
  'aurora-falling',
  'midnight-archive',
])

function Stars({ points }) {
  return points.map(([cx, cy, r, o = 0.9], index) => (
    <circle key={index} cx={cx} cy={cy} r={r} fill="#fff" opacity={o} />
  ))
}

function NeonHorizonArt({ uid }) {
  return (
    <>
      <defs>
        <radialGradient id={`${uid}-sun`} cx="50%" cy="38%" r="68%">
          <stop offset="0%" stopColor="#ffe9a6" />
          <stop offset="48%" stopColor="#ff9a5c" />
          <stop offset="100%" stopColor="#ff2e88" />
        </radialGradient>
        <linearGradient id={`${uid}-haze`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ff4d8d" stopOpacity="0" />
          <stop offset="1" stopColor="#ff4d8d" stopOpacity="0.45" />
        </linearGradient>
      </defs>
      <Stars points={[[36, 54, 1.6, 0.9], [342, 38, 1.3, 0.8], [122, 92, 1, 0.7], [372, 128, 1.5, 0.8], [58, 158, 1.1, 0.6], [196, 42, 1, 0.6], [92, 34, 0.9, 0.5]]} />
      <circle cx="256" cy="212" r="156" fill={`url(#${uid}-sun)`} opacity="0.22" />
      <circle cx="256" cy="212" r="104" fill={`url(#${uid}-sun)`} />
      {[0, 1, 2, 3, 4, 5].map((i) => (
        <rect key={i} x="140" y={248 + i * 17} width="232" height={4 + i * 1.4} fill="#170a32" opacity={0.9 - i * 0.1} />
      ))}
      <rect x="0" y="330" width="400" height="120" fill={`url(#${uid}-haze)`} />
      {/* skyline */}
      <g fill="#0a0618" opacity="0.86">
        <rect x="0" y="418" width="46" height="120" />
        <rect x="50" y="392" width="34" height="146" />
        <rect x="88" y="430" width="40" height="108" />
        <rect x="132" y="404" width="26" height="134" />
        <rect x="162" y="436" width="52" height="102" />
        <rect x="218" y="414" width="30" height="124" />
        <rect x="252" y="382" width="42" height="156" />
        <rect x="298" y="426" width="34" height="112" />
        <rect x="336" y="398" width="28" height="140" />
        <rect x="368" y="420" width="32" height="118" />
      </g>
      <g fill="#ffcf7a" opacity="0.65">
        <rect x="58" y="404" width="5" height="7" />
        <rect x="70" y="420" width="5" height="7" />
        <rect x="264" y="396" width="5" height="7" />
        <rect x="278" y="412" width="5" height="7" />
        <rect x="344" y="410" width="5" height="7" />
        <rect x="140" y="418" width="5" height="7" />
      </g>
    </>
  )
}

function MonsoonExpressArt({ uid }) {
  const rain = Array.from({ length: 30 }, (_, i) => ({
    x: 30 + ((i * 53) % 420),
    y: 10 + ((i * 71) % 300),
    len: 34 + ((i * 13) % 42),
  }))
  return (
    <>
      <defs>
        <linearGradient id={`${uid}-moon`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fdf3d3" />
          <stop offset="1" stopColor="#d8c08a" />
        </linearGradient>
        <linearGradient id={`${uid}-train`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0d2a2c" />
          <stop offset="1" stopColor="#051316" />
        </linearGradient>
      </defs>
      <circle cx="286" cy="150" r="92" fill={`url(#${uid}-moon)`} opacity="0.16" />
      <circle cx="286" cy="150" r="74" fill={`url(#${uid}-moon)`} />
      <circle cx="320" cy="128" r="62" fill="#0a2026" opacity="0.92" />
      <g stroke="#c9f0e6" strokeOpacity="0.26" strokeWidth="1.6" strokeLinecap="round">
        {rain.map((drop, i) => (
          <line key={i} x1={drop.x} y1={drop.y} x2={drop.x - drop.len * 0.42} y2={drop.y + drop.len} />
        ))}
      </g>
      {/* distant hills */}
      <path d="M0 372c60-42 118-52 190-18 64 30 128 18 210-26v112H0Z" fill="#0a2a2c" opacity="0.9" />
      {/* train */}
      <g transform="rotate(-3 200 420)">
        <rect x="-30" y="386" width="470" height="76" rx="14" fill={`url(#${uid}-train)`} />
        <rect x="-30" y="418" width="470" height="5" fill="#e8b45a" opacity="0.55" />
        {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
          <g key={i}>
            <rect x={4 + i * 52} y="398" width="34" height="20" rx="4" fill="#ffd27a" opacity={0.9 - (i % 3) * 0.16} />
            <rect x={4 + i * 52} y="408" width="34" height="10" rx="4" fill="#c8842f" opacity="0.35" />
          </g>
        ))}
        <rect x="-30" y="462" width="470" height="5" fill="#04100f" />
      </g>
      <g stroke="#9ad7cb" strokeOpacity="0.28" strokeWidth="1.4">
        <line x1="0" y1="490" x2="400" y2="478" />
        <line x1="0" y1="498" x2="400" y2="486" />
      </g>
    </>
  )
}

function SilentOrbitArt({ uid }) {
  return (
    <>
      <defs>
        <radialGradient id={`${uid}-planet`} cx="32%" cy="28%" r="80%">
          <stop offset="0" stopColor="#b9d2ff" />
          <stop offset="42%" stopColor="#4f74e8" />
          <stop offset="100%" stopColor="#101a4f" />
        </radialGradient>
        <linearGradient id={`${uid}-ring`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#8fb4ff" stopOpacity="0.1" />
          <stop offset="0.5" stopColor="#cfe0ff" stopOpacity="0.85" />
          <stop offset="1" stopColor="#8fb4ff" stopOpacity="0.1" />
        </linearGradient>
      </defs>
      <Stars points={[[42, 62, 1.6, 0.9], [352, 74, 1.4, 0.8], [88, 180, 1, 0.6], [332, 330, 1.3, 0.7], [58, 396, 1.2, 0.6], [310, 448, 1, 0.5], [146, 42, 0.9, 0.6], [368, 214, 1, 0.6], [24, 290, 1, 0.5]]} />
      <ellipse cx="200" cy="250" rx="182" ry="56" fill="none" stroke={`url(#${uid}-ring)`} strokeWidth="2.5" transform="rotate(-20 200 250)" />
      <ellipse cx="200" cy="250" rx="228" ry="84" fill="none" stroke="#8fb4ff" strokeOpacity="0.28" strokeWidth="1.5" transform="rotate(14 200 250)" />
      <circle cx="182" cy="238" r="94" fill={`url(#${uid}-planet)`} />
      <path d="M104 204a94 94 0 0 1 132-38" fill="none" stroke="#e6efff" strokeOpacity="0.55" strokeWidth="2.5" strokeLinecap="round" />
      <ellipse cx="178" cy="226" rx="58" ry="16" fill="#9fbdfc" opacity="0.24" transform="rotate(-14 178 226)" />
      <ellipse cx="200" cy="274" rx="72" ry="14" fill="#0b1446" opacity="0.35" transform="rotate(-14 200 274)" />
      <circle cx="316" cy="176" r="17" fill="#dbe7ff" />
      <circle cx="310" cy="170" r="5" fill="#9ab2e8" opacity="0.6" />
      <circle cx="62" cy="342" r="5" fill="#8fb4ff" opacity="0.8" />
    </>
  )
}

function TheLastFrameArt({ uid }) {
  return (
    <>
      <defs>
        <linearGradient id={`${uid}-photo`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffd08a" />
          <stop offset="48%" stopColor="#e07b4c" />
          <stop offset="100%" stopColor="#4d1d2a" />
        </linearGradient>
        <linearGradient id={`${uid}-photo2`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#c98a4a" />
          <stop offset="100%" stopColor="#2a1a16" />
        </linearGradient>
      </defs>
      <circle cx="200" cy="238" r="190" fill="#f0b45c" opacity="0.07" />
      <g transform="rotate(-10 200 240)">
        <rect x="104" y="108" width="204" height="268" rx="6" fill="none" stroke="#e8b45a" strokeOpacity="0.22" strokeWidth="2" />
        <rect x="86" y="90" width="204" height="268" rx="6" fill="none" stroke="#e8b45a" strokeOpacity="0.45" strokeWidth="2" />
        <g transform="rotate(10 188 224)">
          <rect x="72" y="76" width="222" height="286" rx="8" fill="#0c0807" stroke="#e8b45a" strokeOpacity="0.85" strokeWidth="2.2" />
          <rect x="104" y="96" width="172" height="218" rx="3" fill={`url(#${uid}-photo)`} />
          <circle cx="196" cy="164" r="38" fill="#fff0cf" opacity="0.92" />
          {[0, 1, 2].map((i) => (
            <rect key={i} x="104" y={182 + i * 14} width="172" height={4 + i} fill="#8a3c2e" opacity="0.5" />
          ))}
          <path d="M104 314V254l38-34 30 26 34-44 70 62v50Z" fill="#2a1016" opacity="0.92" />
          <path d="M104 314V276l52-24 36 18 44-26 40 32v38Z" fill="#160a0e" opacity="0.92" />
          {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => (
            <g key={i}>
              <rect x="82" y={88 + i * 27} width="10" height="14" rx="2" fill="#e8b45a" opacity="0.75" />
              <rect x="274" y={88 + i * 27} width="10" height="14" rx="2" fill="#e8b45a" opacity="0.75" />
            </g>
          ))}
        </g>
      </g>
    </>
  )
}

function PaperMoonsArt({ uid }) {
  const lanterns = [
    [64, 96, 13, 0.95],
    [112, 178, 9, 0.8],
    [46, 246, 7, 0.7],
    [338, 122, 11, 0.85],
    [356, 240, 7, 0.65],
    [92, 300, 5, 0.55],
  ]
  return (
    <>
      <defs>
        <radialGradient id={`${uid}-moonlight`} cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor="#ffe8b8" stopOpacity="0.5" />
          <stop offset="100%" stopColor="#ffe8b8" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`${uid}-moon`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fff3d6" />
          <stop offset="1" stopColor="#f2b56b" />
        </linearGradient>
        <mask id={`${uid}-moonmask`}>
          <rect x="0" y="0" width="400" height="600" fill="black" />
          <circle cx="282" cy="150" r="96" fill="white" />
          <circle cx="320" cy="126" r="86" fill="black" />
        </mask>
      </defs>
      <Stars points={[[42, 48, 1.3, 0.8], [160, 60, 1, 0.6], [352, 44, 1.2, 0.7], [210, 120, 0.9, 0.5], [30, 150, 0.9, 0.5]]} />
      <circle cx="282" cy="152" r="150" fill={`url(#${uid}-moonlight)`} />
      <rect x="0" y="0" width="400" height="320" fill={`url(#${uid}-moon)`} mask={`url(#${uid}-moonmask)`} />
      {lanterns.map(([x, y, r, o], i) => (
        <g key={i}>
          <line x1={x} y1="0" x2={x} y2={y - r} stroke="#ffdca3" strokeOpacity="0.45" strokeWidth="1.2" />
          <circle cx={x} cy={y} r={r * 2.6} fill="#ffb765" opacity={0.14 * o} />
          <circle cx={x} cy={y} r={r} fill="#ffcf85" opacity={o} />
          <circle cx={x} cy={y} r={r * 0.5} fill="#fff1cf" opacity={o} />
        </g>
      ))}
      <path d="M0 470V428l24-22 24 18v-26h34v46l30-26 34 20 26-36 30 30v-24l44 22 30-22 34 24 28-18 28 22 34-18v40Z" fill="#1d0f2b" opacity="0.72" />
      <path d="M0 486c80-18 150 10 230-6 62-12 118-6 170 8v80H0Z" fill="#150a20" opacity="0.8" />
    </>
  )
}

function AuroraFallingArt({ uid }) {
  return (
    <>
      <defs>
        <linearGradient id={`${uid}-ribbon1`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#34e3c2" stopOpacity="0" />
          <stop offset="0.25" stopColor="#34e3c2" stopOpacity="0.85" />
          <stop offset="0.6" stopColor="#7c8cff" stopOpacity="0.75" />
          <stop offset="1" stopColor="#c56bff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={`${uid}-ribbon2`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#7c5cff" stopOpacity="0" />
          <stop offset="0.35" stopColor="#b76bff" stopOpacity="0.7" />
          <stop offset="0.7" stopColor="#34e3c2" stopOpacity="0.65" />
          <stop offset="1" stopColor="#34e3c2" stopOpacity="0" />
        </linearGradient>
      </defs>
      <Stars points={[[38, 52, 1.5, 0.9], [118, 34, 1, 0.6], [208, 66, 1.2, 0.7], [320, 42, 1.4, 0.8], [366, 110, 1, 0.6], [70, 132, 0.9, 0.5], [160, 118, 1, 0.5], [268, 96, 0.9, 0.5]]} />
      <path d="M-30 190C50 96 130 224 214 156S330 96 430 150" fill="none" stroke={`url(#${uid}-ribbon1)`} strokeWidth="42" strokeLinecap="round" opacity="0.55" />
      <path d="M-20 232C68 152 146 264 228 200S340 150 430 206" fill="none" stroke={`url(#${uid}-ribbon2)`} strokeWidth="26" strokeLinecap="round" opacity="0.6" />
      <path d="M-10 138C76 76 150 168 236 112S352 70 430 96" fill="none" stroke="#7ff5dd" strokeOpacity="0.4" strokeWidth="6" strokeLinecap="round" />
      <path d="M0 470V404l58-60 42 34 44-68 62 70 38-28 54 64 50-44 52 58v40Z" fill="#06202a" />
      <path d="M0 492V432l72-44 58 44 60-72 70 72 48-30 52 42 40-22v70Z" fill="#03131a" />
      <g fill="#eafff9" opacity="0.65">
        <circle cx="160" cy="382" r="2" />
        <circle cx="236" cy="360" r="1.6" />
        <circle cx="300" cy="392" r="1.8" />
      </g>
    </>
  )
}

function MidnightArchiveArt({ uid }) {
  return (
    <>
      <defs>
        <radialGradient id={`${uid}-glow`} cx="50%" cy="42%" r="55%">
          <stop offset="0" stopColor="#f3cd82" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#f3cd82" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`${uid}-arch`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#f0c574" stopOpacity="0.22" />
          <stop offset="1" stopColor="#f0c574" stopOpacity="0.02" />
        </linearGradient>
      </defs>
      <rect x="60" y="40" width="280" height="420" fill={`url(#${uid}-glow)`} />
      {/* shelves */}
      <g stroke="#c9a45c" strokeOpacity="0.18" strokeWidth="2">
        {[352, 388, 424, 460].map((y) => (
          <line key={y} x1="0" y1={y} x2="400" y2={y} />
        ))}
      </g>
      <g fill="#c9a45c" opacity="0.14">
        {[[18, 330, 10, 22], [30, 336, 8, 16], [44, 324, 12, 28], [66, 334, 9, 18], [86, 328, 10, 24], [104, 338, 7, 14],
          [272, 332, 10, 20], [286, 326, 11, 26], [302, 338, 7, 14], [318, 330, 9, 22], [336, 334, 10, 18], [352, 324, 12, 28], [370, 336, 8, 16]].map(([x, y, w, h], i) => (
          <rect key={i} x={x} y={y} width={w} height={h} rx="1.5" />
        ))}
      </g>
      {/* gothic arch window */}
      <path d="M112 468V236a88 88 0 0 1 176 0v232Z" fill={`url(#${uid}-arch)`} stroke="#e2b969" strokeOpacity="0.75" strokeWidth="2.5" />
      <path d="M200 148v320M112 300h176M112 388h176" stroke="#e2b969" strokeOpacity="0.35" strokeWidth="2" />
      <path d="M200 148C166 190 146 218 120 244M200 148c34 42 54 70 80 96" fill="none" stroke="#e2b969" strokeOpacity="0.32" strokeWidth="2" />
      {/* clock at midnight */}
      <circle cx="200" cy="262" r="62" fill="#080b13" fillOpacity="0.72" stroke="#f0c574" strokeWidth="2.5" />
      <circle cx="200" cy="262" r="52" fill="none" stroke="#f0c574" strokeOpacity="0.35" strokeWidth="1.5" />
      {Array.from({ length: 12 }, (_, i) => {
        const angle = (i * 30 * Math.PI) / 180
        const r1 = i % 3 === 0 ? 44 : 47
        return (
          <line key={i} x1={200 + Math.sin(angle) * r1} y1={262 - Math.cos(angle) * r1} x2={200 + Math.sin(angle) * 51} y2={262 - Math.cos(angle) * 51} stroke="#f0c574" strokeOpacity={i % 3 === 0 ? 0.95 : 0.5} strokeWidth={i % 3 === 0 ? 2.6 : 1.4} strokeLinecap="round" />
        )
      })}
      <line x1="200" y1="262" x2="200" y2="214" stroke="#ffe2a6" strokeWidth="4" strokeLinecap="round" />
      <line x1="200" y1="262" x2="210" y2="222" stroke="#ffe2a6" strokeWidth="3" strokeLinecap="round" />
      <circle cx="200" cy="262" r="5" fill="#ffe2a6" />
      <Stars points={[[52, 78, 1.2, 0.5], [340, 70, 1.4, 0.6], [314, 150, 1, 0.4], [80, 168, 1, 0.45]]} />
    </>
  )
}

function DefaultArt({ uid }) {
  return (
    <>
      <defs>
        <radialGradient id={`${uid}-glow`} cx="50%" cy="40%" r="60%">
          <stop offset="0" stopColor="#f6c453" stopOpacity="0.75" />
          <stop offset="100%" stopColor="#7a2e2e" stopOpacity="0.1" />
        </radialGradient>
      </defs>
      <Stars points={[[46, 60, 1.4, 0.7], [344, 86, 1.2, 0.6], [300, 44, 1, 0.5], [90, 150, 1, 0.4]]} />
      <circle cx="200" cy="220" r="130" fill={`url(#${uid}-glow)`} />
      <circle cx="200" cy="220" r="82" fill="none" stroke="#f6c453" strokeOpacity="0.6" strokeWidth="1.6" />
      <circle cx="200" cy="220" r="54" fill="#f6c453" opacity="0.85" />
    </>
  )
}

function PosterArt({ theme, uid }) {
  switch (theme) {
    case 'neon-horizon':
      return <NeonHorizonArt uid={uid} />
    case 'monsoon-express':
      return <MonsoonExpressArt uid={uid} />
    case 'silent-orbit':
      return <SilentOrbitArt uid={uid} />
    case 'the-last-frame':
      return <TheLastFrameArt uid={uid} />
    case 'paper-moons':
      return <PaperMoonsArt uid={uid} />
    case 'aurora-falling':
      return <AuroraFallingArt uid={uid} />
    case 'midnight-archive':
      return <MidnightArchiveArt uid={uid} />
    default:
      return <DefaultArt uid={uid} />
  }
}

export default function Poster({ movie, className = '' }) {
  const rawId = useId()
  const uid = `p${rawId.replace(/[^a-zA-Z0-9]/g, '')}`
  const theme = KNOWN_THEMES.has(movie.poster) ? movie.poster : 'default'
  const title = movie.title || 'Movie'
  const kicker = movie.genre || movie.genres?.[0] || 'Feature Film'

  return (
    <div className={`poster poster--${theme} ${className}`} role="img" aria-label={`${title} poster`} style={{ isolation: 'isolate' }}>
      <svg className="poster__art" viewBox="0 0 400 600" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <PosterArt theme={theme} uid={uid} />
      </svg>
      <span className="poster__vignette" aria-hidden="true" />
      <span className="poster__kicker">
        <span>{kicker}</span>
        <span>{movie.certificate || 'UA'}</span>
      </span>
      <span className="poster__caption">
        <span className="poster__title">{title}</span>
        {movie.tagline ? <span className="poster__tagline">{movie.tagline}</span> : null}
      </span>
      <span className="poster__brand" aria-hidden="true">
        CINERESERVE
      </span>
      {movie.id ? (
        <img
          key={movie.id}
          src={`/api/posters/${movie.id}/`}
          alt=""
          loading="lazy"
          style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', zIndex: 5, opacity: 0 }}
          onLoad={(event) => { event.currentTarget.style.opacity = 1 }}
          onError={(event) => { event.currentTarget.style.display = 'none' }}
        />
      ) : null}
    </div>
  )
}

export function Brand() {
  return (
    <div className="brand">
      <svg viewBox="0 0 40 40" width="37" height="37" aria-hidden>
        <rect x="1" y="1" width="38" height="38" rx="12" fill="var(--solid)" />
        <path
          d="M12 29V11h10a6 6 0 010 12h-4"
          stroke="#fffef4"
          strokeWidth="4.3"
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
        <path
          d="M18 29l3 3 7-8"
          transform="translate(2 -1)"
          stroke="#c4e88a"
          strokeWidth="3.6"
          strokeLinecap="round"
          fill="none"
        />
      </svg>
      <b>POP</b>
    </div>
  )
}

export function Hills() {
  const trees = (x: number, y: number, n: number, color: string, size: number) =>
    Array.from({ length: n }, (_, i) => {
      const h = (0.4 + (0.55 * ((i * 13 + 3) % 19)) / 19) * size
      return (
        <path
          key={i}
          fill={color}
          transform={
            'translate(' + (x + i * 5) + ' ' + (y - i * 1.1 + Math.sin(i * 0.52) * 3) + ') scale(' + h + ')'
          }
          d="M0 -1L-.12 -.68H-.075L-.18 -.44H-.11L-.24 -.15H-.05V0H.05V-.15H.24L.11 -.44H.18L.075 -.68H.12Z"
        />
      )
    })
  return (
    <svg className="hills" viewBox="0 0 400 210" preserveAspectRatio="none" aria-hidden>
      <circle cx="308" cy="83" r="31" fill="var(--sun)" />
      <g stroke="var(--fir)" strokeWidth="1.4" opacity=".8" fill="none" strokeLinecap="round">
        <path d="M232 63q6 -1 9 4q1 -5 7 -6M255 51q4 -1 6 3q2 -4 6 -4M264 72q4 -1 6 3q2 -4 6 -4" />
      </g>
      <path d="M60 199Q145 141 192 139T302 106T400 84V210H60Z" fill="var(--far)" />
      <path d="M135 210Q195 152 256 145C318 139 328 120 357 115L400 101V210Z" fill="var(--mid)" />
      <path d="M40 175Q125 145 204 163T400 172V210H40Z" fill="var(--low)" />
      {trees(201, 199, 45, 'var(--pine)', 34)}
      <path d="M130 210Q184 195 245 184T400 148V210Z" fill="var(--pine)" />
      {trees(284, 211, 30, 'var(--fir)', 65)}
      <path d="M235 210Q315 203 400 170V210Z" fill="var(--fir)" />
    </svg>
  )
}

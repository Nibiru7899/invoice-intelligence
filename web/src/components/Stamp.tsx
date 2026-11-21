import { motion, useReducedMotion } from "motion/react";

const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

export const stampDate = (d = new Date()) =>
  `${String(d.getDate()).padStart(2, "0")} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;

/**
 * The signature: approving presses a rubber stamp onto the receipt. The art is an SVG with a
 * rough-edge filter (uneven ink); the motion is a fast press, a small overshoot, then ink settle.
 */
export function Stamp({ date, label = "APPROVED" }: { date: string; label?: string }) {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className="stamp"
      initial={reduce ? { opacity: 0 } : { opacity: 0, scale: 2.4, rotate: -16, filter: "blur(6px)" }}
      animate={
        reduce
          ? { opacity: 0.92 }
          : {
              opacity: [0, 1, 1, 0.9],
              scale: [2.4, 0.94, 1.03, 1],
              rotate: [-16, -8.5, -7.2, -7.5],
              filter: ["blur(6px)", "blur(0px)", "blur(0px)", "blur(0.25px)"],
            }
      }
      transition={reduce ? { duration: 0.2 } : { duration: 0.62, times: [0, 0.34, 0.62, 1], ease: [0.16, 1, 0.3, 1] }}
      role="img"
      aria-label={`Stamped ${label.toLowerCase()} on ${date}`}
    >
      <svg viewBox="0 0 300 132" width="300" height="132">
        <defs>
          <filter id="ink" x="-5%" y="-5%" width="110%" height="110%">
            <feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="7" result="warp" />
            <feDisplacementMap in="SourceGraphic" in2="warp" scale="2.6" result="rough" />
            <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="1" seed="3" result="grain" />
            <feColorMatrix in="grain" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.2 1.55" result="holes" />
            <feComposite in="rough" in2="holes" operator="in" />
          </filter>
        </defs>
        <g filter="url(#ink)" fill="none" stroke="currentColor">
          <rect x="6" y="6" width="288" height="120" rx="16" strokeWidth="6" />
          <rect x="16" y="16" width="268" height="100" rx="9" strokeWidth="2" />
          <text x="150" y="70" textAnchor="middle" className="stamp-word" fill="currentColor" stroke="none" textLength="236" lengthAdjust="spacingAndGlyphs">
            {label}
          </text>
          <line x1="40" y1="84" x2="260" y2="84" strokeWidth="1.6" />
          <text x="150" y="105" textAnchor="middle" className="stamp-date" fill="currentColor" stroke="none">
            {date} · RECEIPT DESK
          </text>
        </g>
      </svg>
    </motion.div>
  );
}

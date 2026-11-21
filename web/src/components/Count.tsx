import { animate, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { num } from "../format";

/** A whole number that rolls to its new value instead of jumping (instant under reduced motion). */
export function Count({ value, format = num }: { value: number; format?: (n: number) => string }) {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(value);
  const from = useRef(value);
  useEffect(() => {
    if (reduce) {
      setShown(value);
      from.current = value;
      return;
    }
    const controls = animate(from.current, value, {
      duration: 0.7,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (v) => setShown(Math.round(v)),
      onComplete: () => {
        from.current = value;
      },
    });
    return () => controls.stop();
  }, [value, reduce]);
  return <span className="count">{format(shown)}</span>;
}

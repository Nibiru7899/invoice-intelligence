import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { entityField, entityHasValue } from "../fields";
import { imageUrl } from "../api";
import type { Entity } from "../types";

export interface Hover {
  group: string;
  value?: number | null;
}

interface Props {
  id: string;
  entities: Entity[];
  flagged: Set<string>;
  hover: Hover | null;
  children?: React.ReactNode; // the stamp lands here
}

/** The photo with the model's reading drawn over it, linked to the tape on the right. */
export function PhotoPane({ id, entities, flagged, hover, children }: Props) {
  const reduce = useReducedMotion();
  const scroller = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);

  const flaggedBoxes = entities.filter((e) => {
    const g = entityField(e);
    return g !== null && flagged.has(g);
  });

  // Bring the first suspect number into view, like a finger on the page.
  useEffect(() => {
    if (!loaded || !scroller.current || flaggedBoxes.length === 0) return;
    const img = scroller.current.querySelector("img");
    if (!img) return;
    const top = flaggedBoxes.reduce((m, e) => Math.min(m, e.box[1]), 1000);
    const target = (img.clientHeight * top) / 1000 - scroller.current.clientHeight / 3;
    scroller.current.scrollTo({ top: Math.max(0, target), behavior: reduce ? "auto" : "smooth" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded, id]);

  const hovered = (e: Entity): boolean => {
    if (!hover) return false;
    const g = entityField(e);
    if (g !== hover.group) return false;
    return hover.value === undefined || hover.value === null ? true : entityHasValue(e, hover.value);
  };

  return (
    <div className="photo-wrap">
    <div className="photo" ref={scroller}>
      {failed ? (
        <div className="photo-missing" role="status">
          <strong>The photo isn't available.</strong>
          <span>You can still fix the numbers on the right.</span>
        </div>
      ) : (
        <div className="photo-stage">
          <img
            src={imageUrl(id, 1100)}
            alt="Photo of the receipt"
            onLoad={() => setLoaded(true)}
            onError={() => setFailed(true)}
            draggable={false}
          />
          <svg className="overlay" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true">
            {entities.map((e, i) => {
              const g = entityField(e);
              if (g === null) return null;
              const isFlag = flagged.has(g);
              const isHover = hovered(e);
              const show = isFlag || isHover || (g !== "items" && !!loaded);
              if (!show) return null;
              const [x0, y0, x1, y1] = e.box;
              const pad = 4;
              return (
                <motion.rect
                  key={`${i}-${e.cat}-${e.box.join(",")}`}
                  x={x0 - pad}
                  y={y0 - pad}
                  width={x1 - x0 + pad * 2}
                  height={y1 - y0 + pad * 2}
                  rx={6}
                  vectorEffect="non-scaling-stroke"
                  className={isHover ? "box box-hover" : isFlag ? "box box-flag" : "box"}
                  pathLength={1}
                  strokeDasharray={1}
                  initial={reduce ? false : { strokeDashoffset: 1, opacity: 0 }}
                  animate={{ strokeDashoffset: 0, opacity: 1 }}
                  transition={{ duration: 0.55, delay: reduce ? 0 : 0.2 + i * 0.015, ease: [0.16, 1, 0.3, 1] }}
                />
              );
            })}
          </svg>
          {hover &&
            entities.filter(hovered).slice(0, 3).map((e, i) => (
              <span
                key={i}
                className="box-label"
                style={
                  e.box[0] > 480
                    ? { right: `${100 - e.box[2] / 10}%`, top: `${e.box[1] / 10}%` }
                    : { left: `${e.box[0] / 10}%`, top: `${e.box[1] / 10}%` }
                }
              >
                read as “{e.text}” · {Math.round(e.conf * 100)}% sure
              </span>
            ))}
          {!loaded && <div className="photo-loading" aria-hidden="true" />}
        </div>
      )}
    </div>
    {children}
    </div>
  );
}

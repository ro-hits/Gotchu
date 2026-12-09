import { useEffect, useMemo, useRef, useState } from 'preact/hooks';

interface Props {
  text: string;
  /** Called each time more words appear, so the list can keep the reply in view. */
  onGrow: () => void;
  /** Called once the whole reply is showing. */
  onDone: () => void;
}

/** Time between words. Long replies go faster so none takes more than MAX_MS. */
const WORD_MS = 45;
const MAX_MS = 2500;

/**
 * Shows an assistant reply word by word, as if it is being typed.
 * Screen readers get the whole reply at once; the typing is only visual.
 * It runs even when the computer asks for less motion, because nothing moves:
 * Windows turns that on whenever animation effects are off, often just for speed.
 */
export function TypedText({ text, onGrow, onDone }: Props) {
  const words = useMemo(() => text.match(/\S+\s*/g) ?? [], [text]);
  const [shown, setShown] = useState(0);
  const grow = useRef(onGrow);
  const done = useRef(onDone);
  grow.current = onGrow;
  done.current = onDone;

  useEffect(() => {
    if (words.length <= 1) {
      done.current();
      return;
    }
    let count = 0;
    const timer = setInterval(
      () => {
        count += 1;
        setShown(count);
        if (count >= words.length) {
          clearInterval(timer);
          done.current();
        }
      },
      Math.min(WORD_MS, MAX_MS / words.length),
    );
    return () => clearInterval(timer);
  }, [words]);

  useEffect(() => {
    if (shown > 0) grow.current();
  }, [shown]);

  return (
    <p>
      <span class="visually-hidden">{text}</span>
      <span aria-hidden="true">
        {words.slice(0, shown).join('')}
        <span class="caret" />
      </span>
    </p>
  );
}
